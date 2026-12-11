//! The overlay's move choice (rust/src/bin/advise.rs answers the overlay with it; rust/src/bin/overlay_bench.rs
//! plays whole games with it to test it against the ladder's bots). Overlay-only: the shared bots don't use it.

use crate::bot::human::HumanPolicy;
use crate::bot::roster;
use crate::bot::search::SearchPolicy;
use crate::policy::{AskInfo, Choice, Policy};
use crate::{Action, Game, Uid};
use serde_json::{json, Value};

pub fn searcher(bot: &str, seed: u64) -> Result<SearchPolicy, String> {
    let s = roster::resolve(bot)?;
    let cfg = s.search.clone().ok_or_else(|| format!("{bot} has no search (try zach or mooo+search)"))?;
    let mut pol = SearchPolicy::wrap(Box::new(HumanPolicy::new(s.cfg.clone(), seed)), cfg, seed);
    // the overlay asks the rollouts whether to ink, not the bot's "enough ink" rule (2026-12-10: 6 ink, 3 cards
    // in hand, the plan never inked)
    pol.cfg.ink_search = true;
    Ok(pol)
}

/// What a plan leaves for us, for comparing two orders of the same turn: our lore, our ink, our characters in
/// play, minus their characters in play.
pub fn outcome(h: &Game, me: u8) -> (i32, usize, usize, i64) {
    let o = Game::opp(me);
    (h.pl(me).lore, h.pl(me).inkwell.len(), h.chars(me).len(), -(h.chars(o).len() as i64))
}

pub type Line = (Vec<Action>, String, Game, Option<(usize, Vec<Value>)>);

pub fn fmt_scores(p: &SearchPolicy) -> Vec<Value> {
    p.last_scores.iter().map(|(a, m, n)| json!([a.fmt(), m, n])).collect()
}

/// Play `prefix`, then keep asking the search until the turn ends: (moves, how it ended, the game after).
/// None if one of the first `must` prefix moves isn't legal; the prefix moves after those are followed while they
/// stay legal, and the search takes over from the first that isn't. Also the search's scored options at its first searched decision.
pub fn play_line(
    g: &Game,
    bot: &str,
    seed: u64,
    pol: &mut SearchPolicy,
    prefix: &[Action],
    must: usize,
    steps: usize,
    exclude: &[String],
) -> Result<Option<Line>, String> {
    let me = g.active;
    let mine = roster::build(bot, seed)?;
    let theirs = roster::build("mooo", seed + 1)?;
    let pols: [Box<dyn Policy>; 2] = if me == 0 { [mine, theirs] } else { [theirs, mine] };
    let mut h = g.clone_with(pols);
    let mut plan: Vec<Action> = vec![];
    let mut end = "steps".to_string();
    let mut scored = None;
    let mut follow = prefix.len();
    for k in 0..steps {
        if k < follow && !h.legal_actions().contains(&prefix[k]) {
            if k < must {
                return Ok(None);
            }
            follow = k;
        }
        let a = if k < follow {
            prefix[k].clone()
        } else {
            let acts = allowed(h.legal_actions(), exclude);
            let j = pol.choose_action(&h, me, &acts);
            if scored.is_none() && pol.last_how == "search" {
                scored = Some((k, fmt_scores(pol)));
            }
            acts[j].clone()
        };
        plan.push(a.clone());
        if a == Action::End {
            end = "end".into();
            break;
        }
        if h.do_action(&a).is_err() || h.ended {
            end = "won".into();
            break;
        }
        if h.active != me {
            break;
        }
    }
    Ok(Some((plan, end, h, scored)))
}

/// Information first (Hayden 2026-12-10): a move that draws or looks at cards (bot::sanity::info_move: Judy Hopps -
/// Uncovering Clues' quest, a draw song, ...) goes to the front of the turn when the plan makes it anyway, then the
/// turn's ink (so the ink choice sees what was found), then the rest in the plan's order (the overlay plans again
/// after every real move, so from what the card finds). Each change is kept only if the turn ends no worse (outcome:
/// lore, ink, board). Up to two information moves; advisor/advise.py does the same for the Python AI.
pub fn info_first(
    g: &Game,
    bot: &str,
    seed: u64,
    pol: &mut SearchPolicy,
    mut line: Line,
    steps: usize,
    exclude: &[String],
) -> Result<Line, String> {
    let me = g.active;
    let mut fixed = 0usize;
    let mut infos = 0;
    loop {
        if line.1 == "won" {
            break;
        }
        let want = |a: &Action| if infos < 2 { crate::bot::sanity::info_move(g, a) } else { matches!(a, Action::Ink(_)) };
        let Some(i) = (fixed..line.0.len()).find(|&i| want(&line.0[i])) else {
            if infos < 2 {
                infos = 2; // no (more) information moves: on to the ink
                continue;
            }
            break;
        };
        if i > fixed {
            let mut prefix: Vec<Action> = line.0[..fixed].to_vec();
            prefix.push(line.0[i].clone());
            prefix.extend(line.0[fixed..].iter().enumerate().filter(|(j, _)| fixed + j != i).map(|(_, a)| a.clone()));
            match play_line(g, bot, seed, pol, &prefix, fixed + 1, steps, exclude)? {
                Some(alt) if alt.1 == "won" || outcome(&alt.2, me) >= outcome(&line.2, me) => line = alt,
                _ => {
                    if infos >= 2 {
                        break;
                    }
                    infos = 2;
                    continue;
                }
            }
        }
        fixed += 1;
        if infos >= 2 {
            break; // the ink is placed
        }
        infos += 1;
    }
    Ok(line)
}

pub fn allowed(acts: Vec<Action>, exclude: &[String]) -> Vec<Action> {
    let keep: Vec<Action> = acts.iter().filter(|a| !exclude.contains(&a.fmt())).cloned().collect();
    if keep.is_empty() {
        acts
    } else {
        keep
    }
}


/// The overlay's move for the player to move in `g`, as rust/src/bin/advise.rs picks it: the search's move, then the
/// rest of the turn planned and put in information-first order (`info_first`); the plan's first move. `g` must be the
/// position as the player knows it (a redealt copy); the plan is only built when the order can change the first
/// move, i.e. when an ink or an information move is legal now (info_first only moves a move to the front if it is
/// legal there).
/// Returns (the search's own move, the overlay's move).
pub fn overlay_move(g: &Game, bot: &str, seed: u64, steps: usize, exclude: &[String]) -> Result<(Action, Action), String> {
    let me = g.active;
    let mut pol = searcher(bot, seed)?;
    let acts = allowed(g.legal_actions(), exclude);
    let i = pol.choose_action(g, me, &acts);
    let best = acts[i].clone();
    if !acts.iter().any(|a| matches!(a, Action::Ink(_)) || crate::bot::sanity::info_move(g, a)) {
        return Ok((best.clone(), best));
    }
    let first = play_line(g, bot, seed, &mut pol, &[best.clone()], 1, steps, exclude)?.ok_or("the move isn't legal")?;
    let line = info_first(g, bot, seed, &mut pol, first, steps, exclude)?;
    Ok((best, line.0[0].clone()))
}

/// The overlay as a player, for overlay_bench: every move is a fresh `overlay_move` call on a redealt copy of the
/// game (the overlay keeps nothing between calls and never sees hidden cards); mulligans and effect choices come
/// from the roster bot `bot` (in the real overlay the person makes those, with the Python mulligan model's advice).
pub struct OverlayPolicy {
    bot: String,
    seed: u64,
    n: u64,
    steps: usize,
    base: Box<dyn Policy>,
    /// counters, shared with whoever made the policy: [calls, calls that planned the turn (an ink or information
    /// move was legal), calls where the information-first order changed the move]
    pub stats: std::rc::Rc<std::cell::Cell<[u64; 3]>>,
}

impl OverlayPolicy {
    pub fn new(bot: &str, seed: u64) -> Result<Self, String> {
        searcher(bot, seed)?;
        Ok(OverlayPolicy { bot: bot.to_string(), seed, n: 0, steps: 12, base: roster::build(bot, seed)?, stats: Default::default() })
    }
}

fn mix(mut x: u64) -> u64 {
    x = x.wrapping_add(0x9E37_79B9_7F4A_7C15);
    x = (x ^ (x >> 30)).wrapping_mul(0xBF58_476D_1CE4_E5B9);
    x = (x ^ (x >> 27)).wrapping_mul(0x94D0_49BB_1331_11EB);
    x ^ (x >> 31)
}

impl Policy for OverlayPolicy {
    fn mulligan(&mut self, g: &Game, p: u8, hand: &[Uid]) -> Vec<Uid> {
        self.base.mulligan(g, p, hand)
    }
    fn choose_action(&mut self, g: &Game, p: u8, actions: &[Action]) -> usize {
        if actions.len() == 1 {
            return 0;
        }
        self.n += 1;
        let s = mix(self.seed ^ mix(self.n));
        // the position as the player knows it: their own deck order and the opponent's hand redealt
        let mut h = g.clone_with([roster::build("mooo", s).unwrap(), roster::build("mooo", s + 1).unwrap()]);
        let mut rng = crate::rng::PyRandom::new(mix(s ^ 0x0E21) >> 11);
        crate::bot::search::determinize(&mut h, p, &mut rng);
        h.rng = crate::rng::PyRandom::new(mix(s ^ 0xABCD) >> 11);
        let planned = actions.iter().any(|a| matches!(a, Action::Ink(_)) || crate::bot::sanity::info_move(g, a));
        let (searched, a) = match overlay_move(&h, &self.bot, s % (1 << 40), self.steps, &[]) {
            Ok(x) => x,
            Err(e) => panic!("overlay_move: {e}"),
        };
        let mut c = self.stats.get();
        c[0] += 1;
        c[1] += planned as u64;
        c[2] += (searched != a) as u64;
        self.stats.set(c);
        actions.iter().position(|b| *b == a).expect("the overlay picked an illegal move")
    }
    fn choose(&mut self, g: &Game, p: u8, kind: &'static str, options: &[Choice], info: &AskInfo) -> Option<usize> {
        self.base.choose(g, p, kind, options, info)
    }
    fn typed_decisions(&self) -> bool {
        self.base.typed_decisions()
    }
}


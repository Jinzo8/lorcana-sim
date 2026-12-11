//! The Rust search's move and rest-of-turn plan for the overlay (what rust/src/bin/advise.rs answered before the
//! whole advice moved here), with each step's position and what its effects did, for the plan text.

use std::cell::RefCell;
use std::rc::Rc;
use std::time::Instant;

use crate::bot::roster;
use crate::bot::search::SearchPolicy;
use crate::game::{Action, Game};
use crate::policy::{AskInfo, Choice, Policy, RandomPolicy};
use crate::replay::registry::{self as reg, Standin};
use crate::state::{Uid, Zone};

pub fn searcher(bot: &str, seed: u64) -> Result<SearchPolicy, String> {
    let s = roster::resolve(bot)?;
    let cfg = s.search.clone().ok_or_else(|| format!("{bot} has no search (try zach or mooo+search)"))?;
    // the bot as the roster builds it, so a turn planner under the search ("+turnplan+search", CODY, MATT) is kept
    // (before 2026-12-11 the overlay built the bare instincts and silently dropped it)
    let mut pol = SearchPolicy::wrap(roster::make_bot(&s, seed), cfg, seed);
    // the overlay asks the rollouts whether to ink, not the bot's "enough ink" rule (2026-12-10: 6 ink, 3 cards
    // in hand, the plan never inked)
    pol.cfg.ink_search = true;
    // don't ink a character another play this turn makes affordable (2026-12-11: inked Bobby Zimuruski, then
    // played Grandmother Willow, whose discount would have made Bobby free)
    pol.cfg.discount_hold = true;
    Ok(pol)
}

/// The game's own policies, which answer effect choices: our bot for us, MOOO for them.
pub fn policies(bot: &str, seed: u64, me: u8) -> Result<[Box<dyn Policy>; 2], String> {
    let mine = roster::build(bot, seed)?;
    let theirs = roster::build("mooo", seed + 1)?;
    Ok(if me == 0 { [mine, theirs] } else { [theirs, mine] })
}

/// The card a move puts into play or the inkwell (ink, play, shift, sing: the card itself, or the song).
pub fn main_card(a: &Action) -> Option<Uid> {
    match a {
        Action::Ink(u) | Action::Play(u) | Action::Shift(u, ..) | Action::Sing(u, _) => Some(*u),
        _ => None,
    }
}

/// advise.py's `blind`: inking or playing a card the sim doesn't know at all (no stats, no text).
pub fn blind(g: &Game, a: &Action) -> bool {
    main_card(a).is_some_and(|u| reg::standin(g.c(u).d.id) == Some(Standin::Unknown))
}

/// advise.py's `known_only`: the moves that don't rest on a blind guess (all of them if none is left).
pub fn known_only(g: &Game, acts: Vec<Action>) -> Vec<Action> {
    let keep: Vec<Action> = acts.iter().filter(|a| !blind(g, a)).cloned().collect();
    if keep.is_empty() {
        acts
    } else {
        keep
    }
}

/// Moves (Action::fmt text) the caller ruled out, on top of the blind ones.
fn allowed(g: &Game, acts: Vec<Action>, exclude: &[String]) -> Vec<Action> {
    let acts = known_only(g, acts);
    let keep: Vec<Action> = acts.iter().filter(|a| !exclude.contains(&a.fmt())).cloned().collect();
    if keep.is_empty() {
        acts
    } else {
        keep
    }
}

/// the picks so far: (note, the card picked)
type Notes = Rc<RefCell<Vec<(String, Option<Uid>)>>>;

/// Passes every question on to the wrapped policy and notes which cards a choice picked, like the Python engine's
/// log ("P0 picks X [kind]"), so the plan can say what an effect targeted.
struct Recorder {
    inner: Box<dyn Policy>,
    notes: Notes,
}

impl Policy for Recorder {
    fn mulligan(&mut self, g: &Game, p: u8, hand: &[Uid]) -> Vec<Uid> {
        self.inner.mulligan(g, p, hand)
    }
    fn choose_action(&mut self, g: &Game, p: u8, actions: &[Action]) -> usize {
        self.inner.choose_action(g, p, actions)
    }
    fn choose(&mut self, g: &Game, p: u8, kind: &'static str, options: &[Choice], info: &AskInfo) -> Option<usize> {
        let r = self.inner.choose(g, p, kind, options, info);
        match r.map(|i| options[i]) {
            Some(Choice::Int(i)) if kind == "choose_mode" => self.notes.borrow_mut().push((format!("P{p} chooses mode {}", i + 1), None)),
            Some(Choice::Card(u)) if (u as usize) < g.cards.len() => {
                let c = g.c(u);
                let whose = if c.owner == p { String::new() } else { format!(" (P{}'s)", c.owner) };
                self.notes.borrow_mut().push((format!("P{p} picks {}{whose} [{kind}]", c.d.full_name()), Some(u)));
            }
            _ => {}
        }
        r
    }
    fn decide(&mut self, g: &Game, p: u8, kind: &'static str, default: bool, uid: Option<Uid>) -> bool {
        self.inner.decide(g, p, kind, default, uid)
    }
    fn prefer(&mut self, g: &Game, p: u8, kind: &'static str, options: &[Uid], default: Uid) -> Uid {
        self.inner.prefer(g, p, kind, options, default)
    }
    fn typed_decisions(&self) -> bool {
        self.inner.typed_decisions()
    }
    fn has_decide(&self) -> bool {
        self.inner.has_decide()
    }
    fn has_prefer(&self) -> bool {
        self.inner.has_prefer()
    }
    fn last_ask(&self) -> Option<usize> {
        self.inner.last_ask()
    }
    fn options_shrunk(&mut self, asks: &[usize], len: usize) {
        self.inner.options_shrunk(asks, len)
    }
}

pub struct Line {
    /// our moves, best first
    pub plan: Vec<Action>,
    /// the position before each move of the plan
    pub games: Vec<Game>,
    /// what each move's effects did (picks, banishes, free plays)
    pub notes: Vec<Vec<String>>,
    /// after the plan (before its final "end turn")
    pub after: Game,
    /// "end" | "won" | "steps" | "replan" (a step found a card the game hasn't shown: plan again once it has)
    pub end: String,
    pub how: &'static str,
    /// the searched candidates (move, mean rollout win chance, rollouts) at plan step `scored_step`
    pub scores: Vec<(Action, f64, usize)>,
    pub scored_step: usize,
    /// set when `fill_ink` changed the search's order so the turn spends more of its ink (the card moved first)
    pub refit: Option<String>,
    pub ms: u64,
}

fn bare(g: &Game) -> Game {
    g.clone_with([Box::new(RandomPolicy::new(0, None)), Box::new(RandomPolicy::new(0, None))])
}

/// advise._unseen: the cards nobody at the table has seen (both decks, in order, and the opponent's unshown hand),
/// which the advisor fills with sampled guesses.
fn unseen(g: &Game, me: u8) -> [Vec<Uid>; 3] {
    let op = g.pl(Game::opp(me));
    [g.pl(0).deck.clone(), g.pl(1).deck.clone(), op.hand.iter().copied().filter(|&u| !op.known_hand.contains(u)).collect()]
}

pub const UNKNOWN_NOTE: &str = "what it reveals or draws from a hidden deck is unknown until you see it";

/// What a move did besides itself, read from the positions before and after it: the picks its effects made,
/// cards that left play (banished, to hand or into the inkwell), cards discarded from hand, cards drawn (as a count)
/// and cards put into play for free. Like advise._play_step, a card that came out of a hidden zone (a deck, their
/// unshown hand) isn't named, since the game hasn't shown it yet, and a note says so; `stop` (the second value) is
/// set when such a card lands on our side or our deck's order changes, because the moves after it were chosen
/// around the sim's guess.
fn effects(before: &Game, after: &Game, me: u8, a: &Action, picks: Vec<(String, Option<Uid>)>) -> (Vec<String>, bool) {
    let picked: Vec<Uid> = picks.iter().filter_map(|x| x.1).collect();
    let mut out: Vec<String> = picks.into_iter().map(|x| x.0).collect();
    for p in 0..2u8 {
        for &u in &before.pl(p).play {
            if after.cards.len() <= u as usize {
                continue;
            }
            match after.c(u).zone {
                Zone::Discard => out.push(format!("{} is banished", after.c(u).d.full_name())),
                Zone::Inkwell => out.push(format!("{} goes to the inkwell", after.c(u).d.full_name())),
                Zone::Hand => out.push(format!("returns {} to hand", after.c(u).d.full_name())),
                _ => {}
            }
        }
        for &u in &before.pl(p).hand {
            if after.c(u).zone == Zone::Discard && Some(u) != main_card(a) {
                out.push(format!("P{p} discards {}", after.c(u).d.full_name()));
            }
        }
        // drawn cards by count only; a card picked from the top of the deck is counted by its pick already
        let drawn = after.pl(p).hand.iter().filter(|&&u| before.c(u).zone == Zone::Deck && !picked.contains(&u)).count();
        if drawn > 0 {
            out.push(format!("P{p} draws {drawn}"));
        }
        for &u in &after.pl(p).play {
            if before.c(u).zone != Zone::Play && Some(u) != main_card(a) && before.c(u).zone != Zone::Under {
                out.push(format!("P{p} plays {} for free", after.c(u).d.full_name()));
            }
        }
    }
    let (b, n) = (unseen(before, me), unseen(after, me));
    let hidden: Vec<Uid> = b.iter().flatten().copied().collect();
    let moved: Vec<Uid> = hidden.iter().copied().filter(|&u| after.c(u).zone != before.c(u).zone).collect();
    let reordered: Vec<bool> = (0..2).map(|i| n[i].iter().copied().filter(|u| hidden.contains(u)).collect::<Vec<_>>() != b[i]).collect();
    let touched = !moved.is_empty() || reordered.iter().any(|&r| r);
    let stop = reordered[me as usize] || moved.iter().any(|&u| after.c(u).owner == me);
    let names: Vec<&str> = moved.iter().map(|&u| after.c(u).d.full()).collect();
    out.retain(|l| !names.iter().any(|nm| l.contains(nm)));
    if touched {
        out.push(UNKNOWN_NOTE.to_string());
    }
    (out, stop)
}

/// What a plan leaves for us, for comparing two orders of the same turn: our lore, our ink, our characters in
/// play, minus their characters in play.
fn outcome(h: &Game, me: u8) -> (i32, usize, usize, i64) {
    let o = Game::opp(me);
    (h.pl(me).lore, h.pl(me).inkwell.len(), h.chars(me).len(), -(h.chars(o).len() as i64))
}

/// (moves, how it ended, the game after, the search's scored options at its first searched decision)
type Moves = (Vec<Action>, String, Game, Option<(usize, Vec<(Action, f64, usize)>)>);

/// Play `prefix`, then keep asking the search until the turn ends. None if one of the first `must` prefix moves
/// isn't legal; the prefix moves after those are followed while they stay legal, and the search takes over from
/// the first that isn't.
#[allow(clippy::too_many_arguments)]
fn play_line(g: &Game, bot: &str, seed: u64, me: u8, pol: &mut SearchPolicy, prefix: &[Action], must: usize, steps: usize,
             exclude: &[String]) -> Result<Option<Moves>, String> {
    let mut h = g.clone_with(policies(bot, seed, me)?);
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
            let acts = allowed(&h, h.legal_actions(), exclude);
            let j = pol.choose_action(&h, me, &acts);
            if scored.is_none() && pol.last_how == "search" {
                scored = Some((k, pol.last_scores.clone()));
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
/// turn's ink (so the ink choice sees what was found), then the rest in the plan's order. Each change is kept only
/// if the turn ends no worse (outcome). Up to two information moves; advisor/advise.py _info_first does the same
/// for the Python AI.
#[allow(clippy::too_many_arguments)]
fn info_first(g: &Game, bot: &str, seed: u64, me: u8, pol: &mut SearchPolicy, mut line: Moves, steps: usize,
              exclude: &[String]) -> Result<Moves, String> {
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
            match play_line(g, bot, seed, me, pol, &prefix, fixed + 1, steps, exclude)? {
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

/// Use all the ink (Hayden 2026-12-11: turn 2, 3 ink, Pluto - Friendly Pooch, Mickey Mouse - Best in Town and
/// Grandmother Willow - Ancient Advisor in hand: the plan played Pluto then Mickey and left 1 ink unused, while
/// Willow first makes the next character 1 cheaper and fits all three). The search judges one move at a time on a
/// few rollouts, so an order that wastes ink can win by noise or by the bot's own pick standing. When the plan
/// ends with ink unused and a cheap card still in hand, try that card in front of each of the plan's first plays
/// (the rest of the plan followed while legal, then the search again) and keep the order that ends best by
/// `outcome` (strictly better: more lore, more characters). Returns the line and the card moved, if any.
#[allow(clippy::too_many_arguments)]
fn fill_ink(g: &Game, bot: &str, seed: u64, me: u8, pol: &mut SearchPolicy, line: Moves, steps: usize,
            exclude: &[String]) -> Result<(Moves, Option<Uid>), String> {
    let left = line.2.ink_available(me);
    if line.1 == "won" || left <= 0 || line.2.active != me {
        return Ok((line, None));
    }
    let played: Vec<Uid> = line.0.iter().filter_map(main_card).collect();
    // where a card can go: in front of the plan's first two plays (shifts and songs count)
    let spots: Vec<usize> = line.0.iter().enumerate()
        .filter(|(_, a)| matches!(a, Action::Play(_) | Action::Shift(..) | Action::Sing(..)))
        .map(|(k, _)| k).take(2).collect();
    // cards still in hand afterwards, cheap enough that a discount or the spare ink could pay for them
    let cands: Vec<Uid> = line.2.pl(me).hand.iter().copied()
        .filter(|&u| !played.contains(&u) && g.pl(me).hand.contains(&u) && g.c(u).d.cost <= left + 1).collect();
    let body: Vec<Action> = line.0.iter().filter(|a| **a != Action::End).cloned().collect();
    let mut best: Option<(Moves, Uid)> = None;
    for &k in &spots {
        for &u in &cands {
            let mv = Action::Play(u);
            let mut prefix: Vec<Action> = body[..k].to_vec();
            prefix.push(mv.clone());
            prefix.extend(body[k..].iter().cloned());
            // the prefix up to the moved card must be legal as is, and the card must be a move the caller allows
            let Some(alt) = play_line(g, bot, seed, me, pol, &prefix, k + 1, steps, exclude)? else { continue };
            if blind(g, &mv) || exclude.contains(&mv.fmt()) {
                continue;
            }
            let bar = best.as_ref().map(|b| &b.0).unwrap_or(&line);
            if alt.1 != "won" && outcome(&alt.2, me) > outcome(&bar.2, me) && alt.2.ink_available(me) < bar.2.ink_available(me) {
                best = Some((alt, u));
            }
        }
    }
    Ok(match best {
        Some((alt, u)) => (alt, Some(u)),
        None => (line, None),
    })
}

/// The search's move in `g` and the rest of our turn (at most `steps` moves), each later move asked of the same
/// search on a copy of the game, information first; then the plan played once more on a copy that notes what each
/// move's effects did, stopping where a move finds a card the game hasn't shown. `exclude`: moves (Action::fmt
/// text) it must not pick.
pub fn search_line_ex(g: &Game, bot: &str, seed: u64, me: u8, steps: usize, exclude: &[String]) -> Result<Line, String> {
    let t0 = Instant::now();
    if g.active != me {
        return Err("not our turn".into());
    }
    let mut pol = searcher(bot, seed)?;
    let acts = allowed(g, g.legal_actions(), exclude);
    let i = pol.choose_action(g, me, &acts);
    let best = acts[i].clone();
    let how = if pol.last_how.is_empty() { "only" } else { pol.last_how };
    // the move's own scores, or (after an ink drop or a forced move, which aren't searched) the first searched
    // decision of the plan, so the overlay can still show the options
    let mut scores = pol.last_scores.clone();
    let mut scored_step = 0usize;
    let first = play_line(g, bot, seed, me, &mut pol, &[best], 1, steps, exclude)?.ok_or("the move isn't legal")?;
    if scores.is_empty() {
        if let Some((k, sc)) = first.3.clone() {
            scores = sc;
            scored_step = k;
        }
    }
    let moves = info_first(g, bot, seed, me, &mut pol, first, steps, exclude)?;
    let (moves, refit) = fill_ink(g, bot, seed, me, &mut pol, moves, steps, exclude)?;
    let refit = refit.map(|u| g.c(u).d.full_name());

    // play the plan again (same game, same fresh policies: the same game) and note what each move did
    let notes: Notes = Rc::new(RefCell::new(Vec::new()));
    let [a0, a1] = policies(bot, seed, me)?;
    let wrap = |p: Box<dyn Policy>| -> Box<dyn Policy> { Box::new(Recorder { inner: p, notes: notes.clone() }) };
    let mut h = g.clone_with([wrap(a0), wrap(a1)]);
    let mut line = Line { plan: vec![], games: vec![], notes: vec![], after: bare(g), end: moves.1.clone(), how,
                          scores, scored_step, refit, ms: 0 };
    for a in &moves.0 {
        if !h.legal_actions().contains(a) {
            line.end = "steps".into(); // can't happen (same game, same policies); stop the plan if it does
            break;
        }
        line.plan.push(a.clone());
        line.games.push(bare(&h));
        if *a == Action::End {
            line.notes.push(vec![]);
            break;
        }
        notes.borrow_mut().clear();
        let res = h.do_action(a);
        let picks = std::mem::take(&mut *notes.borrow_mut());
        let (ns, stop) = effects(line.games.last().unwrap(), &h, me, a, picks);
        line.notes.push(ns);
        if res.is_err() || h.ended {
            line.end = "won".into();
            break;
        }
        if stop {
            line.end = "replan".into();
            break;
        }
    }
    line.after = bare(&h);
    line.ms = t0.elapsed().as_millis() as u64;
    Ok(line)
}

pub fn search_line(g: &Game, bot: &str, seed: u64, me: u8, steps: usize) -> Result<Line, String> {
    search_line_ex(g, bot, seed, me, steps, &[])
}

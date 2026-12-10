//! The overlay's move choice in Rust (advisor/advise.py calls it through lorcana/rust.py).
//!
//! Reads one JSON request per line on stdin and writes one JSON answer per line:
//!
//!   request: {"state": <advisor state, as advisor/advise.py passes to build_game>, "bot": "mooo+search", "seed": 1,
//!             "plan_steps": 12, "exclude": ["play 12", ..]}
//!            `exclude`: moves (Action::fmt text) the search must not pick, e.g. playing a card the sim doesn't know
//!   answer:  {"best": "play 12", "how": "search", "scores": [["play 12", 0.61, 16], ..], "scored_step": 0,
//!             "plan": ["play 12", ..],
//!             "plan_end": "end" | "won" | "steps" | "error: .."}
//!            moves are Action::fmt text (the same as rust/parity/py_trace.py fmt_action, so Python maps them onto
//!            its own legal actions); scores are each searched candidate's mean rollout win chance and rollout count,
//!            at plan step `scored_step` (0 unless the move itself wasn't searched, e.g. an ink drop)
//!
//! The game is built by replay::advisor::build_game (a port of advisor/state.py build_game, same seed, same uids).
//! "bot" is any roster name with a search (bot/roster.rs); the opponent side is played by MOOO in the plan.

use std::io::{BufRead, Write};
use std::time::Instant;

use lorcana::bot::human::HumanPolicy;
use lorcana::bot::roster;
use lorcana::bot::search::SearchPolicy;
use lorcana::policy::Policy;
use lorcana::replay::advisor::build_game;
use lorcana::{Action, Game};
use serde_json::{json, Value};

fn searcher(bot: &str, seed: u64) -> Result<SearchPolicy, String> {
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
fn outcome(h: &Game, me: u8) -> (i32, usize, usize, i64) {
    let o = Game::opp(me);
    (h.pl(me).lore, h.pl(me).inkwell.len(), h.chars(me).len(), -(h.chars(o).len() as i64))
}

type Line = (Vec<Action>, String, Game, Option<(usize, Vec<Value>)>);

fn fmt_scores(p: &SearchPolicy) -> Vec<Value> {
    p.last_scores.iter().map(|(a, m, n)| json!([a.fmt(), m, n])).collect()
}

/// Play `prefix`, then keep asking the search until the turn ends: (moves, how it ended, the game after).
/// None if one of the first `must` prefix moves isn't legal; the prefix moves after those are followed while they
/// stay legal, and the search takes over from the first that isn't. Also the search's scored options at its first searched decision.
fn play_line(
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
fn info_first(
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
        let want = |a: &Action| if infos < 2 { lorcana::bot::sanity::info_move(g, a) } else { matches!(a, Action::Ink(_)) };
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

fn allowed(acts: Vec<Action>, exclude: &[String]) -> Vec<Action> {
    let keep: Vec<Action> = acts.iter().filter(|a| !exclude.contains(&a.fmt())).cloned().collect();
    if keep.is_empty() {
        acts
    } else {
        keep
    }
}

fn answer(req: &Value) -> Result<Value, String> {
    let t0 = Instant::now();
    let state = req.get("state").ok_or("needs a state")?;
    let bot = req.get("bot").and_then(|v| v.as_str()).unwrap_or("mooo+search");
    let seed = req.get("seed").and_then(|v| v.as_u64()).unwrap_or(1);
    let steps = req.get("plan_steps").and_then(|v| v.as_u64()).unwrap_or(12) as usize;
    let exclude: Vec<String> = req
        .get("exclude")
        .and_then(|v| v.as_array())
        .map(|v| v.iter().filter_map(|x| x.as_str().map(String::from)).collect())
        .unwrap_or_default();
    let me = state.get("me").and_then(|v| v.as_u64()).unwrap_or(0) as u8;

    // the game's own policies answer effect choices while the plan is played out: our bot for us, MOOO for them
    let mine = roster::build(bot, seed)?;
    let theirs = roster::build("mooo", seed + 1)?;
    let pols: [Box<dyn Policy>; 2] = if me == 0 { [mine, theirs] } else { [theirs, mine] };
    let built = build_game(state, pols, seed)?;
    let g: Game = built.game;
    if g.active != me {
        return Err("not our turn".into());
    }
    let mut pol = searcher(bot, seed)?;

    let acts = allowed(g.legal_actions(), &exclude);
    let i = pol.choose_action(&g, me, &acts);
    let best = acts[i].clone();
    let how = if pol.last_how.is_empty() { "only" } else { pol.last_how };
    // the move's own scores, or (after an ink drop or a forced move, which aren't searched) the first searched
    // decision of the plan, so the overlay can still show the options
    let mut scores = fmt_scores(&pol);
    let mut scored_step = 0usize;

    // the rest of the turn: keep asking the same search on a copy of the game
    let first = play_line(&g, bot, seed, &mut pol, &[best], 1, steps, &exclude)?.ok_or("the move isn't legal")?;
    if scores.is_empty() {
        // after an ink drop (not searched): the options of the plan's first searched decision
        if let Some((k, sc)) = first.3.clone() {
            scores = sc;
            scored_step = k;
        }
    }
    let line = info_first(&g, bot, seed, &mut pol, first, steps, &exclude)?;
    let (plan, end) = (line.0.iter().map(|a| a.fmt()).collect::<Vec<_>>(), line.1);
    let best = plan[0].clone();
    let ids: Vec<&str> = g.cards.iter().map(|c| c.d.id).collect();
    Ok(json!({"ids": ids, "best": best, "how": how, "scores": scores, "scored_step": scored_step, "plan": plan, "plan_end": end,
              "ms": t0.elapsed().as_millis() as u64}))
}

fn main() {
    let stdin = std::io::stdin();
    let mut out = std::io::stdout().lock();
    for line in stdin.lock().lines() {
        let line = match line {
            Ok(l) => l,
            Err(_) => break,
        };
        if line.trim().is_empty() {
            continue;
        }
        let res = serde_json::from_str::<Value>(&line)
            .map_err(|e| format!("bad json: {e}"))
            .and_then(|req| answer(&req))
            .unwrap_or_else(|e| json!({"error": e}));
        writeln!(out, "{res}").unwrap();
        out.flush().unwrap();
    }
}

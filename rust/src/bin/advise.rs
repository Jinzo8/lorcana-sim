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
    Ok(SearchPolicy::wrap(Box::new(HumanPolicy::new(s.cfg.clone(), seed)), cfg, seed))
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
    let fmt_scores = |p: &SearchPolicy| -> Vec<Value> { p.last_scores.iter().map(|(a, m, n)| json!([a.fmt(), m, n])).collect() };
    // the move's own scores, or (after an ink drop or a forced move, which aren't searched) the first searched
    // decision of the plan, so the overlay can still show the options
    let mut scores = fmt_scores(&pol);
    let mut scored_step = 0usize;

    // the rest of the turn: keep asking the same search on a copy of the game
    let mine = roster::build(bot, seed)?;
    let theirs = roster::build("mooo", seed + 1)?;
    let pols: [Box<dyn Policy>; 2] = if me == 0 { [mine, theirs] } else { [theirs, mine] };
    let mut h = g.clone_with(pols);
    let mut plan = vec![best.fmt()];
    let mut end = "steps".to_string();
    let mut a = best;
    for k in 0..steps {
        if a == Action::End {
            end = "end".into();
            break;
        }
        if h.do_action(&a).is_err() || h.ended {
            end = "won".into();
            break;
        }
        if h.active != me || k + 1 == steps {
            break;
        }
        let acts = allowed(h.legal_actions(), &exclude);
        let j = pol.choose_action(&h, me, &acts);
        a = acts[j].clone();
        plan.push(a.fmt());
        if scores.is_empty() && pol.last_how == "search" {
            scores = fmt_scores(&pol);
            scored_step = plan.len() - 1;
        }
    }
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

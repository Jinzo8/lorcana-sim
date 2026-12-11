//! The overlay's advice in Rust (advisor/advise.py calls it through lorcana/rust.py, one long-running process).
//!
//! Reads one JSON request per line on stdin and writes one JSON answer per line.
//!
//! Full advice (rust/src/overlay): {"full": true, "state": <advisor state, as advisor/server.py passes to advise()>,
//!   "bot": "mooo+search", "seed": 1, "plan_steps": 12, "root": <repo folder, for docs/playbook.md and
//!   lorcana/mulligan_weights.json; default: three folders up from this binary>}
//!   -> the same dict as advisor/advise.py advise() ("best", "plan", "ranking", "race", "thinking", "tips",
//!      "matchup_tips", "mulligan", ...), or {"error": ..} when Python should answer instead.
//!
//! Move only (the older protocol, still used when Python builds the rest itself):
//!   request: {"state": .., "bot": "mooo+search", "seed": 1, "plan_steps": 12, "exclude": ["play 12", ..],
//!             "ink_allow": ["14-68"]}   (optional: the only card ids it may ink; [] = no ink)
//!            `exclude`: moves (Action::fmt text) the search must not pick, e.g. playing a card the sim doesn't know
//!   answer:  {"best": "play 12", "how": "search", "scores": [["play 12", 0.61, 16], ..], "scored_step": 0,
//!             "plan": ["play 12", ..], "plan_end": "end" | "won" | "steps"}
//!            moves are Action::fmt text (the same as rust/parity/py_trace.py fmt_action, so Python maps them onto
//!            its own legal actions); scores are each searched candidate's mean rollout win chance and rollout count,
//!            at plan step `scored_step` (0 unless the move itself wasn't searched, e.g. an ink drop)
//!
//! The game is built by replay::advisor::build_game (a port of advisor/state.py build_game, same seed, same uids).
//! "bot" is any roster name with a search (bot/roster.rs); the opponent side is played by MOOO in the plan.

use std::io::{BufRead, Write};

use lorcana::overlay::{self, line};
use lorcana::replay::advisor::build_game;
use serde_json::{json, Value};

fn answer(req: &Value) -> Result<Value, String> {
    if req.get("full").and_then(|v| v.as_bool()).unwrap_or(false) {
        return overlay::advise(req);
    }
    let state = req.get("state").ok_or("needs a state")?;
    let bot = req.get("bot").and_then(|v| v.as_str()).unwrap_or(lorcana::overlay::DEFAULT_BOT);
    let seed = req.get("seed").and_then(|v| v.as_u64()).unwrap_or(1);
    let steps = req.get("plan_steps").and_then(|v| v.as_u64()).unwrap_or(12) as usize;
    let exclude: Vec<String> = req
        .get("exclude")
        .and_then(|v| v.as_array())
        .map(|v| v.iter().filter_map(|x| x.as_str().map(String::from)).collect())
        .unwrap_or_default();
    let me = state.get("me").and_then(|v| v.as_u64()).unwrap_or(0) as u8;
    let built = build_game(state, line::policies(bot, seed, me)?, seed)?;
    let g = built.game;
    // `ink_allow`: the only card ids the search may ink this turn ([] = no ink at all). For replays of a human turn
    // from a partial hand (tools/spectate_vs_bot.py --human-ink), where any other ink would spend a card they played
    let mut exclude = exclude;
    if let Some(allow) = req.get("ink_allow").and_then(|v| v.as_array()) {
        let allow: Vec<&str> = allow.iter().filter_map(|x| x.as_str()).collect();
        for &u in &g.pl(me).hand {
            if !allow.contains(&g.c(u).d.id) {
                exclude.push(lorcana::Action::Ink(u).fmt());
            }
        }
    }
    let ln = line::search_line_ex(&g, bot, seed, me, steps, &exclude)?;
    let fmt = |v: &[lorcana::Action]| v.iter().map(|a| a.fmt()).collect::<Vec<_>>();
    let scores: Vec<Value> = ln.scores.iter().map(|(a, m, n)| json!([a.fmt(), m, n])).collect();
    let ids: Vec<&str> = g.cards.iter().map(|c| c.d.id).collect();
    Ok(json!({"ids": ids, "best": ln.plan[0].fmt(), "how": ln.how, "scores": scores, "scored_step": ln.scored_step,
              "plan": fmt(&ln.plan), "plan_end": ln.end, "ms": ln.ms}))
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
        // a panic in one request (a card the port gets wrong) answers that request with an error, not a dead process
        let res = std::panic::catch_unwind(|| {
            serde_json::from_str::<Value>(&line).map_err(|e| format!("bad json: {e}")).and_then(|req| answer(&req))
        })
        .unwrap_or_else(|_| Err("panic in the Rust advisor".into()))
        .unwrap_or_else(|e| json!({"error": e}));
        writeln!(out, "{res}").unwrap();
        out.flush().unwrap();
    }
}

//! The value model's win chance on positions from human games (spectated duels.ink games, advisor state format).
//!
//!   humanvalue < states.jsonl > values.jsonl
//!
//! Each input line: {"state": <advisor state>, "p": seat, "seeds": 4}. Each output line: {"v": mean win chance for p
//! over the seeds (hidden hands and decks are redealt per seed), "vs": [per seed]} or {"error": ..}.
//! Used by tools/spectate_value.py to find where the model (trained on bot games) misjudges human positions.
use std::io::{BufRead, Write};

use lorcana::bot::roster;
use lorcana::policy::Policy;
use lorcana::replay::advisor::build_game;
use serde_json::{json, Value};

fn one(req: &Value) -> Result<Value, String> {
    let state = req.get("state").ok_or("needs a state")?;
    let p = req.get("p").and_then(|v| v.as_u64()).ok_or("needs p")? as u8;
    let seeds = req.get("seeds").and_then(|v| v.as_u64()).unwrap_or(4);
    let mut vs = vec![];
    for s in 0..seeds {
        let pols: [Box<dyn Policy>; 2] = [roster::build("mooo", s)?, roster::build("mooo", s + 1)?];
        let g = build_game(state, pols, 1000 + s)?.game;
        vs.push(lorcana::value::win_prob(&g, p));
    }
    let v = vs.iter().sum::<f64>() / vs.len() as f64;
    Ok(json!({"v": v, "vs": vs}))
}

fn main() {
    let stdin = std::io::stdin();
    let mut out = std::io::stdout().lock();
    for line in stdin.lock().lines().map_while(Result::ok) {
        if line.trim().is_empty() {
            continue;
        }
        let res = serde_json::from_str::<Value>(&line)
            .map_err(|e| format!("bad json: {e}"))
            .and_then(|r| one(&r))
            .unwrap_or_else(|e| json!({"error": e}));
        writeln!(out, "{res}").unwrap();
    }
}

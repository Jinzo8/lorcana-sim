//! Play bot-vs-bot games (CODY, MATT, MOOO) for the Python tools (lorcana/rust.py). Reads one JSON job per line on
//! stdin and writes one JSON result per line, in finishing order:
//!
//!   job:    {"id": .., "bots": ["cody", "matt"], "pol_seeds": [s0, s1], "decks": [deck0, deck1], "seed": s, "first": 0|1|null}
//!           a deck is a list of card ids or a named deck; bots, seeds and decks are by seat
//!   result: {"id": .., "winner": 0|1|null, "turn": g.turn, "lore": [..], "turn_stats": [[[q, c, ch, ink_left], ..], ..],
//!            "mull": [cards put back, ..]}
//!
//!     games [--threads N] < jobs.jsonl > results.jsonl

use std::io::{BufRead, Write};
use std::sync::{Arc, Mutex};

use lorcana::bot::human::{bot_config, HumanPolicy};
use lorcana::cards::{by_id, deck};
use lorcana::policy::Policy;
use lorcana::Game;
use serde_json::{json, Value};

fn deck_of(v: &Value) -> Result<Vec<u16>, String> {
    match v {
        Value::String(name) => deck(name).ok_or_else(|| format!("unknown deck {name}")),
        Value::Array(ids) => ids
            .iter()
            .map(|i| {
                let id = i.as_str().ok_or("card ids must be strings")?;
                by_id(id).map(|d| d.idx).ok_or_else(|| format!("unknown card {id}"))
            })
            .collect(),
        _ => Err("a deck is a name or a list of card ids".into()),
    }
}

fn play(job: &Value) -> Result<Value, String> {
    let mut pols: Vec<Box<dyn Policy>> = Vec::new();
    for seat in 0..2 {
        let name = job["bots"][seat].as_str().ok_or("bots: two names")?;
        let mut cfg =
            bot_config(name).ok_or_else(|| format!("{name} has no Rust port (cody, matt, mooo, kriston-lite)"))?;
        if let Some(w) = job["principles"][seat].as_f64() {
            cfg.principles = w; // optional per-seat override of the principles weight (logit per lore)
        }
        let seed = job["pol_seeds"][seat].as_u64().ok_or("pol_seeds: two non-negative integers")?;
        pols.push(Box::new(HumanPolicy::new(cfg, seed)));
    }
    let d0 = deck_of(&job["decks"][0])?;
    let d1 = deck_of(&job["decks"][1])?;
    let seed = job["seed"].as_u64().ok_or("seed: a non-negative integer")?;
    let first = job["first"].as_u64().map(|f| f as u8);
    let p1 = pols.pop().unwrap();
    let p0 = pols.pop().unwrap();
    let mut g = Game::new([&d0, &d1], [p0, p1], seed, first);
    let w = g.play_game();
    Ok(json!({
        "id": job["id"],
        "winner": w,
        "turn": g.turn,
        "lore": [g.players[0].lore, g.players[1].lore],
        "turn_stats": g.players.iter().map(|p| p.turn_stats.iter().map(|t| vec![t.0, t.1, t.2, t.3]).collect::<Vec<_>>()).collect::<Vec<_>>(),
        "mull": [g.players[0].mulligan_n, g.players[1].mulligan_n],
    }))
}

fn main() {
    let args: Vec<String> = std::env::args().collect();
    let threads = args
        .iter()
        .position(|a| a == "--threads")
        .and_then(|i| args.get(i + 1))
        .and_then(|n| n.parse().ok())
        .unwrap_or_else(|| std::thread::available_parallelism().map_or(1, |n| n.get()))
        .max(1);
    let jobs: Vec<Value> = std::io::stdin()
        .lock()
        .lines()
        .map_while(Result::ok)
        .filter(|l| !l.trim().is_empty())
        .map(|l| serde_json::from_str(&l).expect("a JSON job per line"))
        .collect();
    let jobs = Arc::new(jobs);
    let next = Arc::new(Mutex::new(0usize));
    let out = Arc::new(Mutex::new(std::io::stdout()));
    let workers: Vec<_> = (0..threads)
        .map(|_| {
            let (jobs, next, out) = (jobs.clone(), next.clone(), out.clone());
            std::thread::spawn(move || loop {
                let i = {
                    let mut n = next.lock().unwrap();
                    let i = *n;
                    *n += 1;
                    i
                };
                let Some(job) = jobs.get(i) else { break };
                let line = match play(job) {
                    Ok(r) => r,
                    Err(e) => json!({"id": job["id"], "error": e}),
                };
                let mut o = out.lock().unwrap();
                writeln!(o, "{line}").unwrap();
                o.flush().unwrap();
            })
        })
        .collect();
    for w in workers {
        w.join().unwrap();
    }
}

//! The overlay's move choice (src/overlay/bench.rs, what rust/src/bin/advise.rs suggests) playing whole games against the
//! roster bots, for tools/overlay_bench.py. The same jobs and results as src/bin/games.rs; a seat whose bot is
//! "overlay" or "overlay:<search bot>" (default mooo+search, as LORCANA_ADVISE_BOT) plays as the overlay. Results
//! also carry "overlay": [calls, calls that planned the turn, calls where info-first changed the move] for that seat.
//!
//!
//!   job:    {"id": .., "bots": ["cody", "matt"], "pol_seeds": [s0, s1], "decks": [deck0, deck1], "seed": s, "first": 0|1|null}
//!           a deck is a list of card ids or a named deck; bots, seeds and decks are by seat; a bot name may carry
//!           a search switch ("mooo+search", "mooo+search:turns=3", bot/roster.rs)
//!   result: {"id": .., "winner": 0|1|null, "turn": g.turn, "lore": [..], "turn_stats": [[[q, c, ch, ink_left], ..], ..],
//!            "mull": [cards put back, ..]}
//!
//!     overlay_bench [--threads N] < jobs.jsonl > results.jsonl

use std::io::{BufRead, Write};
use std::sync::{Arc, Mutex};

use lorcana::bot::roster;
use lorcana::overlay::bench::OverlayPolicy;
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
    let mut ov = None;
    for seat in 0..2 {
        let name = job["bots"][seat].as_str().ok_or("bots: two names")?;
        let seed = job["pol_seeds"][seat].as_u64().ok_or("pol_seeds: two non-negative integers")?;
        if name == "overlay" || name.starts_with("overlay:") {
            let bot = name.strip_prefix("overlay:").unwrap_or(lorcana::overlay::DEFAULT_BOT);
            let p = OverlayPolicy::new(bot, seed)?;
            ov = Some((seat, p.stats.clone()));
            pols.push(Box::new(p));
        } else {
            pols.push(roster::build(name, seed)?);
        }
    }
    let d0 = deck_of(&job["decks"][0])?;
    let d1 = deck_of(&job["decks"][1])?;
    let seed = job["seed"].as_u64().ok_or("seed: a non-negative integer")?;
    let first = job["first"].as_u64().map(|f| f as u8);
    let p1 = pols.pop().unwrap();
    let p0 = pols.pop().unwrap();
    let mut g = Game::new([&d0, &d1], [p0, p1], seed, first);
    let w = g.play_game();
    let stats = ov.map(|(seat, c)| {
        let c = c.get();
        json!({"seat": seat, "calls": c[0], "planned": c[1], "reordered": c[2]})
    });
    Ok(json!({
        "overlay": stats,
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

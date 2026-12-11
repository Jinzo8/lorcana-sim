//! `games` plus one result field, "lev_turn": the game turn seat 0 first has The Leviathan (12-125) in play, -1 if never.
//! Play bot-vs-bot games (CODY, MATT, MOOO) for the Python tools (lorcana/rust.py). Reads one JSON job per line on
//! stdin and writes one JSON result per line, in finishing order:
//!
//!   job:    {"id": .., "bots": ["cody", "matt"], "pol_seeds": [s0, s1], "decks": [deck0, deck1], "seed": s, "first": 0|1|null}
//!           a deck is a list of card ids or a named deck; bots, seeds and decks are by seat; a bot name may carry
//!           a search switch ("mooo+search", "mooo+search:turns=3", bot/roster.rs)
//!   result: {"id": .., "winner": 0|1|null, "turn": g.turn, "lore": [..], "turn_stats": [[[q, c, ch, ink_left], ..], ..],
//!            "mull": [cards put back, ..]}
//!
//!     games [--threads N] < jobs.jsonl > results.jsonl

use std::io::{BufRead, Write};
use std::sync::{Arc, Mutex};

use lorcana::bot::roster;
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

struct Watch { pol: Box<dyn Policy>, first: std::rc::Rc<std::cell::Cell<i32>> }
impl Watch { fn look(&self, g: &Game) { if self.first.get() < 0 && g.players[0].play.iter().any(|&u| g.c(u).d.id == "12-125") { self.first.set(g.turn); } } }
impl Policy for Watch {
    fn typed_decisions(&self) -> bool {
        self.pol.typed_decisions()
    }
    fn tracks_calls(&self) -> bool {
        self.pol.tracks_calls()
    }
    fn has_decide(&self) -> bool {
        self.pol.has_decide()
    }
    fn has_prefer(&self) -> bool {
        self.pol.has_prefer()
    }
    fn mulligan(&mut self, g: &Game, p: u8, hand: &[lorcana::Uid]) -> Vec<lorcana::Uid> { self.pol.mulligan(g, p, hand) }
    fn choose_action(&mut self, g: &Game, p: u8, actions: &[lorcana::game::Action]) -> usize { self.look(g); self.pol.choose_action(g, p, actions) }
    fn choose(&mut self, g: &Game, p: u8, kind: &'static str, options: &[lorcana::policy::Choice], info: &lorcana::policy::AskInfo) -> Option<usize> { self.look(g); self.pol.choose(g, p, kind, options, info) }
}

fn play(job: &Value) -> Result<Value, String> {
    let mut pols: Vec<Box<dyn Policy>> = Vec::new();
    for seat in 0..2 {
        let name = job["bots"][seat].as_str().ok_or("bots: two names")?;
        let seed = job["pol_seeds"][seat].as_u64().ok_or("pol_seeds: two non-negative integers")?;
        pols.push(roster::build(name, seed)?);
    }
    let d0 = deck_of(&job["decks"][0])?;
    let d1 = deck_of(&job["decks"][1])?;
    let seed = job["seed"].as_u64().ok_or("seed: a non-negative integer")?;
    let first = job["first"].as_u64().map(|f| f as u8);
    let lev = std::rc::Rc::new(std::cell::Cell::new(-1));
    let p1: Box<dyn Policy> = Box::new(Watch { pol: pols.pop().unwrap(), first: lev.clone() });
    let p0: Box<dyn Policy> = Box::new(Watch { pol: pols.pop().unwrap(), first: lev.clone() });
    let mut g = Game::new([&d0, &d1], [p0, p1], seed, first);
    let w = g.play_game();
    Ok(json!({
        "id": job["id"],
        "winner": w,
        "turn": g.turn,
        "lore": [g.players[0].lore, g.players[1].lore],
        "turn_stats": g.players.iter().map(|p| p.turn_stats.iter().map(|t| vec![t.0, t.1, t.2, t.3]).collect::<Vec<_>>()).collect::<Vec<_>>(),
        "lev_turn": lev.get(),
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

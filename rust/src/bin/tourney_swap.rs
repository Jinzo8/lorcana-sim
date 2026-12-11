//! Bot or deck? For every series of a knockout tournament (league_season --legs 0), replay the pairing N games
//! with the original decks and N games with the decks swapped, each bot going first in half of each set.
//!
//!   tourney_swap --entries ../results/tourney16/entries.json --games ../results/tourney16/run/games.jsonl
//!                --n 10 --seed 7 --out ../results/tourney16/swap.jsonl [--threads N]
//!
//! Output: one line per game {"a","b","swapped","a_deck","b_deck","a_first","seed","w"} (w = a's score). Resumable.
//! If a series winner also wins with the loser's deck, the bot carried the series; if it wins only on its own
//! deck, the deck did.

use std::collections::HashSet;
use std::io::Write;
use std::sync::{Arc, Mutex};

use lorcana::bot::roster;
use lorcana::cards::deck;
use lorcana::Game;
use serde_json::{json, Value};

fn arg<'a>(args: &'a [String], name: &str) -> Option<&'a str> {
    args.iter().position(|a| a == name).and_then(|i| args.get(i + 1)).map(|s| s.as_str())
}

fn main() {
    let args: Vec<String> = std::env::args().collect();
    let entries: Value = serde_json::from_str(&std::fs::read_to_string(arg(&args, "--entries").unwrap()).unwrap()).unwrap();
    let ent: Vec<(String, String, String)> = entries
        .as_array()
        .unwrap()
        .iter()
        .map(|e| (e["name"].as_str().unwrap().into(), e["bot"].as_str().unwrap().into(), e["deck"].as_str().unwrap().into()))
        .collect();
    let find = |n: &str| ent.iter().find(|e| e.0 == n).cloned().unwrap_or_else(|| panic!("no entry {n}"));
    let n: u64 = arg(&args, "--n").map_or(10, |x| x.parse().unwrap());
    let seed: u64 = arg(&args, "--seed").map_or(7, |x| x.parse().unwrap());
    let out = arg(&args, "--out").unwrap().to_string();
    // --a-first: the series' first-listed side goes first in every game; --no-swap: only the original decks
    let a_always = args.iter().any(|a| a == "--a-first");
    let no_swap = args.iter().any(|a| a == "--no-swap");
    let threads: usize = arg(&args, "--threads").map(|x| x.parse().unwrap()).unwrap_or_else(|| std::thread::available_parallelism().map_or(1, |n| n.get()));
    // the pairings, in the order they first appear
    let mut pairs: Vec<(String, String)> = Vec::new();
    for l in std::fs::read_to_string(arg(&args, "--games").unwrap()).unwrap().lines().filter(|l| !l.trim().is_empty()) {
        let v: Value = serde_json::from_str(l).unwrap();
        let (a, b) = (v["a"].as_str().unwrap().to_string(), v["b"].as_str().unwrap().to_string());
        if !pairs.iter().any(|p| (p.0 == a && p.1 == b) || (p.0 == b && p.1 == a)) {
            pairs.push((a, b));
        }
    }
    let have: HashSet<(String, String, bool, u64)> = std::fs::read_to_string(&out)
        .unwrap_or_default()
        .lines()
        .filter_map(|l| serde_json::from_str::<Value>(l).ok())
        .map(|v| (v["a"].as_str().unwrap().into(), v["b"].as_str().unwrap().into(), v["swapped"].as_bool().unwrap(), v["k"].as_u64().unwrap()))
        .collect();
    let mut jobs = Vec::new();
    for (p, (a, b)) in pairs.iter().enumerate() {
        for swapped in [false, true] {
            if swapped && no_swap {
                continue;
            }
            for k in 0..n {
                if !have.contains(&(a.clone(), b.clone(), swapped, k)) {
                    // same deal seed for the original and the swapped game k: only the decks' owners change
                    jobs.push((a.clone(), b.clone(), swapped, k, seed * 1_000_000 + p as u64 * 1000 + k));
                }
            }
        }
    }
    eprintln!("{} pairings, {} games to play", pairs.len(), jobs.len());
    let file = Arc::new(Mutex::new(std::fs::OpenOptions::new().create(true).append(true).open(&out).unwrap()));
    let jobs = Arc::new(jobs);
    let next = Arc::new(Mutex::new(0usize));
    let ent = Arc::new(ent.clone());
    let hs: Vec<_> = (0..threads)
        .map(|_| {
            let (jobs, next, file, ent) = (jobs.clone(), next.clone(), file.clone(), ent.clone());
            let a_always = a_always;
            std::thread::spawn(move || loop {
                let i = {
                    let mut x = next.lock().unwrap();
                    *x += 1;
                    *x - 1
                };
                let Some((a, b, swapped, k, s)) = jobs.get(i).cloned() else { break };
                let f = |n: &str| ent.iter().find(|e| e.0 == n).cloned().unwrap();
                let (ea, eb) = (f(&a), f(&b));
                let (da, db) = if swapped { (eb.2.clone(), ea.2.clone()) } else { (ea.2.clone(), eb.2.clone()) };
                let (dva, dvb) = (deck(&da).unwrap(), deck(&db).unwrap());
                let a_first = a_always || k % 2 == 0;
                let pa = roster::build(&ea.1, s * 13 + 1).unwrap();
                let pb = roster::build(&eb.1, s * 13 + 2).unwrap();
                let mut g = Game::new([&dva, &dvb], [pa, pb], s, Some(if a_first { 0 } else { 1 }));
                let w = match g.play_game() {
                    Some(0) => 1.0,
                    Some(_) => 0.0,
                    None => 0.5,
                };
                let line = json!({"a": a, "b": b, "swapped": swapped, "k": k, "a_deck": da, "b_deck": db, "a_first": a_first, "seed": s, "w": w});
                writeln!(file.lock().unwrap(), "{line}").unwrap();
            })
        })
        .collect();
    for h in hs {
        h.join().unwrap();
    }
    let _ = find;
}

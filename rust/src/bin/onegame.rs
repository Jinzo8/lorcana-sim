//! Plays one league game and prints its time and a fingerprint (for speed work that must not change play).
//! Usage: onegame --entries ../results/league16/entries.json --a ZACH --b ZACH-MCTS --seed 2000016 [--b-first]
use std::collections::hash_map::DefaultHasher;
use std::hash::{Hash, Hasher};
use std::time::Instant;

use lorcana::bot::roster;
use lorcana::cards::deck;
use lorcana::Game;
use serde_json::Value;

fn arg<'a>(args: &'a [String], name: &str) -> Option<&'a str> {
    args.iter().position(|a| a == name).and_then(|i| args.get(i + 1)).map(|s| s.as_str())
}

fn main() {
    let args: Vec<String> = std::env::args().collect();
    let path = std::path::PathBuf::from(arg(&args, "--entries").unwrap_or("../results/league16/entries.json"));
    let v: Value = serde_json::from_str(&std::fs::read_to_string(&path).unwrap()).unwrap();
    let decks: Value = std::fs::read_to_string(path.with_file_name("decks.json"))
        .ok()
        .and_then(|s| serde_json::from_str(&s).ok())
        .unwrap_or(Value::Null);
    let find = |n: &str| -> (String, Vec<u16>) {
        let e = v.as_array().unwrap().iter().find(|e| e["name"] == n).unwrap_or_else(|| panic!("no entry {n}"));
        let label = e["deck"].as_str().unwrap();
        let spec = decks[label]["ids"].as_str().map(String::from).unwrap_or_else(|| label.to_string());
        (e["bot"].as_str().unwrap().to_string(), deck(&spec).unwrap())
    };
    let (ba, da) = find(arg(&args, "--a").unwrap());
    let (bb, db) = find(arg(&args, "--b").unwrap());
    let seed: u64 = arg(&args, "--seed").unwrap().parse().unwrap();
    let a_first = !args.iter().any(|a| a == "--b-first");
    let t0 = Instant::now();
    let pa = roster::build(&ba, seed * 13 + 1).unwrap();
    let pb = roster::build(&bb, seed * 13 + 2).unwrap();
    let mut g = Game::new([&da, &db], [pa, pb], seed, Some(if a_first { 0 } else { 1 }));
    let w = g.play_game();
    let mut h = DefaultHasher::new();
    for p in 0..2 {
        g.pl(p).turn_stats.hash(&mut h);
        g.pl(p).lore.hash(&mut h);
    }
    g.turn.hash(&mut h);
    println!(
        "seed {seed} a_first {a_first} winner {w:?} lore [{}, {}] turns {} fp {:016x} time {:.1}s",
        g.pl(0).lore,
        g.pl(1).lore,
        g.turn,
        h.finish(),
        t0.elapsed().as_secs_f64()
    );
}

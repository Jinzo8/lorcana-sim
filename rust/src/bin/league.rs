//! tools/random_league.py on the Rust engine: a round robin of the named bots where both players get a random deck
//! every game and the opponent's colours are shown before the mulligan. Same jobs, seeds, decks, play order and
//! output lines as the Python runner, so a run on the same --seed plays the same deals.
//!
//! Usage: league --games 504 --seed 110000 [--bots cody,mooo,matt,zach (or "a|b" when a name holds a comma)] [--threads 4] [--out file.jsonl]
//!               [--skip zach] [--only zach] [--zach '<search config json>'] [--decks proven|classic|a,b,..]
//! --decks: the deck pool (cards::deck_pool). Default "proven" (decks.PROVEN_DECKS, since 2026-12-10); "classic" is
//! the old 8-deck pool (decks.DECKS), so runs from before then replay with --decks classic.
//! Bot names may carry a search switch ("mooo+search:depth=3", bot/roster.rs); --zach replaces ZACH's settings
//! (default: roster::zach_search).
use std::io::Write;
use std::sync::atomic::{AtomicUsize, Ordering};
use std::sync::{Arc, Mutex};
use std::time::Instant;

use lorcana::bot::matchup::{deck_colors, profile};
use lorcana::bot::roster;
use lorcana::bot::search::{SearchConfig, SearchPolicy};
use lorcana::cards::{deck, deck_pool};
use lorcana::policy::Policy;
use lorcana::rng::PyRandom;
use lorcana::Game;

fn make(name: &str, seed: u64, zach: &SearchConfig) -> Box<dyn Policy> {
    if name == "zach" {
        return Box::new(SearchPolicy::new(zach.clone(), seed));
    }
    roster::build(name, seed).unwrap_or_else(|e| panic!("{e}"))
}

fn play(names: &[String; 2], s: u64, reveal: bool, zach: &SearchConfig, pool: &[String]) -> String {
    let mut rng = PyRandom::new(s * 7919 + 17);
    let decks = [rng.choice(pool).clone(), rng.choice(pool).clone()];
    let first = rng.randbelow(2) as u8;
    let pols = [make(&names[0], s * 13 + 1, zach), make(&names[1], s * 13 + 2, zach)];
    let (da, db) = (deck(&decks[0]).unwrap(), deck(&decks[1]).unwrap());
    let mut g = Game::new([&da, &db], pols, s, Some(first));
    g.reveal_colors = reveal;
    let w = g.play_game();
    let ds = [&da, &db];
    let speeds: Vec<serde_json::Value> = (0..2)
        .map(|q| match profile(deck_colors(ds[1 - q])) {
            Some(pr) => serde_json::Value::from(pr.speed.py()),
            None => serde_json::Value::Null,
        })
        .collect();
    let ts: Vec<Vec<[i32; 4]>> =
        g.players.iter().map(|p| p.turn_stats.iter().map(|t| [t.0, t.1, t.2, t.3]).collect()).collect();
    let v = serde_json::json!({
        "bots": names, "decks": decks, "first": first, "winner": w, "seed": s, "reveal": reveal,
        "mull": [g.players[0].mulligan_n, g.players[1].mulligan_n], "opp_speed": speeds,
        "turns": g.players.iter().map(|p| p.turn_stats.len()).sum::<usize>(),
        "lore": [g.players[0].lore, g.players[1].lore], "turn_stats": ts,
    });
    v.to_string()
}

fn main() {
    let args: Vec<String> = std::env::args().collect();
    let get = |k: &str| args.iter().position(|a| a == k).map(|i| args[i + 1].clone());
    let games: usize = get("--games").map(|x| x.parse().unwrap()).unwrap_or(504);
    let seed: u64 = get("--seed").map(|x| x.parse().unwrap()).unwrap_or(12000);
    // bots are separated by "," or, when a name holds a "," itself ("cody+search:depth=1,sims=24"), by "|"
    let bots_arg = get("--bots").unwrap_or("cody,mooo,matt,zach".into());
    let sep = if bots_arg.contains('|') { '|' } else { ',' };
    let bots: Vec<String> = bots_arg.split(sep).map(|x| x.to_string()).collect();
    let threads: usize = get("--threads").map(|x| x.parse().unwrap()).unwrap_or(4);
    let skip = get("--skip");
    let only = get("--only");
    let reveal = !args.iter().any(|a| a == "--no-reveal");
    let pool = Arc::new(deck_pool(&get("--decks").unwrap_or_default()));
    for d in pool.iter() {
        deck(d).unwrap_or_else(|| panic!("unknown deck {d}"));
    }
    eprintln!("deck pool: {}", pool.join(","));
    let zach: SearchConfig = match get("--zach") {
        Some(j) => serde_json::from_str(&j).expect("bad --zach json"),
        None => roster::zach_search(),
    };
    eprintln!("zach config: {}", serde_json::to_string(&zach).unwrap());
    // jobs(): pairs in itertools.combinations order, seat order alternating within a pairing
    let mut pairs = vec![];
    for i in 0..bots.len() {
        for j in i + 1..bots.len() {
            pairs.push((bots[i].clone(), bots[j].clone()));
        }
    }
    let per = games / pairs.len();
    let mut jobs: Vec<([String; 2], u64)> = vec![];
    let mut i = 0u64;
    for (p, (a, b)) in pairs.iter().enumerate() {
        let n = per + if p < games % pairs.len() { 1 } else { 0 };
        for j in 0..n {
            let names = if j % 2 == 0 { [a.clone(), b.clone()] } else { [b.clone(), a.clone()] };
            jobs.push((names, seed + i));
            i += 1;
        }
    }
    jobs.retain(|(n, _)| {
        skip.as_ref().map_or(true, |s| !n.contains(s)) && only.as_ref().map_or(true, |s| n.contains(s))
    });
    // slowest (search-bot) games first
    jobs.sort_by_key(|(n, _)| !n.iter().any(|x| x == "zach"));
    let jobs = Arc::new(jobs);
    let next = Arc::new(AtomicUsize::new(0));
    let out: Arc<Mutex<Box<dyn Write + Send>>> = Arc::new(Mutex::new(match get("--out") {
        Some(f) => Box::new(std::fs::File::create(f).unwrap()),
        None => Box::new(std::io::stdout()),
    }));
    let t0 = Instant::now();
    let total = jobs.len();
    let hs: Vec<_> = (0..threads)
        .map(|_| {
            let (jobs, next, out, zach, pool) = (jobs.clone(), next.clone(), out.clone(), zach.clone(), pool.clone());
            std::thread::spawn(move || loop {
                let k = next.fetch_add(1, Ordering::SeqCst);
                if k >= jobs.len() {
                    break;
                }
                let line = play(&jobs[k].0, jobs[k].1, reveal, &zach, &pool);
                let mut o = out.lock().unwrap();
                writeln!(o, "{line}").unwrap();
                o.flush().unwrap();
                if (k + 1) % 25 == 0 {
                    eprintln!("{}/{} games, {:.0}s", k + 1, total, t0.elapsed().as_secs_f64());
                }
            })
        })
        .collect();
    for h in hs {
        h.join().unwrap();
    }
    eprintln!("{} games in {:.1}s on {} threads", total, t0.elapsed().as_secs_f64(), threads);
}

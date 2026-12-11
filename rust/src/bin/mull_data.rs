//! Opening-hand data for the learned mulligan (bot/mullmodel.rs).
//!
//!   mull_data --games 20000 --seed 1 [--bot mooo] [--opp mooo] [--decks proven] [--threads 4]
//!             [--hero-mull keep7|bot] --out hands.jsonl [--resume]
//!
//! Every game: a hero deck and an opponent deck from the pool (every ordered pairing in turn), a random seat and
//! play order. With `--hero-mull keep7` (default) the hero keeps its opening 7, so the hands are a fair sample of
//! random 7-card hands; with `bot` the hero mulligans as the bot does. The opponent mulligans as its bot does.
//! One JSON line per game: i, hero deck d, opponent deck o, hero went first f (0/1), dealt hand h (card ids),
//! cards sent back b, final hand k, opponent's mulligan count om, win w (1, 0, or null for a draw), turns t.
use std::io::Write;
use std::sync::{Arc, Mutex};
use std::time::Instant;

use lorcana::bot::roster;
use lorcana::cards::{deck, deck_pool};
use lorcana::policy::{AskInfo, Choice, Policy};
use lorcana::{Action, Game, Uid};

fn arg<'a>(args: &'a [String], name: &str) -> Option<&'a str> {
    args.iter().position(|a| a == name).and_then(|i| args.get(i + 1)).map(|s| s.as_str())
}

/// The hero: the bot's play, its own or no mulligan, and a record of the opening.
struct Hero {
    inner: Box<dyn Policy>,
    keep7: bool,
    rec: Arc<Mutex<(Vec<&'static str>, Vec<&'static str>)>>,
}
impl Policy for Hero {
    fn typed_decisions(&self) -> bool {
        self.inner.typed_decisions()
    }
    fn tracks_calls(&self) -> bool {
        self.inner.tracks_calls()
    }
    fn has_decide(&self) -> bool {
        self.inner.has_decide()
    }
    fn has_prefer(&self) -> bool {
        self.inner.has_prefer()
    }
    fn mulligan(&mut self, g: &Game, p: u8, hand: &[Uid]) -> Vec<Uid> {
        let back = if self.keep7 { vec![] } else { self.inner.mulligan(g, p, hand) };
        *self.rec.lock().unwrap() = (hand.iter().map(|&u| g.c(u).d.id).collect(), back.iter().map(|&u| g.c(u).d.id).collect());
        back
    }
    fn choose_action(&mut self, g: &Game, p: u8, actions: &[Action]) -> usize {
        self.inner.choose_action(g, p, actions)
    }
    fn choose(&mut self, g: &Game, p: u8, kind: &'static str, options: &[Choice], info: &AskInfo) -> Option<usize> {
        self.inner.choose(g, p, kind, options, info)
    }
    fn decide(&mut self, g: &Game, p: u8, kind: &'static str, default: bool, uid: Option<Uid>) -> bool {
        self.inner.decide(g, p, kind, default, uid)
    }
}

fn main() {
    let args: Vec<String> = std::env::args().collect();
    let games: u64 = arg(&args, "--games").map_or(1000, |x| x.parse().unwrap());
    let seed0: u64 = arg(&args, "--seed").map_or(1, |x| x.parse().unwrap());
    let threads: usize = arg(&args, "--threads").map_or(4, |x| x.parse().unwrap());
    let bot = arg(&args, "--bot").unwrap_or("mooo").to_string();
    let opp = arg(&args, "--opp").unwrap_or(&bot).to_string();
    let keep7 = arg(&args, "--hero-mull").unwrap_or("keep7") == "keep7";
    let reveal = args.iter().any(|a| a == "--reveal");
    let decks: Vec<String> = deck_pool(arg(&args, "--decks").unwrap_or(""));
    let out_path = arg(&args, "--out").expect("--out").to_string();
    let mut done = std::collections::HashSet::new();
    if args.iter().any(|a| a == "--resume") {
        for l in std::fs::read_to_string(&out_path).unwrap_or_default().lines() {
            if let Ok(v) = serde_json::from_str::<serde_json::Value>(l) {
                done.insert(v["i"].as_u64().unwrap());
            }
        }
    }
    let out = Arc::new(Mutex::new(
        std::fs::OpenOptions::new().create(true).append(true).open(&out_path).expect("--out"),
    ));
    let mut pairs = vec![];
    for a in &decks {
        for b in &decks {
            pairs.push((a.clone(), b.clone()));
        }
    }
    let jobs: Arc<Vec<u64>> = Arc::new((0..games).filter(|i| !done.contains(i)).collect());
    let next = Arc::new(Mutex::new(0usize));
    let t0 = Instant::now();
    let mut hs = vec![];
    for _ in 0..threads {
        let (jobs, next, out, pairs, bot, opp) = (jobs.clone(), next.clone(), out.clone(), pairs.clone(), bot.clone(), opp.clone());
        hs.push(std::thread::spawn(move || loop {
            let j = {
                let mut n = next.lock().unwrap();
                if *n >= jobs.len() {
                    break;
                }
                *n += 1;
                *n - 1
            };
            let i = jobs[j];
            let s = seed0 * 1_000_003 + i;
            let (dh, dop) = &pairs[(i as usize) % pairs.len()];
            let seat = ((i / pairs.len() as u64) % 2) as u8;
            let first = (((i / pairs.len() as u64) / 2) % 2) as u8;
            let rec = Arc::new(Mutex::new((vec![], vec![])));
            let hero: Box<dyn Policy> =
                Box::new(Hero { inner: roster::build(&bot, s * 13 + 1).unwrap(), keep7, rec: rec.clone() });
            let other = roster::build(&opp, s * 13 + 2).unwrap();
            let (da, db) = (deck(dh).unwrap(), deck(dop).unwrap());
            let (pols, ds): ([Box<dyn Policy>; 2], [&[u16]; 2]) =
                if seat == 0 { ([hero, other], [&da[..], &db[..]]) } else { ([other, hero], [&db[..], &da[..]]) };
            let mut g = Game::new(ds, pols, s, Some(first));
            g.reveal_colors = reveal;
            let w = g.play_game();
            let (h, b) = rec.lock().unwrap().clone();
            let mut k = h.clone();
            for c in &b {
                if let Some(x) = k.iter().position(|y| y == c) {
                    k.remove(x);
                }
            }
            let line = serde_json::json!({
                "i": i, "d": dh, "o": dop, "f": (first == seat) as u8, "h": h, "b": b,
                "om": g.players[1 - seat as usize].mulligan_n,
                "w": w.map(|x| (x == seat) as u8), "t": g.players.iter().map(|p| p.turn_stats.len()).sum::<usize>(),
            });
            writeln!(out.lock().unwrap(), "{line}").unwrap();
        }));
    }
    for h in hs {
        h.join().unwrap();
    }
    eprintln!("{} games in {:.0}s", jobs.len(), t0.elapsed().as_secs_f64());
}

//! Bot-vs-bot games (any roster names, with search switches) that also watch the Emerald/Ruby Leviathan line:
//! every The Leviathan that seat 0 plays, how it got there (hard cast or Retro Evolution Device), how many cards
//! were already put into the discard that turn when it entered (its banish needs 2), and whether the banish fired.
//!
//!     combo_run --a starscreen --b mooo --deck-a emerald-ruby-worlds --deck-b princess-aggro-worlds \
//!               --games 1000 --seed 1210 --first 0 [--threads N] > games.jsonl
//!
//! One JSON line per game: winner, turns, lore, turn_stats, and `lev`: [{turn, via, banished, discarded, opp_chars,
//! opp_after, asks}], where `via` is "device" or "cast", `banished` is the card the Device banished, `discarded` the
//! discard-this-turn count as The Leviathan enters, `opp_chars` / `opp_after` the opposing characters then and at
//! seat 0's next decision (fewer = the banish fired), `asks` any questions asked in between.

use std::cell::RefCell;
use std::io::Write;
use std::rc::Rc;
use std::sync::{Arc, Mutex};

use lorcana::bot::roster;
use lorcana::cards::deck;
use lorcana::game::{Action, Game, Uid};
use lorcana::policy::{AskInfo, Choice, Policy};
use serde_json::{json, Value};

const LEVIATHAN: &str = "12-125";

#[derive(Default)]
struct Watch {
    lev: Vec<Value>,
    /// the Device's banished card, waiting for its dino_play
    pending: Option<String>,
}

struct Tracker {
    inner: Box<dyn Policy>,
    w: Rc<RefCell<Watch>>,
}

impl Tracker {
    fn entry(g: &Game, p: u8, via: &str, banished: Option<String>) -> Value {
        json!({"turn": g.turn, "via": via, "banished": banished, "discarded": g.pl(p).discarded_turn,
               "opp_chars": g.chars(Game::opp(p)).len()})
    }
}

impl Policy for Tracker {
    fn mulligan(&mut self, g: &Game, p: u8, hand: &[Uid]) -> Vec<Uid> {
        self.inner.mulligan(g, p, hand)
    }
    fn choose_action(&mut self, g: &Game, p: u8, actions: &[Action]) -> usize {
        {
            // the next decision after The Leviathan entered: how many opposing characters are left
            let mut w = self.w.borrow_mut();
            if let Some(last) = w.lev.last_mut() {
                if last.get("opp_after").is_none() {
                    last["opp_after"] = json!(g.chars(Game::opp(p)).len());
                }
            }
        }
        let i = self.inner.choose_action(g, p, actions);
        if let Action::Play(u) = &actions[i] {
            if g.c(*u).d.id == LEVIATHAN {
                // hard cast: paying for it puts nothing in the discard, so the count now is the count on entry
                self.w.borrow_mut().lev.push(Tracker::entry(g, p, "cast", None));
            }
        }
        i
    }
    fn choose(&mut self, g: &Game, p: u8, kind: &'static str, options: &[Choice], info: &AskInfo) -> Option<usize> {
        let r = self.inner.choose(g, p, kind, options, info);
        let pick = r.and_then(|k| options.get(k).copied());
        let mut w = self.w.borrow_mut();
        match (kind, pick) {
            ("dino_banish", Some(Choice::Card(u))) => w.pending = Some(g.c(u).d.full_name()),
            ("dino_play", Some(Choice::Card(u))) if g.c(u).d.id == LEVIATHAN => {
                // the banished character is already in the discard: this is the count The Leviathan sees
                let b = w.pending.take();
                w.lev.push(Tracker::entry(g, p, "device", b));
            }
            _ => {
                if let Some(last) = w.lev.last_mut() {
                    if last.get("opp_after").is_none() {
                        let mut k = last["asks"].as_array().cloned().unwrap_or_default();
                        k.push(json!(kind));
                        last["asks"] = json!(k);
                    }
                }
            }
        }
        r
    }
    fn decide(&mut self, g: &Game, p: u8, kind: &'static str, default: bool, uid: Option<Uid>) -> bool {
        self.inner.decide(g, p, kind, default, uid)
    }
}

fn arg<'a>(args: &'a [String], k: &str) -> Option<&'a str> {
    args.iter().position(|a| a == k).and_then(|i| args.get(i + 1)).map(|s| s.as_str())
}

fn play(a: &str, b: &str, da: &[u16], db: &[u16], seed: u64, first: Option<u8>) -> Result<Value, String> {
    let w = Rc::new(RefCell::new(Watch::default()));
    let p0: Box<dyn Policy> = Box::new(Tracker { inner: roster::build(a, seed * 31 + 1)?, w: w.clone() });
    let p1 = roster::build(b, seed * 31 + 2)?;
    let mut g = Game::new([da, db], [p0, p1], seed, first);
    let win = g.play_game();
    let lev = std::mem::take(&mut w.borrow_mut().lev);
    Ok(json!({
        "seed": seed, "first": first, "winner": win, "turn": g.turn,
        "lore": [g.players[0].lore, g.players[1].lore],
        "turn_stats": g.players.iter().map(|p| p.turn_stats.iter().map(|t| vec![t.0, t.1, t.2, t.3]).collect::<Vec<_>>()).collect::<Vec<_>>(),
        "lev": lev,
    }))
}

fn main() {
    let args: Vec<String> = std::env::args().collect();
    let a = arg(&args, "--a").unwrap_or("starscreen").to_string();
    let b = arg(&args, "--b").unwrap_or("mooo").to_string();
    let da = deck(arg(&args, "--deck-a").unwrap_or("emerald-ruby-worlds")).expect("deck-a");
    let db = deck(arg(&args, "--deck-b").unwrap_or("princess-aggro-worlds")).expect("deck-b");
    let games: u64 = arg(&args, "--games").and_then(|s| s.parse().ok()).unwrap_or(100);
    let seed0: u64 = arg(&args, "--seed").and_then(|s| s.parse().ok()).unwrap_or(1);
    let first: Option<u8> = arg(&args, "--first").and_then(|s| s.parse().ok());
    let threads: usize = arg(&args, "--threads").and_then(|s| s.parse().ok())
        .unwrap_or_else(|| std::thread::available_parallelism().map_or(1, |n| n.get()));
    roster::resolve(&a).expect("bot a");
    roster::resolve(&b).expect("bot b");
    let next = Arc::new(Mutex::new(0u64));
    let out = Arc::new(Mutex::new(std::io::stdout()));
    let ws: Vec<_> = (0..threads.max(1))
        .map(|_| {
            let (next, out, a, b, da, db) = (next.clone(), out.clone(), a.clone(), b.clone(), da.clone(), db.clone());
            std::thread::spawn(move || loop {
                let i = {
                    let mut n = next.lock().unwrap();
                    let i = *n;
                    *n += 1;
                    i
                };
                if i >= games {
                    break;
                }
                let f = first.or(Some((i % 2) as u8));
                let line = play(&a, &b, &da, &db, seed0 * 100000 + i, f)
                    .unwrap_or_else(|e| json!({"seed": seed0 * 100000 + i, "error": e}));
                let mut o = out.lock().unwrap();
                writeln!(o, "{line}").unwrap();
                o.flush().unwrap();
            })
        })
        .collect();
    for w in ws {
        w.join().unwrap();
    }
}

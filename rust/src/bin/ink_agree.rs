//! How often a bot inks the same card as a human did, on ink decisions rebuilt from replays (tools/hand_ink_data.py).
//!
//!   ink_agree ink.jsonl BOT [BOT ...] [--holdout 5] [--limit N] [--by-card]
//!
//! Each decision becomes a position (replay::advisor::build_game): the human's hand, that many cards in the inkwell,
//! the human's decklist for the deck, nothing in play. The bot's ink step (HumanPolicy::ink_step) picks; "held"
//! counts decisions where the bot would not ink at all (an empty board makes that rare). --holdout 5 keeps only the
//! games tools/fit_hand_ink.py held out (crc32(game id) % 5 == 0). Prints agreement per bot, and with --by-card how
//! often each card the human kept was inked by the bot.

use std::collections::HashMap;
use std::io::BufRead;

use lorcana::bot::greedy::quick;
use lorcana::bot::human::HumanPolicy;
use lorcana::bot::roster;
use lorcana::bot::search::Searchable;
use lorcana::replay::advisor::build_game;
use lorcana::Action;
use serde_json::{json, Value};

fn crc32(s: &str) -> u32 {
    let mut c: u32 = 0xFFFF_FFFF;
    for &b in s.as_bytes() {
        c ^= b as u32;
        for _ in 0..8 {
            c = if c & 1 != 0 { (c >> 1) ^ 0xEDB8_8320 } else { c >> 1 };
        }
    }
    !c
}

fn main() {
    let args: Vec<String> = std::env::args().skip(1).collect();
    let mut bots = vec![];
    let (mut holdout, mut limit, mut by_card) = (0u32, usize::MAX, false);
    let mut path = None;
    let mut i = 0;
    while i < args.len() {
        match args[i].as_str() {
            "--holdout" => {
                holdout = args[i + 1].parse().unwrap();
                i += 1;
            }
            "--limit" => {
                limit = args[i + 1].parse().unwrap();
                i += 1;
            }
            "--by-card" => by_card = true,
            a if path.is_none() => path = Some(a.to_string()),
            a => bots.push(a.to_string()),
        }
        i += 1;
    }
    let path = path.expect("ink.jsonl");
    let f = std::io::BufReader::new(std::fs::File::open(&path).unwrap());
    let rows: Vec<Value> = f
        .lines()
        .map(|l| serde_json::from_str::<Value>(&l.unwrap()).unwrap())
        .filter(|d| holdout == 0 || crc32(d["g"].as_str().unwrap()) % holdout == 0)
        .take(limit)
        .collect();
    let names = lorcana::cards::db();
    for bot in &bots {
        let spec = roster::resolve(bot).unwrap();
        let (mut n, mut agree, mut held, mut err) = (0, 0, 0, 0);
        // card -> (times the human inked it, times the bot inked it, times it was an option)
        let mut cards: HashMap<String, (u32, u32, u32)> = HashMap::new();
        for (k, d) in rows.iter().enumerate() {
            let hand: Vec<Value> = d["hand"].as_array().unwrap().iter().map(|c| json!({ "id": c })).collect();
            let st = json!({
                "me": 0, "active": 0, "first": if d["play"].as_bool().unwrap() { 0 } else { 1 },
                "turn": 2 * d["rnd"].as_i64().unwrap() - if d["play"].as_bool().unwrap() { 1 } else { 0 },
                "phase": "main", "my_deck": d["deck"],
                "players": [
                    {"lore": 0, "inked": false, "hand": hand, "inkwell_count": d["ink"], "ink_ready": d["ink"],
                     "deck_count": 60 - 7 - d["ink"].as_i64().unwrap(), "play": [], "discard": []},
                    {"lore": 0, "hand_count": 6, "deck_count": 45, "inkwell_count": d["ink"], "play": [], "discard": []}
                ]
            });
            let built = match build_game(&st, [quick(), quick()], k as u64) {
                Ok(b) => b,
                Err(_) => {
                    err += 1;
                    continue;
                }
            };
            let g = built.game;
            let acts = g.legal_actions();
            let inks: Vec<Action> = acts.iter().filter(|a| matches!(a, Action::Ink(_))).cloned().collect();
            if inks.len() < 2 {
                err += 1;
                continue;
            }
            let mut bp = HumanPolicy::new(spec.cfg.clone(), k as u64);
            n += 1;
            let human = d["c"].as_str().unwrap();
            let pick = match bp.ink_move(&g, 0, inks.clone(), &acts) {
                Ok(Action::Ink(u)) => Some(g.c(u).d.id),
                _ => {
                    held += 1;
                    None
                }
            };
            if pick == Some(lorcana::cards::by_id(human).map(|c| c.id).unwrap_or("?")) {
                agree += 1;
            }
            if by_card {
                let mut seen: Vec<&str> = vec![];
                for a in &inks {
                    if let Action::Ink(u) = a {
                        let id = g.c(*u).d.id;
                        if seen.contains(&id) {
                            continue;
                        }
                        seen.push(id);
                        let e = cards.entry(id.to_string()).or_default();
                        e.2 += 1;
                        if Some(id) == pick {
                            e.1 += 1;
                        }
                        if lorcana::cards::by_id(human).map(|c| c.id) == Some(id) {
                            e.0 += 1;
                        }
                    }
                }
            }
        }
        println!(
            "{bot}: {n} decisions, agree {:.1}%, bot held {:.1}%, skipped {err}",
            100.0 * agree as f64 / n.max(1) as f64,
            100.0 * held as f64 / n.max(1) as f64
        );
        if by_card {
            let mut v: Vec<_> = cards.into_iter().filter(|x| x.1 .2 >= 30).collect();
            v.sort_by(|a, b| {
                let da = (a.1 .1 as f64 - a.1 .0 as f64) / a.1 .2 as f64;
                let db = (b.1 .1 as f64 - b.1 .0 as f64) / b.1 .2 as f64;
                db.partial_cmp(&da).unwrap()
            });
            println!("  card (options): human ink% / bot ink% -- most over-inked by the bot first");
            for (id, (h, b, o)) in v.iter().take(25) {
                let c = names.cards.iter().find(|c| c.id == id.as_str());
                let nm = c.map(|c| format!("{} - {}", c.name, c.version)).unwrap_or_default();
                println!("  {:>5.1} / {:>5.1}  ({o:>4}) {id} {nm}", 100.0 * *h as f64 / *o as f64, 100.0 * *b as f64 / *o as f64);
            }
        }
    }
}

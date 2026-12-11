//! How close a bot's mulligan is to the human one, on opening hands rebuilt from replays (tools/hand_ink_data.py).
//!
//!   mull_agree mull.jsonl BOT [BOT ...] [--holdout 5] [--limit N]
//!
//! Each hand becomes a position (the dealt 7 in hand, the rest of the human's decklist as the deck) and the bot's
//! mulligan picks the cards to send back. Prints, per bot: the share of the 7 keep/send choices that match the
//! human's, the share of hands where all 7 match, and the mean number of cards sent back (bot and human).
//! --holdout 5 keeps only the games tools/fit_hand_mull.py held out (crc32(game id) % 5 == 0).

use std::io::BufRead;

use lorcana::bot::greedy::quick;
use lorcana::bot::human::HumanPolicy;
use lorcana::bot::roster;
use lorcana::policy::Policy;
use lorcana::replay::advisor::build_game;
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
    let (mut holdout, mut limit) = (0u32, usize::MAX);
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
            a if path.is_none() => path = Some(a.to_string()),
            a => bots.push(a.to_string()),
        }
        i += 1;
    }
    let f = std::io::BufReader::new(std::fs::File::open(path.expect("mull.jsonl")).unwrap());
    let rows: Vec<Value> = f
        .lines()
        .map(|l| serde_json::from_str::<Value>(&l.unwrap()).unwrap())
        .filter(|d| d["deck"].as_array().is_some_and(|a| a.len() == 60))
        .filter(|d| holdout == 0 || crc32(d["g"].as_str().unwrap()) % holdout == 0)
        .take(limit)
        .collect();
    for bot in &bots {
        let spec = roster::resolve(bot).unwrap();
        let (mut n, mut cards_ok, mut hands_ok, mut back_bot, mut back_human, mut modelled) = (0u32, 0u32, 0u32, 0u32, 0u32, 0u32);
        for (k, d) in rows.iter().enumerate() {
            let play = d["play"].as_bool().unwrap();
            let hand: Vec<Value> = d["hand"].as_array().unwrap().iter().map(|c| json!({ "id": c })).collect();
            let st = json!({
                "me": 0, "active": 0, "first": if play { 0 } else { 1 }, "turn": 1, "phase": "main", "my_deck": d["deck"],
                "players": [
                    {"lore": 0, "hand": hand, "inkwell_count": 0, "deck_count": 53, "play": [], "discard": []},
                    {"lore": 0, "hand_count": 7, "deck_count": 53, "inkwell_count": 0, "play": [], "discard": []}
                ]
            });
            let Ok(built) = build_game(&st, [quick(), quick()], k as u64) else { continue };
            let g = built.game;
            let hand_u = g.pl(0).hand.clone();
            if hand_u.len() != 7 {
                continue;
            }
            if lorcana::bot::mullmodel::known_deck(&g, 0, &hand_u) {
                modelled += 1;
            }
            let mut bp = HumanPolicy::new(spec.cfg.clone(), k as u64);
            let back = bp.mulligan(&g, 0, &hand_u);
            // the human's sent-back cards, matched off by id
            let mut hb: Vec<&str> = d["back"].as_array().unwrap().iter().map(|c| c.as_str().unwrap()).collect();
            let mut bb: Vec<&str> = back.iter().map(|&u| g.c(u).d.id).collect();
            back_bot += bb.len() as u32;
            back_human += hb.len() as u32;
            // matching choices = 7 - |symmetric difference of the two multisets|
            let mut diff = 0;
            for id in hb.drain(..) {
                let id = lorcana::cards::by_id(id).map(|c| c.id).unwrap_or(id);
                match bb.iter().position(|x| *x == id) {
                    Some(j) => {
                        bb.swap_remove(j);
                    }
                    None => diff += 1,
                }
            }
            diff += bb.len();
            n += 1;
            cards_ok += 7 - diff.min(7) as u32;
            if diff == 0 {
                hands_ok += 1;
            }
        }
        let nf = n.max(1) as f64;
        println!(
            "{bot}: {n} hands ({modelled} on a deck the win model knows), card choices matching {:.1}%, whole hand matching {:.1}%, sent back {:.2} (human {:.2})",
            100.0 * cards_ok as f64 / (7.0 * nf),
            100.0 * hands_ok as f64 / nf,
            back_bot as f64 / nf,
            back_human as f64 / nf
        );
    }
}

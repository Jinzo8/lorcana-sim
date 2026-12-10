//! Emerald/Ruby combo audit: is The Leviathan missing because the pieces don't come, or because the bot doesn't use
//! them? One JSON line per game.
//!
//! Usage: er_audit --hero mooo+search [--opp mooo] [--deck emerald-ruby-portugal] [--vs a,b,..|proven]
//!                 [--games 8] [--seed 7000] [--threads 4] [--out file.jsonl [--resume]]
//! `--games` is per opposing deck; games come in pairs on one deal (hero seat 0 then 1, first player alternates by
//! pair). The combo: Olaf - Snowman of Action (9, 1 less per action in our discard), then Retro Evolution Device
//! (exert, 1 ink, banish Olaf) plays The Leviathan for free, which banishes up to 10 strength of opposing characters
//! when 2+ cards went to our discard this turn.
//!
//! Per game, counted at the start of each of the hero's turns (turn = the hero's own turn number):
//!   held      first turn with Leviathan in hand, Olaf in hand or play and a Device in hand or play
//!   castable  first turn that is `held` and the ink (inkwell + this turn's drop) pays Olaf, the Device if it is
//!             still in hand, and the Device's 1 ink
//!   hard      first turn with Leviathan in hand and 10 ink (inkwell + this turn's drop)
//!   lev       the turn The Leviathan first is in our play (-1 never), with `lev_kills` opposing characters gone
//!             during that turn
//!   castable_turns / the pieces' zones at the end / lore both ways at `castable` and at `lev`
use std::collections::HashSet;
use std::io::Write;
use std::sync::{Arc, Mutex};

use lorcana::bot::leviathan::{LEVIATHAN, OLAF, RETRO};
use lorcana::bot::roster;
use lorcana::cards::{deck, deck_pool, CardType};
use lorcana::state::Zone;
use lorcana::{Action, Game};
use serde_json::{json, Value};

fn count(g: &Game, p: u8, id: &str, zone: Zone) -> usize {
    let pl = g.pl(p);
    let v = match zone {
        Zone::Hand => &pl.hand,
        Zone::Play => &pl.play,
        Zone::Inkwell => &pl.inkwell,
        Zone::Discard => &pl.discard,
        _ => &pl.deck,
    };
    v.iter().filter(|&&u| g.c(u).d.id == id).count()
}

fn play_one(hero: &str, opp: &str, hd: &[u16], od: &[u16], seed: u64, h: u8, first: u8) -> Result<Value, String> {
    let (a, b) = (roster::build(hero, seed * 1000 + 1)?, roster::build(opp, seed * 1000 + 2)?);
    let (pols, decks) = if h == 0 { ([a, b], [hd, od]) } else { ([b, a], [od, hd]) };
    let mut g = Game::new(decks, pols, seed, Some(first));
    let o = 1 - h;
    let (mut held, mut castable, mut hard, mut lev, mut lev_kills) = (-1i32, -1i32, -1i32, -1i32, 0usize);
    let (mut castable_turns, mut seen_lev, mut seen_olaf, mut seen_dev) = (0, -1i32, -1i32, -1i32);
    let (mut at_castable, mut at_lev) = (Value::Null, Value::Null);
    let mut olaf_cost_at_castable = -1i32;
    let mut inked: Vec<String> = vec![];
    // per hero turn, at its start: [inkwell, actions in discard, discard size, Device in play, Device in hand, Olaf in
    // hand, Leviathan in hand, hand size, our characters, their characters, their lore]
    let mut per_turn: Vec<Value> = vec![];
    let mut opening: Vec<&'static str> = vec![];
    // own turns on which Olaf came into play / a Device ability was used
    let (mut olaf_turns, mut device_used): (Vec<i32>, Vec<i32>) = (vec![], vec![]);
    let _ = (|| -> lorcana::Res {
        g.setup()?;
        while !g.ended {
            g.begin_turn()?;
            let p = g.active;
            let turn = g.pl(h).turns_taken + if p == h { 0 } else { 1 };
            let opp_chars: usize = g.chars(o).len();
            if p == h {
                let n = |id: &str, z: Zone| count(&g, h, id, z);
                let actions = g.pl(h).discard.iter().filter(|&&u| g.c(u).d.ctype == CardType::Action).count() as i32;
                let olaf_cost = (9 - actions).max(0);
                let ink = g.pl(h).inkwell.len() as i32 + 1;
                let lev_h = n(LEVIATHAN, Zone::Hand) > 0;
                if turn == 1 {
                    opening = g.pl(h).hand.iter().map(|&u| g.c(u).d.id).collect();
                }
                per_turn.push(json!([ink - 1, actions, g.pl(h).discard.len(), n(RETRO, Zone::Play), n(RETRO, Zone::Hand),
                    n(OLAF, Zone::Hand), n(LEVIATHAN, Zone::Hand), g.pl(h).hand.len(), g.chars(h).len(), g.chars(o).len(), g.pl(o).lore]));
                if lev_h && seen_lev < 0 {
                    seen_lev = turn;
                }
                if n(OLAF, Zone::Hand) + n(OLAF, Zone::Play) > 0 && seen_olaf < 0 {
                    seen_olaf = turn;
                }
                if n(RETRO, Zone::Hand) + n(RETRO, Zone::Play) > 0 && seen_dev < 0 {
                    seen_dev = turn;
                }
                let has = lev_h && n(OLAF, Zone::Hand) + n(OLAF, Zone::Play) > 0 && n(RETRO, Zone::Hand) + n(RETRO, Zone::Play) > 0;
                let need = if n(OLAF, Zone::Play) > 0 { 0 } else { olaf_cost } + if n(RETRO, Zone::Play) > 0 { 0 } else { 3 } + 1;
                if has && held < 0 {
                    held = turn;
                }
                if has && ink >= need && lev < 0 {
                    castable_turns += 1;
                    if castable < 0 {
                        castable = turn;
                        olaf_cost_at_castable = olaf_cost;
                        at_castable = json!([g.pl(h).lore, g.pl(o).lore]);
                    }
                }
                if lev_h && ink >= 10 && hard < 0 {
                    hard = turn;
                }
            }
            loop {
                let actions = g.legal_actions();
                let mut pol = g.policies[p as usize].take().unwrap();
                let i = pol.choose_action(&g, p, &actions);
                g.policies[p as usize] = Some(pol);
                let a = actions[i].clone();
                if a == Action::End {
                    break;
                }
                if p == h {
                    if let Action::Ink(u) = &a {
                        let id = g.c(*u).d.id;
                        if id == OLAF || id == RETRO {
                            inked.push(format!("{}@{turn}", g.c(*u).d.name));
                        }
                    }
                }
                let olaf_before = if p == h { count(&g, h, OLAF, Zone::Play) } else { 0 };
                if p == h {
                    if let Action::GenAbility(u, _) = &a {
                        if g.c(*u).d.id == RETRO {
                            device_used.push(turn);
                        }
                    }
                }
                g.do_action(&a)?;
                if p == h && count(&g, h, OLAF, Zone::Play) > olaf_before {
                    olaf_turns.push(turn);
                }
                if p == h && lev < 0 && count(&g, h, LEVIATHAN, Zone::Play) > 0 {
                    lev = turn;
                    lev_kills = opp_chars.saturating_sub(g.chars(o).len());
                    at_lev = json!([g.pl(h).lore, g.pl(o).lore]);
                }
            }
            g.end_turn()?;
        }
        Ok(())
    })();
    let z = |id: &str| json!({"hand": count(&g, h, id, Zone::Hand), "ink": count(&g, h, id, Zone::Inkwell),
                             "discard": count(&g, h, id, Zone::Discard), "deck": count(&g, h, id, Zone::Deck)});
    Ok(json!({
        "seed": seed, "seat": h, "first": first, "win": match g.winner { Some(w) if w == h => 1.0, None => 0.5, _ => 0.0 },
        "turns": g.pl(h).turns_taken, "lore": [g.pl(h).lore, g.pl(o).lore],
        "seen": {"lev": seen_lev, "olaf": seen_olaf, "device": seen_dev},
        "held": held, "castable": castable, "hard": hard, "lev": lev, "lev_kills": lev_kills,
        "castable_turns": castable_turns, "olaf_cost_at_castable": olaf_cost_at_castable,
        "lore_at_castable": at_castable, "lore_at_lev": at_lev, "inked": inked, "t": per_turn, "opening": opening, "olaf_turns": olaf_turns, "device_used": device_used, "mull": g.pl(h).mulligan_n,
        "end": {"lev": z(LEVIATHAN), "olaf": z(OLAF), "device": z(RETRO)},
    }))
}

fn main() {
    let args: Vec<String> = std::env::args().collect();
    let arg = |k: &str, d: &str| args.iter().position(|a| a == k).and_then(|i| args.get(i + 1)).cloned().unwrap_or(d.to_string());
    let (hero, opp, hero_deck) = (arg("--hero", "mooo+search"), arg("--opp", "mooo"), arg("--deck", "emerald-ruby-portugal"));
    let vs = deck_pool(&arg("--vs", "proven"));
    let games: u64 = arg("--games", "8").parse().unwrap();
    let seed0: u64 = arg("--seed", "7000").parse().unwrap();
    let threads: usize = arg("--threads", "4").parse().unwrap();
    let out_path = arg("--out", "");
    let resume = args.iter().any(|a| a == "--resume");
    let mut done: HashSet<(String, u64)> = HashSet::new();
    if resume && !out_path.is_empty() {
        for l in std::fs::read_to_string(&out_path).unwrap_or_default().lines() {
            if let Ok(v) = serde_json::from_str::<Value>(l) {
                done.insert((v["vs"].as_str().unwrap_or("").to_string(), v["game"].as_u64().unwrap_or(u64::MAX)));
            }
        }
    }
    let out: Arc<Mutex<Box<dyn Write + Send>>> = Arc::new(Mutex::new(if out_path.is_empty() {
        Box::new(std::io::stdout())
    } else {
        Box::new(std::fs::OpenOptions::new().create(true).write(true).append(resume).truncate(!resume).open(&out_path).expect("--out"))
    }));
    let hd = deck(&hero_deck).expect("unknown deck");
    let mut jobs: Vec<(String, u64)> = vec![];
    for k in 0..games {
        for v in &vs {
            if !done.contains(&(v.clone(), k)) {
                jobs.push((v.clone(), k));
            }
        }
    }
    let jobs = Arc::new(jobs);
    let next = Arc::new(Mutex::new(0usize));
    let hs: Vec<_> = (0..threads)
        .map(|_| {
            let (jobs, next, out, hero, opp, hd, hero_deck, vs) = (jobs.clone(), next.clone(), out.clone(), hero.clone(), opp.clone(), hd.clone(), hero_deck.clone(), vs.clone());
            std::thread::spawn(move || loop {
                let i = {
                    let mut n = next.lock().unwrap();
                    *n += 1;
                    *n - 1
                };
                let Some((v, k)) = jobs.get(i) else { break };
                let od = deck(v).expect("unknown deck");
                // a different deal per opposing deck
                let vi = vs.iter().position(|x| x == v).unwrap() as u64;
                let (seed, seat, first) = (seed0 + 1000 * vi + k / 2, (k % 2) as u8, ((k / 2) % 2) as u8);
                let mut r = play_one(&hero, &opp, &hd, &od, seed, seat, first).unwrap_or_else(|e| panic!("{e}"));
                r["vs"] = json!(v);
                r["game"] = json!(k);
                r["hero"] = json!(hero);
                r["deck"] = json!(hero_deck);
                let mut o = out.lock().unwrap();
                writeln!(o, "{r}").unwrap();
                o.flush().unwrap();
            })
        })
        .collect();
    for h in hs {
        h.join().unwrap();
    }
}

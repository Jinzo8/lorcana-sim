//! Deck-piloting audit (built for the control decks, works for any): how a bot pilots a deck, counted over many games (what it does with each card, what its
//! removal hits, the ink it leaves, the free kills it passes up, how fast the opponent's lore runs).
//!
//! Usage: control_audit --hero mooo+search --opp mooo+search --deck circle-of-life-worlds
//!                      [--vs amber-steel-worlds,princess-aggro-worlds] [--games 40] [--seed 7000] [--threads 4]
//! Writes one JSON object (totals and per-card rows) to stdout. Games come in pairs on one deal: the hero is
//! seat 0 then seat 1, and the starting player alternates by pair.
use std::collections::BTreeMap;
use std::sync::{Arc, Mutex};

use lorcana::bot::control;
use lorcana::bot::roster;
use lorcana::cards::deck;
use lorcana::state::Zone;
use lorcana::{Action, Game, Uid};
use serde_json::{json, Value};

#[derive(Default, Clone)]
struct CardRow {
    seen: u32,
    inked: u32,
    played: u32,
    discarded: u32,
    stuck: u32,
    /// opposing characters that left play while this card resolved
    removed: u32,
}

#[derive(Default, Clone)]
struct Tot {
    games: u32,
    wins: f64,
    turns: u32,
    hero_turns: u32,
    hero_lore: i64,
    opp_lore: i64,
    /// ink left unspent at the end of the hero's turns
    unspent: i64,
    /// hero turns that ended with a free kill on offer (attacker survives, an exerted opposing character dies)
    free_kill_passed: u32,
    free_kill_turns: u32,
    /// hero turns that ended with the opponent able to quest to 20 next turn from the board as it stands
    left_lethal: u32,
    /// hero turns without an ink
    no_ink: u32,
    /// opponent lore at the end of the hero's own turns 3, 5, 7
    opp_lore_at: [i64; 3],
    at_n: [u32; 3],
    cards: BTreeMap<String, CardRow>,
}

fn name(g: &Game, u: Uid) -> String {
    g.c(u).d.full_name()
}

fn free_kill(g: &Game, p: u8) -> bool {
    g.legal_actions().iter().any(|a| match a {
        Action::Challenge(att, t) => {
            g.c(*t).d.is_char() && control::kills(g, *att, *t) && !control::kills_back(g, *att, *t)
        }
        _ => false,
    }) && g.active == p
}

fn play_one(hero: &str, opp: &str, hd: &[u16], od: &[u16], seed: u64, hero_seat: u8, first: u8, t: &mut Tot) -> Result<(), String> {
    let (a, b) = (roster::build(hero, seed * 1000 + 1)?, roster::build(opp, seed * 1000 + 2)?);
    let (pols, decks) = if hero_seat == 0 { ([a, b], [hd, od]) } else { ([b, a], [od, hd]) };
    let mut g = Game::new(decks, pols, seed, Some(first));
    let h = hero_seat;
    let o = 1 - h;
    let mut seen: Vec<bool> = vec![false; g.cards.len()];
    let _ = (|| -> lorcana::Res {
        g.setup()?;
        while !g.ended {
            g.begin_turn()?;
            let p = g.active;
            let mut had_free_kill = false;
            loop {
                if p == h {
                    for &u in g.pl(h).hand.iter() {
                        if !seen[u as usize] {
                            seen[u as usize] = true;
                            t.cards.entry(name(&g, u)).or_default().seen += 1;
                        }
                    }
                    had_free_kill |= free_kill(&g, h);
                }
                let actions = g.legal_actions();
                let mut pol = g.policies[p as usize].take().unwrap();
                let i = pol.choose_action(&g, p, &actions);
                g.policies[p as usize] = Some(pol);
                let a = actions[i].clone();
                if a == Action::End {
                    break;
                }
                if p != h {
                    g.do_action(&a)?;
                    continue;
                }
                let before: Vec<Uid> = g.chars(o).into_vec();
                let hand_before: Vec<Uid> = g.pl(h).hand.clone();
                let card = match &a {
                    Action::Play(u) | Action::Shift(u, ..) | Action::Sing(u, _) => Some((*u, name(&g, *u))),
                    Action::Ink(u) => {
                        t.cards.entry(name(&g, *u)).or_default().inked += 1;
                        None
                    }
                    _ => None,
                };
                let r = g.do_action(&a);
                // hand cards that went to the discard without being the card played
                for &u in hand_before.iter() {
                    if g.c(u).zone == Zone::Discard && card.as_ref().map(|c| c.0) != Some(u) {
                        t.cards.entry(name(&g, u)).or_default().discarded += 1;
                    }
                }
                if let Some((_, n)) = card {
                    let gone = before.iter().filter(|&&u| g.c(u).zone != Zone::Play).count() as u32;
                    let row = t.cards.entry(n).or_default();
                    row.played += 1;
                    row.removed += gone;
                }
                r?;
            }
            if p == h {
                t.hero_turns += 1;
                t.unspent += g.ink_available(h) as i64;
                if !g.pl(h).inked {
                    t.no_ink += 1;
                }
                if had_free_kill {
                    t.free_kill_turns += 1;
                    if free_kill(&g, h) {
                        t.free_kill_passed += 1;
                    }
                }
                if control::threat_lore(&g, o) + g.pl(o).lore >= 20 {
                    t.left_lethal += 1;
                }
                let n = g.pl(h).turns_taken;
                for (k, at) in [3, 5, 7].into_iter().enumerate() {
                    if n == at {
                        t.opp_lore_at[k] += g.pl(o).lore as i64;
                        t.at_n[k] += 1;
                    }
                }
            }
            g.end_turn()?;
        }
        Ok(())
    })();
    for &u in g.pl(h).hand.iter() {
        t.cards.entry(name(&g, u)).or_default().stuck += 1;
    }
    t.games += 1;
    t.wins += match g.winner {
        Some(w) if w == h => 1.0,
        None => 0.5,
        _ => 0.0,
    };
    t.turns += g.turn as u32;
    t.hero_lore += g.pl(h).lore as i64;
    t.opp_lore += g.pl(o).lore as i64;
    Ok(())
}

fn merge(a: &mut Tot, b: Tot) {
    a.games += b.games;
    a.wins += b.wins;
    a.turns += b.turns;
    a.hero_turns += b.hero_turns;
    a.hero_lore += b.hero_lore;
    a.opp_lore += b.opp_lore;
    a.unspent += b.unspent;
    a.free_kill_passed += b.free_kill_passed;
    a.free_kill_turns += b.free_kill_turns;
    a.left_lethal += b.left_lethal;
    a.no_ink += b.no_ink;
    for k in 0..3 {
        a.opp_lore_at[k] += b.opp_lore_at[k];
        a.at_n[k] += b.at_n[k];
    }
    for (n, r) in b.cards {
        let x = a.cards.entry(n).or_default();
        x.seen += r.seen;
        x.inked += r.inked;
        x.played += r.played;
        x.discarded += r.discarded;
        x.stuck += r.stuck;
        x.removed += r.removed;
    }
}

fn main() {
    let args: Vec<String> = std::env::args().collect();
    let arg = |k: &str, d: &str| args.iter().position(|a| a == k).and_then(|i| args.get(i + 1)).cloned().unwrap_or(d.to_string());
    let hero = arg("--hero", "mooo+search");
    let opp = arg("--opp", "mooo+search");
    let hero_deck = arg("--deck", "circle-of-life-worlds");
    let vs: Vec<String> = arg("--vs", "amber-steel-worlds,princess-aggro-worlds,detectives-worlds,porfiry").split(',').map(|s| s.to_string()).collect();
    let games: u64 = arg("--games", "40").parse().unwrap();
    let seed0: u64 = arg("--seed", "7000").parse().unwrap();
    let threads: usize = arg("--threads", "4").parse().unwrap();
    let hd = deck(&hero_deck).expect("unknown deck");
    let mut jobs: Vec<(String, u64, u8, u8)> = vec![];
    for v in &vs {
        for k in 0..games {
            jobs.push((v.clone(), seed0 + k / 2, (k % 2) as u8, ((k / 2) % 2) as u8));
        }
    }
    let jobs = Arc::new(jobs);
    let next = Arc::new(Mutex::new(0usize));
    let out: Arc<Mutex<BTreeMap<String, Tot>>> = Arc::new(Mutex::new(BTreeMap::new()));
    let hs: Vec<_> = (0..threads)
        .map(|_| {
            let (jobs, next, out, hero, opp, hd) = (jobs.clone(), next.clone(), out.clone(), hero.clone(), opp.clone(), hd.clone());
            std::thread::spawn(move || loop {
                let i = {
                    let mut n = next.lock().unwrap();
                    *n += 1;
                    *n - 1
                };
                let Some((v, seed, seat, first)) = jobs.get(i) else { break };
                let od = deck(v).expect("unknown deck");
                let mut t = Tot::default();
                if let Err(e) = play_one(&hero, &opp, &hd, &od, *seed, *seat, *first, &mut t) {
                    eprintln!("{e}");
                    std::process::exit(2);
                }
                let mut o = out.lock().unwrap();
                merge(o.entry(v.clone()).or_default(), t.clone());
                merge(o.entry("ALL".into()).or_default(), t);
            })
        })
        .collect();
    for h in hs {
        h.join().unwrap();
    }
    let o = out.lock().unwrap();
    let mut res = serde_json::Map::new();
    for (v, t) in o.iter() {
        let g = t.games.max(1) as f64;
        let ht = t.hero_turns.max(1) as f64;
        let cards: Vec<Value> = t
            .cards
            .iter()
            .map(|(n, r)| json!({"card": n, "seen": r.seen, "inked": r.inked, "played": r.played, "discarded": r.discarded, "stuck": r.stuck, "removed": r.removed}))
            .collect();
        res.insert(
            v.clone(),
            json!({
                "games": t.games, "win": t.wins / g, "turns": t.turns as f64 / g,
                "hero_lore": t.hero_lore as f64 / g, "opp_lore": t.opp_lore as f64 / g,
                "unspent_ink_per_turn": t.unspent as f64 / ht,
                "turns_without_ink": t.no_ink as f64 / ht,
                "free_kill_turns": t.free_kill_turns, "free_kill_passed": t.free_kill_passed,
                "turns_left_on_lethal": t.left_lethal as f64 / g,
                "opp_lore_after_own_turn_3_5_7": (0..3).map(|k| t.opp_lore_at[k] as f64 / t.at_n[k].max(1) as f64).collect::<Vec<_>>(),
                "cards": if v == "ALL" { Value::from(cards) } else { Value::Null },
            }),
        );
    }
    println!("{}", json!({"hero": hero, "opp": opp, "deck": hero_deck, "vs": res}));
}

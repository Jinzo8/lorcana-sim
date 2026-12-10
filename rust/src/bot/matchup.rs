//! lorcana/matchup.py: the opponent's ink colours shown before the mulligan (Game.reveal_colors), the deck guess a
//! player makes from them, and how the checklist bots (CODY casual, MOOO steady, MATT racer) change their mulligan.

use std::sync::OnceLock;

use crate::cards::{deck, CardType};
use crate::game::Game;
use crate::rng::PyRandom;
use crate::state::Uid;

pub const FAST: f64 = 2.8;
pub const SLOW: f64 = 3.6;

/// decks.DECKS then decks.EXTRA_DECKS, in Python dict order
pub const META_DECKS: [&str; 14] = [
    "porfiry", "porfiry-v1", "amber-steel-worlds", "circle-of-life-worlds", "detectives-worlds",
    "princess-aggro-worlds", "emerald-ruby-worlds", "emerald-amethyst-red",
    "emerald-ruby-portugal", "emerald-ruby-sky", "amethyst-steel-ccq", "amethyst-ruby-glasgow",
    "emerald-steel-mexico", "amber-amethyst-glasgow",
];

/// Colours of a deck (bitmask, cards::CardDef.colors).
pub fn deck_colors(ids: &[u16]) -> u8 {
    ids.iter().fold(0u8, |a, &i| a | crate::cards::card(i).colors)
}

/// (colours, avg cost, character share) of each known list
fn meta() -> &'static Vec<(u8, f64, f64)> {
    static M: OnceLock<Vec<(u8, f64, f64)>> = OnceLock::new();
    M.get_or_init(|| {
        META_DECKS
            .iter()
            .map(|n| {
                let ids = deck(n).expect("meta deck");
                let n = ids.len() as f64;
                let cost: i32 = ids.iter().map(|&i| crate::cards::card(i).cost).sum();
                let ch = ids.iter().filter(|&&i| crate::cards::card(i).is(CardType::Character)).count();
                (deck_colors(&ids), cost as f64 / n, ch as f64 / n)
            })
            .collect()
    })
}

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Speed {
    Fast,
    Normal,
    Slow,
}

impl Speed {
    pub fn py(&self) -> &'static str {
        match self {
            Speed::Fast => "fast",
            Speed::Normal => "normal",
            Speed::Slow => "slow",
        }
    }
}

#[derive(Clone, Debug)]
pub struct Profile {
    pub speed: Speed,
    pub fast: f64,
    pub slow: f64,
    pub control: f64,
    pub avg_cost: f64,
}

/// matchup.profile(colors): None when no known list has exactly these colours
pub fn profile(colors: u8) -> Option<Profile> {
    if colors == 0 {
        return None;
    }
    let m = meta();
    let idx: Vec<usize> = (0..m.len()).filter(|&i| m[i].0 == colors).collect();
    if idx.is_empty() {
        return None;
    }
    let w = 1.0 / idx.len() as f64;
    let (mut avg, mut pf, mut ps, mut pc) = (0.0, 0.0, 0.0, 0.0);
    for &i in &idx {
        avg += w * m[i].1;
    }
    for &i in &idx {
        if m[i].1 < FAST {
            pf += w;
        }
    }
    for &i in &idx {
        if m[i].1 >= SLOW {
            ps += w;
        }
    }
    for &i in &idx {
        if m[i].2 < 0.6 {
            pc += w;
        }
    }
    let speed = if avg < FAST { Speed::Fast } else if avg >= SLOW { Speed::Slow } else { Speed::Normal };
    Some(Profile { speed, fast: pf, slow: ps, control: pc, avg_cost: avg })
}

/// matchup.reveal: both players' colours (all their cards) become public
pub fn reveal(g: &Game) -> [u8; 2] {
    let mut out = [0u8; 2];
    for p in 0..2u8 {
        let pl = g.pl(p);
        out[p as usize] = pl.deck.iter().chain(pl.hand.iter()).fold(0u8, |a, &u| a | g.c(u).d.colors);
    }
    out
}

pub fn opp_colors(g: &Game, p: u8) -> Option<u8> {
    g.public_colors.map(|c| c[Game::opp(p) as usize])
}

fn sturdy_early(d: &crate::cards::CardDef) -> bool {
    d.is(CardType::Character) && d.cost <= 3 && d.willpower >= 3
}

/// Python repr of a sorted list of str: "['1-2', '3-4']"
fn py_list(ids: &[&str]) -> String {
    let parts: Vec<String> = ids.iter().map(|s| format!("'{s}'")).collect();
    format!("[{}]", parts.join(", "))
}

/// Iteration order of CPython's set(items) for small non-negative ints (hash = value): a sorted() over a set breaks
/// cost ties in this order. Emulates setobject.c (8-slot table, resize x4 used at 3/5 fill, 9 linear probes, then
/// perturbation).
pub fn py_set_order(items: &[Uid]) -> Vec<Uid> {
    fn insert(table: &mut Vec<Option<usize>>, h: usize) -> bool {
        let mask = table.len() - 1;
        let (mut i, mut perturb) = (h & mask, h);
        loop {
            let probes = if i + 9 <= mask { 9 } else { 0 };
            for j in 0..=probes {
                match table[i + j] {
                    None => {
                        table[i + j] = Some(h);
                        return true;
                    }
                    Some(x) if x == h => return false,
                    _ => {}
                }
            }
            perturb >>= 5;
            i = (i * 5 + 1 + perturb) & mask;
        }
    }
    let mut table: Vec<Option<usize>> = vec![None; 8];
    let mut used = 0usize;
    for &u in items {
        if insert(&mut table, u as usize) {
            used += 1;
            if used * 5 >= (table.len() - 1) * 3 {
                let mut size = 8;
                while size <= used * 4 {
                    size <<= 1;
                }
                let old: Vec<usize> = table.iter().flatten().copied().collect();
                table = vec![None; size];
                for h in old {
                    insert(&mut table, h);
                }
            }
        }
    }
    table.into_iter().flatten().map(|h| h as Uid).collect()
}

/// matchup.adjust(policy, g, p, hand, back, style): the new list to bottom, in hand order
pub fn adjust(g: &Game, p: u8, hand: &[Uid], back: Vec<Uid>, style: &str) -> Vec<Uid> {
    let Some(prof) = opp_colors(g, p).and_then(profile) else { return back };
    let d = |u: Uid| g.c(u).d;
    let mut bk: Vec<Uid> = back;
    let add = |bk: &mut Vec<Uid>, u: Uid| {
        if !bk.contains(&u) {
            bk.push(u);
        }
    };
    let speed = prof.speed;
    match style {
        "casual" => {
            let mut ids: Vec<&str> = hand.iter().map(|&u| d(u).id).collect();
            ids.sort();
            let seed = format!("{p}:{}", py_list(&ids));
            if PyRandom::from_str(&seed).random() < 0.5 {
                return hand.iter().copied().filter(|u| bk.contains(u)).collect();
            }
            if speed == Speed::Fast {
                for &u in hand {
                    if d(u).cost >= 6 {
                        add(&mut bk, u);
                    }
                }
            } else if speed == Speed::Slow {
                let mut big: Vec<Uid> = py_set_order(&bk).into_iter().filter(|&u| d(u).cost >= 5 && d(u).inkable).collect();
                big.sort_by_key(|&u| d(u).cost);
                for u in big.into_iter().take(1) {
                    bk.retain(|&x| x != u);
                }
            }
        }
        "steady" => {
            if speed == Speed::Fast {
                for &u in hand {
                    if d(u).cost >= 5 {
                        add(&mut bk, u);
                    }
                }
                if !hand.iter().any(|&u| !bk.contains(&u) && sturdy_early(d(u))) {
                    for &u in hand {
                        if d(u).cost >= 4 {
                            add(&mut bk, u);
                        }
                    }
                }
            } else if speed == Speed::Slow {
                let kept_big = hand.iter().filter(|&&u| !bk.contains(&u) && d(u).cost >= 5).count();
                let mut big: Vec<Uid> = py_set_order(&bk).into_iter().filter(|&u| d(u).cost >= 5 && d(u).inkable).collect();
                big.sort_by_key(|&u| d(u).cost);
                let n = 2usize.saturating_sub(kept_big);
                for u in big.into_iter().take(n) {
                    bk.retain(|&x| x != u);
                }
            }
        }
        "racer" => {
            if speed == Speed::Slow || prof.control >= 0.5 {
                for &u in hand {
                    if d(u).cost >= 5 {
                        add(&mut bk, u);
                    }
                }
                let cheap = hand
                    .iter()
                    .filter(|&&u| !bk.contains(&u) && d(u).is(CardType::Character) && d(u).cost <= 3)
                    .count();
                if cheap < 2 {
                    for &u in hand {
                        if d(u).cost >= 4 {
                            add(&mut bk, u);
                        }
                    }
                }
            } else if speed == Speed::Fast {
                if !hand.iter().any(|&u| !bk.contains(&u) && sturdy_early(d(u))) {
                    for &u in hand {
                        if d(u).cost >= 4 {
                            add(&mut bk, u);
                        }
                    }
                }
            }
        }
        _ => {}
    }
    hand.iter().copied().filter(|u| bk.contains(u)).collect()
}

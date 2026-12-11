//! The learned mulligan: score every way to send cards back by the expected win chance of the hand it leads to.
//!
//! The hand model (rust/data/mull_model.json, fit by tools/fit_mull.py on `mull_data` keep-7 games) gives, per
//! deck, P(win | the 7-card hand, play/draw, the opponent's deck) as a logistic model: generic features (inkable
//! count, 1- to 4-drops, 5+ cost cards, play/draw) and one or two terms per card of the deck, plus a per-opponent
//! intercept and per-opponent card deviations. When the opponent's colours are shown (Game.public_colors) the
//! decision averages over the opponent decks with those colours; otherwise over every opponent in the data.
//!
//! The decision: for each distinct kept multiset (at most 128), draw the replacements from the 53 cards left in the
//! deck (the cards sent back go to the bottom, so they can't come back), averaged over the same `SAMPLES` random
//! orders of the deck for every subset, and keep the subset with the highest average. Only decks the model knows
//! (exactly the same 60 cards) use it; others return None.

use std::sync::OnceLock;

use serde_json::Value;

use crate::cards::by_id;
use crate::game::Game;
use crate::rng::PyRandom;
use crate::state::Uid;

pub const SAMPLES: usize = 160;

struct DeckModel {
    /// sorted canonical ids of the deck's distinct cards
    cards: Vec<&'static str>,
    /// the deck's 60 card ids, sorted (to recognise it)
    list: Vec<&'static str>,
    /// const, generic terms, then 2 per card
    w: Vec<f64>,
    opp: Vec<f64>,
    dev: Vec<Vec<f64>>,
}

struct Model {
    ngen: usize,
    opps: Vec<String>,
    opp_colors: Vec<u8>,
    decks: Vec<(String, DeckModel)>,
}

fn canon(id: &str) -> &'static str {
    by_id(id).map(|d| d.id).unwrap_or("?")
}

fn model() -> &'static Model {
    static M: OnceLock<Model> = OnceLock::new();
    M.get_or_init(|| {
        let v: Value = serde_json::from_str(include_str!("../../data/mull_model.json")).unwrap();
        let fl = |x: &Value| x.as_array().unwrap().iter().map(|t| t.as_f64().unwrap()).collect::<Vec<f64>>();
        let opps: Vec<String> = v["opps"].as_array().unwrap().iter().map(|s| s.as_str().unwrap().to_string()).collect();
        let opp_colors = opps.iter().map(|o| crate::cards::deck(o).map_or(0, |d| super::matchup::deck_colors(&d))).collect();
        let mut decks = vec![];
        for (name, m) in v["decks"].as_object().unwrap() {
            let Some(d) = crate::cards::deck(name) else { continue };
            let mut list: Vec<&'static str> = d.iter().map(|&i| crate::cards::card(i).id).collect();
            list.sort();
            decks.push((
                name.clone(),
                DeckModel {
                    cards: m["cards"].as_array().unwrap().iter().map(|c| canon(c.as_str().unwrap())).collect(),
                    list,
                    w: fl(&m["w"]),
                    opp: fl(&m["opp"]),
                    dev: m["dev"].as_array().unwrap().iter().map(fl).collect(),
                },
            ));
        }
        Model { ngen: v["gen"].as_array().unwrap().len(), opps, opp_colors, decks }
    })
}

/// Generic features, in tools/fit_mull.py GEN order.
fn generic(hand: &[&'static str], play: bool, out: &mut Vec<f64>) {
    let (mut ink, mut c1, mut c2, mut c3, mut c4, mut big) = (0, false, false, false, false, 0);
    for &id in hand {
        let d = by_id(id).unwrap();
        ink += d.inkable as i32;
        match d.cost {
            i32::MIN..=1 => c1 = true,
            2 => c2 = true,
            3 => c3 = true,
            4 => c4 = true,
            _ => big += 1,
        }
    }
    let pl = play as i32 as f64;
    let b = |x: bool| x as i32 as f64;
    out.extend_from_slice(&[pl, b(ink <= 3), b(ink == 4), b(ink == 7), b(c1), b(c2), b(c3), b(c4), big as f64, pl * b(c1), pl * b(c2)]);
}

/// Mean win chance of the hand over the opponent decks `opps` (indexes into Model.opps).
fn win(m: &Model, dm: &DeckModel, hand: &[&'static str], play: bool, opps: &[usize]) -> f64 {
    let mut g = Vec::with_capacity(m.ngen);
    generic(hand, play, &mut g);
    let mut z = dm.w[0];
    for (k, x) in g.iter().enumerate() {
        z += dm.w[1 + k] * x;
    }
    // card terms: (index, has one / has two)
    let mut cnt: Vec<(usize, u8)> = vec![];
    for &id in hand {
        if let Ok(i) = dm.cards.binary_search(&id) {
            match cnt.iter_mut().find(|t| t.0 == i) {
                Some(t) => t.1 += 1,
                None => cnt.push((i, 1)),
            }
        }
    }
    let base = 1 + m.ngen;
    for &(i, n) in &cnt {
        z += dm.w[base + 2 * i];
        if n >= 2 {
            z += dm.w[base + 2 * i + 1];
        }
    }
    let mut s = 0.0;
    for &o in opps {
        let mut zo = z + dm.opp[o];
        let dv = &dm.dev[o];
        for &(i, n) in &cnt {
            zo += dv[2 * i];
            if n >= 2 {
                zo += dv[2 * i + 1];
            }
        }
        s += 1.0 / (1.0 + (-zo).exp());
    }
    s / opps.len() as f64
}

/// The model for player p's deck, if it knows it. With `near` > 0, a deck it doesn't know exactly uses the model of
/// the known list sharing the most cards with it, if that is at least `near` of them (a close variant of a proven
/// list: Hayden 2026-12-11, "it shouldn't matter as much the exact decklist"); cards the model has no term for
/// count through the hand's shape only.
fn deck_model(g: &Game, p: u8, hand: &[Uid], near: usize) -> Option<&'static DeckModel> {
    let pl = g.pl(p);
    let mut list: Vec<&'static str> = pl.deck.iter().chain(hand.iter()).map(|&u| g.c(u).d.id).collect();
    list.sort();
    let decks = &model().decks;
    if let Some((_, d)) = decks.iter().find(|(_, d)| d.list == list) {
        return Some(d);
    }
    if near == 0 {
        return None;
    }
    // both sorted: the size of the multiset intersection
    let shared = |known: &[&'static str]| {
        let (mut i, mut j, mut n) = (0, 0, 0);
        while i < known.len() && j < list.len() {
            match known[i].cmp(list[j]) {
                std::cmp::Ordering::Equal => {
                    n += 1;
                    i += 1;
                    j += 1;
                }
                std::cmp::Ordering::Less => i += 1,
                std::cmp::Ordering::Greater => j += 1,
            }
        }
        n
    };
    decks.iter().map(|(_, d)| (shared(&d.list), d)).filter(|(n, _)| *n >= near).max_by_key(|(n, _)| *n).map(|(_, d)| d)
}

/// Opponent decks consistent with what is shown (their colours), else all.
fn opp_set(g: &Game, p: u8) -> Vec<usize> {
    let m = model();
    let all: Vec<usize> = (0..m.opps.len()).collect();
    match super::matchup::opp_colors(g, p) {
        Some(c) => {
            let hit: Vec<usize> = all.iter().copied().filter(|&o| m.opp_colors[o] == c).collect();
            if hit.is_empty() {
                all
            } else {
                hit
            }
        }
        None => all,
    }
}

// ---------------------------------------------------------------- sweeper keep (opt-in, Rust only)

/// A cheap sweeper: costs 4 or less and its text hits "each opposing" character (Malicious, Mean, and Scary;
/// To Wither a Flower). Read from the text, no card names.
pub(crate) fn cheap_sweeper(id: &str) -> bool {
    crate::cards::by_id(id).is_some_and(|d| d.cost <= 4 && d.text.to_ascii_lowercase().contains("each opposing"))
}

/// A sweeper that only hits damaged characters (To Wither a Flower: "each opposing damaged character").
pub(crate) fn needs_damage(id: &str) -> bool {
    crate::cards::by_id(id).is_some_and(|d| d.text.to_ascii_lowercase().contains("damaged"))
}

/// A card that puts damage on opposing characters by itself (Malicious, Mean, and Scary; Don Karnage - Debonair
/// Pirate; Three Arrows): its text deals damage or puts damage counters, and it is not itself a sweeper that needs
/// damaged targets.
pub(crate) fn deals_damage(id: &str) -> bool {
    crate::cards::by_id(id).is_some_and(|d| {
        let t = d.text.to_ascii_lowercase();
        (t.contains("damage counter") || (t.contains("deal ") && t.contains(" damage")))
            && !(d.cost <= 4 && t.contains("each opposing") && t.contains("damaged"))
    })
}

/// Our deck holds the opening combo: a cheap sweeper that deals damage by itself (Malicious) and a cheap sweeper
/// that hits damaged characters (To Wither a Flower). Read from card text over all of p's cards.
pub fn deck_has_combo(g: &Game, p: u8) -> bool {
    let ids: Vec<&str> = g.cards.iter().filter(|c| c.owner == p).map(|c| c.d.id).collect();
    ids.iter().any(|id| cheap_sweeper(id) && !needs_damage(id) && deals_damage(id))
        && ids.iter().any(|id| cheap_sweeper(id) && needs_damage(id))
}

/// The sweeper keep bonus (BotConfig.mull_sweep) for a candidate keep, in win-chance units: 0.1 x w when it keeps
/// a cheap sweeper that works on its own (Malicious), or one that needs damaged targets (To Wither a Flower) together
/// with a kept card that deals damage; another 0.1 x w for the opening combo, a cheap damage sweeper plus a cheap
/// damaged-only sweeper (Malicious + Wither: 1 damage to everything, then 2 more to every damaged character);
/// nothing when the opponent is shown as a slow deck. Circle of Life vs
/// Amber/Steel and Princess, keep-7 MOOO games: hands holding Malicious won 29% vs 18% without (668 hands), yet the
/// model sent it back ~100% of the time (results/control-human).
pub fn sweep_bonus(g: &Game, p: u8, hand: &[Uid], kept: &[bool], w: f64) -> f64 {
    if w == 0.0 {
        return 0.0;
    }
    let ids: Vec<&str> = hand.iter().zip(kept).filter(|(_, &k)| k).map(|(&u, _)| g.c(u).d.id).collect();
    let works = ids.iter().enumerate().any(|(i, id)| {
        cheap_sweeper(id) && (!needs_damage(id) || ids.iter().enumerate().any(|(j, o)| j != i && deals_damage(o)))
    });
    if !works {
        return 0.0;
    }
    let combo = ids.iter().any(|id| cheap_sweeper(id) && !needs_damage(id) && deals_damage(id))
        && ids.iter().any(|id| cheap_sweeper(id) && needs_damage(id));
    if let Some(c) = super::matchup::opp_colors(g, p) {
        if super::matchup::profile(c).is_some_and(|pr| pr.fast < 0.5) {
            return 0.0;
        }
    }
    0.1 * w * if combo { 2.0 } else { 1.0 }
}

/// For decks the learned model doesn't know (no win-chance scale to add a bonus to, e.g. Emerald/Ruby): take each
/// cheap sweeper the keep-rate mulligan sent back out of `back` when keeping it raises `sweep_bonus`, Malicious
/// first so Wither then sees it as its damage source. Nothing changes vs slow decks or with w = 0.
pub fn sweep_keep(g: &Game, p: u8, hand: &[Uid], back: Vec<Uid>, w: f64) -> Vec<Uid> {
    if w == 0.0 {
        return back;
    }
    let mut kept: Vec<bool> = hand.iter().map(|u| !back.contains(u)).collect();
    let mut order: Vec<usize> = (0..hand.len()).filter(|&i| !kept[i] && cheap_sweeper(g.c(hand[i]).d.id)).collect();
    order.sort_by_key(|&i| needs_damage(g.c(hand[i]).d.id));
    for i in order {
        let before = sweep_bonus(g, p, hand, &kept, w);
        kept[i] = true;
        if sweep_bonus(g, p, hand, &kept, w) <= before {
            kept[i] = false;
        }
    }
    hand.iter().zip(&kept).filter(|(_, &k)| !k).map(|(&u, _)| u).collect()
}

/// The cards to send back, or None when the model doesn't know this deck.
pub fn choose(g: &Game, p: u8, hand: &[Uid], seed: u64, near: usize) -> Option<Vec<Uid>> {
    choose_with(g, p, hand, seed, None, near)
}

/// `choose` with a bonus (in win-chance units) added to each candidate, given which hand positions it keeps
/// (e.g. the hand-aware human keep model, bot/handink.rs).
pub fn choose_with(
    g: &Game,
    p: u8,
    hand: &[Uid],
    seed: u64,
    bonus: Option<&dyn Fn(&[bool]) -> f64>,
    near: usize,
) -> Option<Vec<Uid>> {
    let m = model();
    let dm = deck_model(g, p, hand, near)?;
    let opps = opp_set(g, p);
    let play = g.first == p;
    let ids: Vec<&'static str> = hand.iter().map(|&u| g.c(u).d.id).collect();
    // groups of identical cards: (id, hand positions)
    let mut groups: Vec<(&'static str, Vec<usize>)> = vec![];
    for (i, &id) in ids.iter().enumerate() {
        match groups.iter_mut().find(|t| t.0 == id) {
            Some(t) => t.1.push(i),
            None => groups.push((id, vec![i])),
        }
    }
    let lib: Vec<&'static str> = g.pl(p).deck.iter().map(|&u| g.c(u).d.id).collect();
    let mut rng = PyRandom::new(seed);
    let orders: Vec<Vec<&'static str>> = (0..SAMPLES)
        .map(|_| {
            let mut l = lib.clone();
            // only the first 7 positions are ever drawn: a partial shuffle
            for i in 0..7.min(l.len()) {
                let j = i + rng.randbelow(l.len() - i);
                l.swap(i, j);
            }
            l.truncate(7);
            l
        })
        .collect();
    // every kept count per group
    let mut keep = vec![0usize; groups.len()];
    let mut best: (f64, Vec<usize>) = (f64::NEG_INFINITY, vec![]);
    loop {
        let mut kept: Vec<&'static str> = vec![];
        for (gi, &k) in keep.iter().enumerate() {
            for _ in 0..k {
                kept.push(groups[gi].0);
            }
        }
        let n = 7 - kept.len();
        let v = if n == 0 {
            win(m, dm, &kept, play, &opps)
        } else {
            let mut s = 0.0;
            let mut h = kept.clone();
            for o in &orders {
                h.truncate(kept.len());
                h.extend_from_slice(&o[..n.min(o.len())]);
                s += win(m, dm, &h, play, &opps);
            }
            s / orders.len() as f64
        };
        let v = match bonus {
            Some(f) => {
                let mut mask = vec![false; hand.len()];
                for (gr, &k) in groups.iter().zip(keep.iter()) {
                    for &i in &gr.1[..k] {
                        mask[i] = true;
                    }
                }
                v + f(&mask)
            }
            None => v,
        };
        // ties: keep more cards
        if v > best.0 + 1e-12 || (v > best.0 - 1e-12 && kept.len() > 7 - best.1.len()) {
            let back: Vec<usize> = groups.iter().zip(keep.iter()).flat_map(|(gr, &k)| gr.1[k..].iter().copied()).collect();
            best = (v, back);
        }
        // next combination
        let mut i = 0;
        while i < groups.len() {
            if keep[i] < groups[i].1.len() {
                keep[i] += 1;
                break;
            }
            keep[i] = 0;
            i += 1;
        }
        if i == groups.len() {
            break;
        }
    }
    Some(best.1.into_iter().map(|i| hand[i]).collect())
}

/// The known list whose learned model player p's deck uses (`deck_model` with `near`).
pub fn model_deck(g: &Game, p: u8, hand: &[Uid], near: usize) -> Option<&'static str> {
    let dm = deck_model(g, p, hand, near)?;
    model().decks.iter().find(|(_, d)| std::ptr::eq(d, dm)).map(|(n, _)| n.as_str())
}

/// Does the hand model know player p's deck?
pub fn known_deck(g: &Game, p: u8, hand: &[Uid]) -> bool {
    deck_model(g, p, hand, 0).is_some()
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn model_covers_the_proven_decks() {
        let m = model();
        for d in crate::cards::PROVEN_DECKS {
            assert!(m.decks.iter().any(|(n, _)| n == d), "no mulligan model for {d}");
        }
        for (_, dm) in &m.decks {
            assert_eq!(dm.w.len(), 1 + m.ngen + 2 * dm.cards.len());
            assert_eq!(dm.dev.len(), m.opps.len());
        }
    }
}

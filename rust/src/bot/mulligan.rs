//! The named bots' mulligan: each card kept with the probability duels.ink players keep it
//! (lorcana/duels_mulligan.py human_bottom, via ai.human_mulligan), at the bot's temperature.
//! matchup.adjust (reacting to the opponent's colours) only runs when a runner reveals colours
//! (Game.reveal_colors), which no default runner does; it is not ported yet.

use std::sync::OnceLock;

use serde_json::Value;

use crate::cards::by_id;
use crate::game::Game;
use crate::rng::PyRandom;
use crate::state::Uid;

const MIN_N: f64 = 100.0;

fn openers() -> &'static Value {
    static V: OnceLock<Value> = OnceLock::new();
    V.get_or_init(|| serde_json::from_str::<Value>(include_str!("../../../lorcana/data/duels_openers.json")).unwrap()["decks"].clone())
}

fn panel() -> &'static Value {
    static V: OnceLock<Value> = OnceLock::new();
    V.get_or_init(|| serde_json::from_str::<Value>(include_str!("../../../lorcana/data/duels_panel.json")).unwrap()["archetypes"].clone())
}

fn f(v: &Value) -> f64 {
    v.as_f64().unwrap()
}

fn distinct(ids: &[&'static str]) -> Vec<&'static str> {
    let mut out: Vec<&'static str> = vec![];
    for &i in ids {
        if !out.contains(&i) {
            out.push(i);
        }
    }
    out
}

/// duels_mulligan.deck_key: the deck in the data these cards come from, or None
fn deck_key(def_ids: &[&'static str]) -> Option<&'static str> {
    let ids = distinct(def_ids);
    let mut best: Option<&'static str> = None;
    let mut best_n = 0;
    for (name, cards) in openers().as_object().unwrap() {
        let n = ids.iter().filter(|i| cards.get(**i).is_some()).count();
        if n > best_n {
            best = Some(crate::state::intern(name));
            best_n = n;
        }
    }
    if best_n as f64 >= 8f64.max(0.75 * ids.len() as f64) {
        best
    } else {
        None
    }
}

fn deck_keep_rate(deck: &str) -> f64 {
    let Some(cards) = openers().get(deck).and_then(|v| v.as_object()) else { return 0.55 };
    let (mut n, mut k) = (0.0, 0.0);
    for v in cards.values() {
        n += f(&v[1]) + f(&v[7]);
        k += f(&v[2]) + f(&v[8]);
    }
    if n != 0.0 {
        k / n
    } else {
        0.55
    }
}

fn full(id: &str) -> String {
    by_id(id).map(|d| d.full_name()).unwrap_or_default()
}

/// duels_mulligan.keep_prob
fn keep_prob(deck: Option<&str>, cid: &str, on_play: bool, copy: i32, deck_ids: &[&'static str]) -> Option<f64> {
    if let Some(dk) = deck {
        if let Some(v) = openers().get(dk).and_then(|x| x.get(cid)) {
            let (n, kept) = if on_play { (f(&v[1]), f(&v[2])) } else { (f(&v[7]), f(&v[8])) };
            if n >= MIN_N {
                return Some(kept / n);
            }
        }
    }
    if !deck_ids.is_empty() {
        let names: Vec<String> = distinct(deck_ids).iter().map(|c| full(c)).collect();
        let overlap = |a: &Value| names.iter().filter(|n| a["cards"].get(n.as_str()).is_some()).count();
        let mut arch: Option<&Value> = None;
        let mut best = 0;
        for a in panel().as_object().unwrap().values() {
            let n = overlap(a);
            if arch.is_none() || n > best {
                arch = Some(a);
                best = n;
            }
        }
        let arch = arch?;
        if best >= 5 && by_id(cid).is_some() {
            if let Some(st) = arch["cards"].get(full(cid).as_str()) {
                let p1 = st.get("keep1").or_else(|| st.get("keep")).map(f).unwrap();
                if copy >= 2 {
                    if let Some(k2) = st.get("keep2") {
                        return Some(1.0f64.min(f(k2) / p1.max(0.05)));
                    }
                }
                return Some(p1);
            }
        }
    }
    None
}

/// duels_mulligan.human_bottom: indices of hand cards to bottom
pub fn human_bottom(hand_ids: &[&'static str], deck_ids: &[&'static str], on_play: bool, rng: &mut PyRandom, temp: f64) -> Vec<usize> {
    let deck = deck_key(deck_ids);
    let base = deck.map(deck_keep_rate).unwrap_or(0.55);
    let mut seen: Vec<(&str, i32)> = vec![];
    let mut probs = vec![];
    for &c in hand_ids {
        let n = match seen.iter_mut().find(|x| x.0 == c) {
            Some(x) => {
                x.1 += 1;
                x.1
            }
            None => {
                seen.push((c, 1));
                1
            }
        };
        let pk = keep_prob(deck, c, on_play, n, deck_ids);
        let mut pk = match pk {
            None => base,
            Some(x) => 0.99f64.min(0.01f64.max(x)),
        };
        if temp <= 0.0 {
            pk = if pk >= 0.5 { 1.0 } else { 0.0 };
        } else if temp != 1.0 {
            let z = (pk / (1.0 - pk)).ln() / temp;
            pk = 1.0 / (1.0 + (-z).exp());
        }
        probs.push(pk);
    }
    let mut back: Vec<usize> = (0..probs.len()).filter(|&i| rng.random() >= probs[i]).collect();
    if back.len() == hand_ids.len() {
        let m = crate::custom::kit::max_by(&back, |i| probs[i]).unwrap();
        back.retain(|&i| i != m);
    }
    back
}

/// ai.human_mulligan(policy, g, p, hand, temp)
pub fn human_mulligan(g: &Game, p: u8, hand: &[Uid], rng: &mut PyRandom, temp: f64) -> Vec<Uid> {
    let ids: Vec<&'static str> = hand.iter().map(|&u| g.c(u).d.id).collect();
    let mut deck_ids: Vec<&'static str> = g.pl(p).deck.iter().map(|&u| g.c(u).d.id).collect();
    deck_ids.extend_from_slice(&ids);
    let back = human_bottom(&ids, &deck_ids, g.first == p, rng, temp);
    back.into_iter().map(|i| hand[i]).collect()
}

//! Hand-aware ink choice: how readily human players ink a card given the other cards in their hand.
//!
//! The model (rust/data/hand_ink.json, fit by tools/fit_hand_ink.py on ~39,000 ink decisions rebuilt from duels.ink
//! replays by tools/hand_ink_data.py) is a choice logit over the distinct inkable cards in hand:
//!
//!   score(c | hand) = pref[c] + feat_w . feats(c, hand, ink) + sum over other distinct cards h in hand of pair[c, h]
//!
//! Higher = inked more readily. `pair[c, h]` is what makes it hand-aware: e.g. Touch the Sky is kept (-1.1) while
//! Paradise Falls is in hand, Max Goof - Chart Topper is kept (-0.7) with Max Goof - Karaoke Star (its shift base).
//! The old model (nets::ink_score, lorcana/data/human_ink.json) has pref and the first six features only.
//! Held-out agreement with the human's pick: 46.5% old model, 50.1% refit without pairs, 52.2% with pairs.
//!
//! The mulligan half (rust/data/hand_mull.json, tools/fit_hand_mull.py, ~8,100 human opening hands) is the same
//! idea per dealt card: logit P(keep c | the 7 dealt, play/draw) = bias + pref[c] + feat_w . mull_feats + sum of
//! pair[c, h]. Held-out log loss 0.486 card-only, 0.462 with the hand's shape, 0.430 with pairs. BotConfig.hand_mull
//! (opt-in) uses it: added to the learned win model's score of every keep (mullmodel::choose_with) as
//! hand_mull * mean log P(the human makes those 7 keep/send choices); for a deck the win model doesn't know, the bot
//! keeps exactly the cards with P(keep) > 1/2.
//!
//! Used by greedy::KeepValues::get when BotConfig.hand_ink is set (opt-in, "+cfg:hand_ink=8"): the keep value then
//! subtracts hand_ink * score in place of eval::HUMAN_INK * nets::ink_score.

use std::cell::Cell;
use std::collections::HashMap;
use std::sync::OnceLock;

use serde_json::Value;

use crate::game::Game;
use crate::state::Uid;

struct Model {
    pref: HashMap<&'static str, f64>,
    pair: HashMap<(&'static str, &'static str), f64>,
    w: Vec<f64>,
}

fn model() -> &'static Model {
    static M: OnceLock<Model> = OnceLock::new();
    M.get_or_init(|| {
        let v: Value = serde_json::from_str(include_str!("../../data/hand_ink.json")).unwrap();
        let canon = |s: &str| crate::cards::by_id(s).map(|d| d.id).unwrap_or_else(|| crate::state::intern(s));
        let pref = v["pref"].as_object().unwrap().iter().map(|(k, x)| (canon(k), x.as_f64().unwrap())).collect();
        let pair = v["pair"]
            .as_array()
            .unwrap()
            .iter()
            .map(|t| ((canon(t[0].as_str().unwrap()), canon(t[1].as_str().unwrap())), t[2].as_f64().unwrap()))
            .collect();
        let w = v["feat_w"].as_array().unwrap().iter().map(|x| x.as_f64().unwrap()).collect();
        Model { pref, pair, w }
    })
}

// The hand-aware ink settings on this thread (set around the ink choice from BotConfig): (weight, base weight).
thread_local! {
    static CFG: Cell<(f64, f64)> = const { Cell::new((0.0, 1.0)) };
    static PAIR_W: Cell<f64> = const { Cell::new(1.0) };
}

pub fn cfg() -> (f64, f64) {
    CFG.with(|c| c.get())
}

pub fn set_cfg(w: f64, base: f64) {
    CFG.with(|c| c.set((w, base)));
}

/// Scale of the pair terms in `score` on this thread (BotConfig.hand_ink_pair; 1 = as fit, 0 = the card's own
/// preference and position only, for the ablation).
pub fn set_pair_w(w: f64) {
    PAIR_W.with(|c| c.set(w));
}

/// How readily humans ink card `u` from `hand` with `ink` cards in the inkwell (logit scale, 0 = average card).
pub fn score(g: &Game, u: Uid, hand: &[Uid], ink: i32) -> f64 {
    let m = model();
    let id = g.c(u).d.id;
    let cost = g.c(u).d.cost;
    let copies = hand.iter().filter(|&&h| g.c(h).d.id == id).count() as i32;
    let nxt = ink + 1;
    // distinct ids in hand
    let mut ids: Vec<&'static str> = hand.iter().map(|&h| g.c(h).d.id).collect();
    ids.sort_unstable();
    ids.dedup();
    let at = |k: i32| ids.iter().filter(|&&i| crate::cards::by_id(i).is_some_and(|d| d.cost == k)).count();
    let b = |x: bool| x as i32 as f64;
    let f = [
        (copies - 1).min(2) as f64,
        (cost - nxt - 1).max(0) as f64,
        b(cost == nxt),
        b(cost == nxt + 1),
        b(cost < nxt),
        b(cost >= 7),
        b(cost == nxt && copies == 1 && at(nxt) == 1),
        b(cost == nxt + 1 && copies == 1 && at(nxt + 1) == 1),
    ];
    let mut s = m.pref.get(id).copied().unwrap_or(0.0);
    for (w, x) in m.w.iter().zip(f.iter()) {
        s += w * x;
    }
    let pw = PAIR_W.with(|c| c.get());
    if pw != 0.0 {
        for &h in &ids {
            if h != id {
                s += pw * m.pair.get(&(id, h)).copied().unwrap_or(0.0);
            }
        }
    }
    s
}

// ---------------------------------------------------------------- mulligan
struct MullModel {
    bias: f64,
    pref: HashMap<&'static str, f64>,
    pair: HashMap<(&'static str, &'static str), f64>,
    w: Vec<f64>,
}

fn mull_model() -> &'static MullModel {
    static M: OnceLock<MullModel> = OnceLock::new();
    M.get_or_init(|| {
        let v: Value = serde_json::from_str(include_str!("../../data/hand_mull.json")).unwrap();
        let canon = |s: &str| crate::cards::by_id(s).map(|d| d.id).unwrap_or_else(|| crate::state::intern(s));
        let pref = v["pref"].as_object().unwrap().iter().map(|(k, x)| (canon(k), x.as_f64().unwrap())).collect();
        let pair = v["pair"]
            .as_array()
            .unwrap()
            .iter()
            .map(|t| ((canon(t[0].as_str().unwrap()), canon(t[1].as_str().unwrap())), t[2].as_f64().unwrap()))
            .collect();
        let w = v["feat_w"].as_array().unwrap().iter().map(|x| x.as_f64().unwrap()).collect();
        MullModel { bias: v["bias"].as_f64().unwrap(), pref, pair, w }
    })
}

/// logit P(a human keeps hand[i]) for each card of the dealt hand (tools/fit_hand_mull.py feats, same order).
pub fn keep_logits(g: &Game, hand: &[Uid], play: bool) -> Vec<f64> {
    let m = mull_model();
    let ds: Vec<&'static crate::cards::CardDef> = hand.iter().map(|&u| g.c(u).d).collect();
    let b = |x: bool| x as i32 as f64;
    let p = b(play);
    (0..hand.len())
        .map(|i| {
            let d = ds[i];
            let cost = d.cost;
            let others = || ds.iter().enumerate().filter(move |(j, _)| *j != i).map(|(_, x)| *x);
            let cnt = |f: &dyn Fn(&crate::cards::CardDef) -> bool| others().filter(|x| f(x)).count() as f64;
            let le2 = cnt(&|x| x.cost <= 2);
            let big = cnt(&|x| x.cost >= 5);
            let copies = ds.iter().filter(|x| x.id == d.id).count() as i32;
            let f = [
                p,
                b(cost <= 1),
                b(cost == 2),
                b(cost == 3),
                b(cost == 4),
                b(cost == 5),
                b(cost >= 6),
                b(!d.inkable),
                p * b(cost <= 1),
                p * b(cost == 2),
                (copies - 1).min(2) as f64,
                le2,
                cnt(&|x| x.cost == 3 || x.cost == 4),
                big,
                cnt(&|x| !x.inkable),
                cnt(&|x| x.cost == cost),
                b(cost <= 2 && le2 == 0.0),
                b(cost >= 5) * big,
            ];
            let mut z = m.bias + m.pref.get(d.id).copied().unwrap_or(0.0);
            for (w, x) in m.w.iter().zip(f.iter()) {
                z += w * x;
            }
            let mut seen: Vec<&'static str> = vec![];
            for x in others() {
                if x.id != d.id && !seen.contains(&x.id) {
                    seen.push(x.id);
                    z += m.pair.get(&(d.id, x.id)).copied().unwrap_or(0.0);
                }
            }
            z
        })
        .collect()
}

/// Mean log P(a human makes these keep / send-back choices), given `keep_logits` and which positions are kept.
pub fn keep_loglik(logits: &[f64], kept: &[bool]) -> f64 {
    let ls = |z: f64| -(1.0 + (-z).exp()).ln();
    logits.iter().zip(kept).map(|(&z, &k)| if k { ls(z) } else { ls(-z) }).sum::<f64>() / logits.len().max(1) as f64
}

/// The cards a human would most likely send back: those with P(keep) < 1/2.
pub fn human_back(g: &Game, hand: &[Uid], play: bool) -> Vec<Uid> {
    keep_logits(g, hand, play).iter().zip(hand).filter(|(z, _)| **z < 0.0).map(|(_, &u)| u).collect()
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn models_load_and_cover_the_proven_decks() {
        let (m, mm) = (model(), mull_model());
        assert_eq!(m.w.len(), 8);
        assert_eq!(mm.w.len(), 18);
        assert!(m.pair.len() > 1000 && mm.pair.len() > 1000);
        for name in crate::cards::PROVEN_DECKS {
            for &i in &crate::cards::deck(name).unwrap() {
                let d = crate::cards::card(i);
                if d.inkable {
                    assert!(m.pref.contains_key(d.id), "{name}: no ink preference for {}", d.id);
                }
            }
        }
    }

    #[test]
    fn keep_loglik_prefers_the_likelier_choice() {
        let logits = [2.0, -2.0];
        assert!(keep_loglik(&logits, &[true, false]) > keep_loglik(&logits, &[false, true]));
    }
}

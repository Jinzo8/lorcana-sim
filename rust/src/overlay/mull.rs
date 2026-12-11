//! lorcana/mulligan.py's learned per-deck opening-hand model (lorcana/mulligan_weights.json) and explain_bottom,
//! the overlay's mulligan. Not the bots' mulligan model (bot/mullmodel.rs, rust/data/mull_model.json): a different
//! fit, kept as Python has it so the overlay shows the same numbers with or without Rust.

use std::collections::HashMap;

use serde_json::Value;

use super::{card_def, py_sum};
use crate::cards::CardType;
use crate::rng::PyRandom;

/// One deck's model, for one opponent (HandModel).
pub struct HandModel {
    pub names: Vec<String>,
    index: HashMap<String, usize>,
    pub w: Vec<f64>,
    b: f64,
}

fn floats(v: &Value) -> Vec<f64> {
    v.as_array().map(|a| a.iter().map(|x| x.as_f64().unwrap_or(0.0)).collect()).unwrap_or_default()
}

impl HandModel {
    /// HandModel(deck, opp): the matchup weights when there are some, else the pooled ones (with that opponent's
    /// intercept, or the mean intercept when the opponent is unknown).
    pub fn new(models: &Value, deck: &str, opp: Option<&str>) -> Option<HandModel> {
        let m = models.get(deck)?;
        let names: Vec<String> =
            m["names"].as_array()?.iter().map(|s| s.as_str().unwrap_or("").to_string()).collect();
        let index = names.iter().enumerate().map(|(i, n)| (n.clone(), i)).collect();
        let mw = opp.and_then(|o| m["matchup"].get(o)).filter(|x| !x.is_null());
        let w = floats(mw.unwrap_or(&m["pooled"]));
        let bias = m["opp_bias"].as_object();
        let b = match (opp, mw) {
            (Some(o), None) => bias.and_then(|b| b.get(o)).and_then(|x| x.as_f64()).unwrap_or(0.0),
            (Some(_), Some(_)) => 0.0,
            (None, _) => {
                let vals: Vec<f64> = bias.map(|b| b.values().map(|x| x.as_f64().unwrap_or(0.0)).collect()).unwrap_or_default();
                py_sum(vals.iter().copied()) / vals.len().max(1) as f64
            }
        };
        Some(HandModel { names, index, w, b })
    }

    pub fn weight(&self, card: &str) -> Option<f64> {
        self.index.get(&format!("has:{card}")).map(|&i| self.w[i])
    }

    /// featurize(): the feature vector of a 7-card hand.
    fn featurize(&self, hand: &[&str], first: bool) -> Vec<f64> {
        let ix = |k: &str| self.index.get(k).copied();
        let mut x = vec![0.0; self.names.len()];
        x[0] = 1.0;
        x[1] = first as i32 as f64;
        let mut cnt: Vec<(&str, i32)> = Vec::new();
        for &c in hand {
            match cnt.iter_mut().find(|(k, _)| *k == c) {
                Some(e) => e.1 += 1,
                None => cnt.push((c, 1)),
            }
        }
        for (c, k) in cnt {
            if let Some(i) = ix(&format!("has:{c}")) {
                x[i] = 1.0;
                if let Some(j) = ix(&format!("extra:{c}")) {
                    x[j] = (k.min(3) - 1) as f64;
                }
            }
        }
        let d: Vec<_> = hand.iter().map(|c| card_def(c)).collect();
        let ink = d.iter().filter(|d| d.map_or(false, |d| d.inkable)).count();
        let cost = |d: &Option<&crate::cards::CardDef>| d.map_or(0, |d| d.cost);
        let key = if ink <= 3 { Some("<=3".to_string()) } else if ink != 5 { Some(ink.to_string()) } else { None };
        if let Some(k) = key {
            if let Some(i) = ix(&format!("ink{k}")) {
                x[i] = 1.0;
            }
        }
        let cheap = d.iter().filter(|x| cost(x) <= 2).count();
        let key = if cheap >= 4 { Some("4+".to_string()) } else if cheap != 2 { Some(cheap.to_string()) } else { None };
        if let Some(k) = key {
            if let Some(i) = ix(&format!("cheap{k}")) {
                x[i] = 1.0;
            }
        }
        let set = |x: &mut Vec<f64>, k: &str, v: f64| {
            if let Some(i) = ix(k) {
                x[i] = v;
            }
        };
        set(&mut x, "n3", d.iter().filter(|x| cost(x) == 3).count() as f64);
        set(&mut x, "n5+", d.iter().filter(|x| cost(x) >= 5).count() as f64);
        set(&mut x, "first*cheap", (first as i32 * cheap.min(4) as i32) as f64);
        let play3 = d.iter().any(|x| x.map_or(false, |d| d.cost <= 3 && d.ctype == CardType::Character));
        set(&mut x, "has_play_by_3", play3 as i32 as f64);
        set(&mut x, "uninkable_big", d.iter().filter(|x| x.map_or(false, |d| !d.inkable && d.cost >= 4)).count() as f64);
        x
    }

    pub fn win_prob(&self, hand: &[&str], first: bool) -> f64 {
        let x = self.featurize(hand, first);
        let z = self.b + py_sum(self.w.iter().zip(&x).map(|(a, b)| a * b));
        1.0 / (1.0 + (-z.clamp(-30.0, 30.0)).exp())
    }
}

pub struct Explained {
    pub back: Vec<usize>,
    pub keep_prob: f64,
    pub best_prob: f64,
    /// (cards put back, win chance), best first, at most `top` + 1
    pub options: Vec<(Vec<usize>, f64)>,
    pub solo: Vec<f64>,
    pub model: HandModel,
}

/// explain_bottom(hand_ids, library_ids, first, deck, opp, samples=48, rng, margin=0.003, top=4).
pub fn explain_bottom<'a>(
    models: &Value,
    hand: &[&'a str],
    library: &[&'a str],
    first: bool,
    deck: &str,
    opp: Option<&str>,
    rng: &mut PyRandom,
) -> Option<Explained> {
    const SAMPLES: usize = 48;
    const MARGIN: f64 = 0.003;
    const TOP: usize = 4;
    let model = HandModel::new(models, deck, opp)?;
    if hand.iter().chain(library).any(|c| card_def(c).is_none()) {
        return None; // Python: KeyError on a card the sim doesn't know, so the AI's own rule decides
    }
    let n = hand.len();
    let mut libs: Vec<Vec<&'a str>> = Vec::with_capacity(SAMPLES);
    for _ in 0..SAMPLES {
        let mut lib = library.to_vec();
        rng.shuffle(&mut lib);
        lib.truncate(n);
        libs.push(lib);
    }
    let mut cache: HashMap<Vec<&'a str>, f64> = HashMap::new();
    let mut prob = |h: Vec<&'a str>| -> f64 {
        let mut k = h;
        k.sort();
        if let Some(&v) = cache.get(&k) {
            return v;
        }
        let v = model.win_prob(&k, first);
        cache.insert(k, v);
        v
    };
    let keep_v = prob(hand.to_vec());
    let mut scored: Vec<(f64, Vec<usize>)> = Vec::new();
    for mask in 1u32..(1 << n) {
        let back: Vec<usize> = (0..n).filter(|i| mask >> i & 1 == 1).collect();
        let kept: Vec<&'a str> = (0..n).filter(|i| mask >> i & 1 == 0).map(|i| hand[i]).collect();
        let vals: Vec<f64> = libs
            .iter()
            .map(|lib| {
                let mut h = kept.clone();
                h.extend_from_slice(&lib[..back.len().min(lib.len())]);
                prob(h)
            })
            .collect();
        scored.push((py_sum(vals.into_iter()) / SAMPLES as f64, back));
    }
    let (mut best, mut best_v) = (Vec::new(), keep_v);
    for (v, back) in &scored {
        if *v > best_v {
            best = back.clone();
            best_v = *v;
        }
    }
    if best_v < keep_v + MARGIN {
        best = Vec::new();
        best_v = keep_v;
    }
    let mut solo = vec![0.0; n];
    for (v, back) in &scored {
        if back.len() == 1 {
            solo[back[0]] = v - keep_v;
        }
    }
    let mut opts: Vec<(f64, Vec<usize>)> = vec![(keep_v, Vec::new())];
    opts.extend(scored.iter().cloned());
    opts.sort_by(|a, b| b.0.partial_cmp(&a.0).unwrap()); // stable, like sorted(key=-v)
    let mut chosen = vec![(best.clone(), best_v)];
    for (v, back) in opts {
        if chosen.len() > TOP {
            break;
        }
        if back != best {
            chosen.push((back, v));
        }
    }
    Some(Explained { back: best, keep_prob: keep_v, best_prob: best_v, options: chosen, solo, model })
}

//! The value model: the chance that player `p` wins from a game position, judged only from what `p` can see.
//!
//! What `p` can see (and so all the model reads):
//! - both boards (cards in play, their damage, exerted state, locations, cards under), both discards, both lore
//!   totals, both inkwell sizes and how much ink is ready, both hand and deck sizes, the turn and who is moving;
//! - `p`'s own hand and own inkwell;
//! - of the opponent's hidden cards, only the inked cards the engine marks revealed (`revealed_ink`) and the hand
//!   cards `p` has seen go there (`known_hand`: bounced or returned cards).
//!
//! It never reads the opponent's unseen hand cards or either deck's order or contents (`tests` checks that
//! redealing and rewriting every hidden card leaves the features unchanged).
//!
//! Model (data/value_model.json, trained by tools/value_train.py): standardised dense features x, plus every
//! visible card's vector (shared by all zones) summed per zone and projected by that zone's matrix, -> two tanh
//! hidden layers -> logit, plus a linear path on x. `win_prob` is the sigmoid.

pub mod features;

use std::collections::HashMap;
use std::sync::OnceLock;

use serde_json::Value;

use crate::game::Game;
pub use features::{observe, Obs, DENSE_NAMES, N_DENSE, N_ZONES, ZONE_NAMES};

pub struct ValueModel {
    pub version: String,
    vocab: HashMap<String, usize>,
    mean: Vec<f32>,
    std: Vec<f32>,
    /// dense -> h1, row-major [N_DENSE][h1]
    w1: Vec<f32>,
    /// card vectors, row-major [nv][k] (row 0: unknown card)
    cvec: Vec<f32>,
    /// zone projections, row-major [N_ZONES][k][h1]
    proj: Vec<f32>,
    k: usize,
    b1: Vec<f32>,
    /// h1 -> h2, row-major [h1][h2]
    w2: Vec<f32>,
    b2: Vec<f32>,
    w3: Vec<f32>,
    b3: f32,
    wlin: Vec<f32>,
    h1: usize,
    h2: usize,
    /// this build's zone -> the model's zone (None: the model was trained without that zone and ignores it)
    zone_map: [Option<usize>; N_ZONES],
    nz: usize,
    /// output temperature fitted on validation games: logit = a * raw + b
    calib: [f32; 2],
}

fn fv(v: &Value) -> Vec<f32> {
    v.as_array().map(|a| a.iter().map(|x| x.as_f64().unwrap_or(0.0) as f32).collect()).unwrap_or_default()
}
fn flat(v: &Value) -> Vec<f32> {
    v.as_array().map(|a| a.iter().flat_map(|r| fv(r)).collect()).unwrap_or_default()
}

impl ValueModel {
    pub fn from_json(text: &str) -> Result<Self, String> {
        let d: Value = serde_json::from_str(text).map_err(|e| e.to_string())?;
        let names: Vec<&str> = d["dense_names"].as_array().ok_or("dense_names")?.iter().filter_map(|x| x.as_str()).collect();
        if names.len() != N_DENSE || names.iter().zip(DENSE_NAMES.iter()).any(|(a, b)| a != b) {
            return Err(format!(
                "the model was trained on other features ({} dense, this build has {}): retrain it",
                names.len(),
                N_DENSE
            ));
        }
        let vocab: HashMap<String, usize> = d["vocab"]
            .as_array()
            .ok_or("vocab")?
            .iter()
            .enumerate()
            .map(|(i, x)| (x.as_str().unwrap_or("").to_string(), i + 1))
            .collect();
        let nv = vocab.len() + 1;
        // zones by name, so a model trained before a zone existed still loads (it never reads that zone)
        let mzones: Vec<String> = match d["zones"].as_array() {
            Some(a) => a.iter().map(|x| x.as_str().unwrap_or("").to_string()).collect(),
            None => ZONE_NAMES.iter().take(d["zones"].as_u64().unwrap_or(N_ZONES as u64) as usize).map(|s| s.to_string()).collect(),
        };
        for z in mzones.iter() {
            if !ZONE_NAMES.contains(&z.as_str()) {
                return Err(format!("the model reads zone {z}, which this build doesn't have: retrain it"));
            }
        }
        let mut zone_map = [None; N_ZONES];
        for (i, z) in ZONE_NAMES.iter().enumerate() {
            zone_map[i] = mzones.iter().position(|m| m == z);
        }
        let nz = mzones.len();
        let b1 = fv(&d["b1"]);
        let b2 = fv(&d["b2"]);
        let (h1, h2) = (b1.len(), b2.len());
        let m = ValueModel {
            version: d["version"].as_str().unwrap_or("").to_string(),
            vocab,
            mean: fv(&d["mean"]),
            std: fv(&d["std"]).into_iter().map(|s| if s < 1e-6 { 1.0 } else { s }).collect(),
            w1: flat(&d["W1"]),
            cvec: flat(&d["C"]),
            proj: flat(&d["P"]),
            k: d["C"].as_array().and_then(|a| a.first()).and_then(|r| r.as_array()).map_or(0, |r| r.len()),
            b1,
            w2: flat(&d["W2"]),
            b2,
            w3: fv(&d["w3"]),
            b3: d["b3"].as_f64().unwrap_or(0.0) as f32,
            wlin: fv(&d["wlin"]),
            h1,
            h2,
            zone_map,
            nz,
            calib: match d.get("calib").map(fv) {
                Some(c) if c.len() == 2 => [c[0], c[1]],
                _ => [1.0, 0.0],
            },
        };
        if m.w1.len() != N_DENSE * h1 || m.cvec.len() != nv * m.k || m.proj.len() != nz * m.k * h1 || m.w2.len() != h1 * h2 || m.w3.len() != h2 {
            return Err("value model: weight shapes don't match".into());
        }
        if m.k > 64 {
            return Err("value model: card vectors longer than 64".into());
        }
        Ok(m)
    }

    pub fn load(path: &str) -> Result<Self, String> {
        Self::from_json(&std::fs::read_to_string(path).map_err(|e| format!("{path}: {e}"))?)
    }

    /// Logit of p's chance to win, from what p can see.
    pub fn logit(&self, g: &Game, p: u8) -> f64 {
        self.logit_obs(&observe(g, p))
    }

    pub fn logit_obs(&self, o: &Obs) -> f64 {
        let mut x = [0f32; N_DENSE];
        for i in 0..N_DENSE {
            x[i] = (o.dense[i] - self.mean[i]) / self.std[i];
        }
        let h1n = self.h1;
        let mut h = self.b1.clone();
        for (i, xi) in x.iter().enumerate() {
            if *xi == 0.0 {
                continue;
            }
            let row = &self.w1[i * h1n..(i + 1) * h1n];
            for j in 0..h1n {
                h[j] += xi * row[j];
            }
        }
        let k = self.k;
        let mut bag = [[0f32; 64]; N_ZONES];
        for &(z, id) in o.cards.iter() {
            let Some(mz) = self.zone_map[z as usize] else { continue };
            let r = self.vocab.get(id).copied().unwrap_or(0);
            let row = &self.cvec[r * k..(r + 1) * k];
            let b = &mut bag[mz];
            for j in 0..k {
                b[j] += row[j];
            }
        }
        for (z, b) in bag.iter().take(self.nz).enumerate() {
            for i in 0..k {
                if b[i] == 0.0 {
                    continue;
                }
                let row = &self.proj[(z * k + i) * h1n..(z * k + i + 1) * h1n];
                for j in 0..h1n {
                    h[j] += b[i] * row[j];
                }
            }
        }
        for v in h.iter_mut() {
            *v = v.tanh();
        }
        let mut h2 = self.b2.clone();
        for (i, hi) in h.iter().enumerate() {
            let row = &self.w2[i * self.h2..(i + 1) * self.h2];
            for j in 0..self.h2 {
                h2[j] += hi * row[j];
            }
        }
        let mut z = self.b3;
        for j in 0..self.h2 {
            z += h2[j].tanh() * self.w3[j];
        }
        for i in 0..N_DENSE {
            z += x[i] * self.wlin[i];
        }
        (self.calib[0] * z + self.calib[1]) as f64
    }

    /// p's chance to win (a finished game scores 1 / 0.5 / 0).
    pub fn win_prob(&self, g: &Game, p: u8) -> f64 {
        if g.ended {
            return match g.winner {
                Some(w) if w == p => 1.0,
                None => 0.5,
                _ => 0.0,
            };
        }
        1.0 / (1.0 + (-self.logit(g, p)).exp())
    }
}

/// The model shipped in data/value_model.json, or the file named by LORCANA_VALUE_MODEL.
pub fn model() -> &'static ValueModel {
    static M: OnceLock<ValueModel> = OnceLock::new();
    M.get_or_init(|| match std::env::var("LORCANA_VALUE_MODEL") {
        Ok(path) if !path.is_empty() => ValueModel::load(&path).expect("LORCANA_VALUE_MODEL"),
        _ => ValueModel::from_json(include_str!("../../data/value_model.json")).expect("data/value_model.json"),
    })
}

/// The model in the file at `path`, loaded once per path (the search's `leaf=value@path`).
pub fn model_at(path: &str) -> &'static ValueModel {
    thread_local! {
        static LOCAL: std::cell::RefCell<HashMap<String, &'static ValueModel>> = Default::default();
    }
    if let Some(v) = LOCAL.with(|l| l.borrow().get(path).copied()) {
        return v;
    }
    let v = model_at_shared(path);
    LOCAL.with(|l| l.borrow_mut().insert(path.to_string(), v));
    v
}

fn model_at_shared(path: &str) -> &'static ValueModel {
    static M: OnceLock<std::sync::Mutex<HashMap<String, &'static ValueModel>>> = OnceLock::new();
    let mut m = M.get_or_init(Default::default).lock().unwrap();
    if let Some(v) = m.get(path) {
        return v;
    }
    let v: &'static ValueModel = Box::leak(Box::new(ValueModel::load(path).unwrap_or_else(|e| panic!("value model {path}: {e}"))));
    m.insert(path.to_string(), v);
    v
}

/// The candidate model retrained without the bot games that had a control deck in either seat (Circle of Life,
/// Emerald/Amethyst, Emerald/Ruby); replays kept. data/value_model_noctl.json, or LORCANA_VALUE_MODEL_NOCTL.
/// Not the default: pick it with the search option `leaf=value_noctl` (results/value-model/noctl.md).
pub fn model_noctl() -> &'static ValueModel {
    static M: OnceLock<ValueModel> = OnceLock::new();
    M.get_or_init(|| match std::env::var("LORCANA_VALUE_MODEL_NOCTL") {
        Ok(path) if !path.is_empty() => ValueModel::load(&path).expect("LORCANA_VALUE_MODEL_NOCTL"),
        _ => ValueModel::from_json(include_str!("../../data/value_model_noctl.json")).expect("data/value_model_noctl.json"),
    })
}

/// p's chance to win according to the shipped value model.
pub fn win_prob(g: &Game, p: u8) -> f64 {
    model().win_prob(g, p)
}

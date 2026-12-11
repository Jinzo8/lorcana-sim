//! The hand guesser: which of the opponent's unseen cards are likely in their hand, judged only from what the
//! guessing player can see (the opponent's inkwell, board, discard, the cards they inked, how much ink they left
//! unspent in their last turns, whether they skipped inking, their mulligan).
//!
//! The pool is the opponent's unseen cards (their hand except cards we saw go there, plus their deck), as the
//! search's redeal takes it (their decklist known). For every card in the pool the model gives a score; the
//! chance a copy is in hand is sigmoid(logit(k / N) + score), k the unseen hand size and N the pool size.
//!
//! Use:
//!   - `redeal(h, p, rng, Guess::Model)` in place of search::determinize: the opponent's hidden hand is drawn
//!     from the pool by the model's weights (successive sampling, weight exp(score)), the rest is their deck;
//!   - `hand_probs(g, p)` for each unseen card's chance to be in hand (for MCTS or a UI).
//!
//! The model is a logistic regression on the features below plus three weights per card (card index): a
//! bias, the same by game length, and "could have played it last turn". Trained by the `handguess` bin
//! on self-play bot games and/or duels.ink replays; weights in data/hand_model.json (override:
//! LORCANA_HAND_MODEL).

use std::collections::HashMap;
use std::sync::OnceLock;

use serde::{Deserialize, Serialize};

use crate::cards::{CardDef, CardType};
use crate::game::Game;
use crate::rng::PyRandom;
use crate::state::{Uid, Zone};

pub mod data;

/// Names of the dense inputs of a pool row (one row per card index in the pool).
pub const DENSE: [&str; 38] = [
    "bias",
    "turns/10",
    "hand/7",
    "ink/7",
    "cost/10",
    "inkable",
    "character",
    "action",
    "song",
    "item",
    "location",
    "has_shift",
    "aff<=-3",
    "aff=-2",
    "aff=-1",
    "aff=0",
    "aff=1",
    "aff=2",
    "aff=3",
    "aff>=4",
    "could_last",
    "could_3",
    "song_could_last",
    "inkable*skipped_ink",
    "inkable*missed_ink",
    "cost*turns",
    "cost^2",
    "action*turns",
    "mulligan*cost*early",
    "seen_copies/4",
    "inked_copies/4",
    "shift_base_in_play",
    "shift_affordable",
    "char*own_board",
    "action*their_board",
    "pool_copies/4",
    "unspent_last/5",
    "hand/7*cost",
];
pub const N_DENSE: usize = DENSE.len();
/// Per-card weights: bias, turns/10, could_last.
pub const N_CARD: usize = 3;

/// One pool row: every unseen copy of one card.
#[derive(Clone, Debug)]
pub struct Row {
    pub idx: u16,
    pub uids: Vec<Uid>,
    pub x: [f32; N_DENSE],
    pub c: [f32; N_CARD],
}

/// What p sees of the opponent's unseen cards.
#[derive(Clone, Debug, Default)]
pub struct Obs {
    /// unseen hand size
    pub k: usize,
    /// pool size (unseen hand + deck)
    pub n: usize,
    /// hand cards p knows (they saw them go there)
    pub known: Vec<Uid>,
    pub rows: Vec<Row>,
}

/// Can the card be played from hand for its cost (songs too: they can be paid with ink).
fn castable(d: &CardDef) -> bool {
    matches!(d.ctype, CardType::Character | CardType::Action | CardType::Item | CardType::Location)
}

/// The guesser's view of p's opponent's unseen cards.
pub fn observe(g: &Game, p: u8) -> Obs {
    let o = Game::opp(p);
    let op = g.pl(o);
    let me = g.pl(p);
    let known: Vec<Uid> = op.hand.iter().copied().filter(|&u| op.known_hand.contains(u)).collect();
    let k = op.hand.len() - known.len();
    let pool: Vec<Uid> = op.hand.iter().chain(op.deck.iter()).copied().filter(|&u| !op.known_hand.contains(u)).collect();
    let n = pool.len();
    let t = op.turns_taken as f32 / 10.0;
    let ink = op.inkwell.len() as i32;
    let hand7 = op.hand.len() as f32 / 7.0;
    let stats = &op.turn_stats;
    let last = stats.last().map(|s| s.3);
    let last3: Vec<i32> = stats.iter().rev().take(3).map(|s| s.3).collect();
    let skipped = op.skipped_ink_last as i32 as f32;
    let missed = op.missed_ink as f32 / 3.0;
    let mull = op.mulligan_n.max(0) as f32 / 4.0;
    let early = (op.turns_taken <= 2) as i32 as f32;
    let my_board = me.play.iter().filter(|&&u| g.c(u).d.is_char()).count() as f32 / 6.0;
    let their_board = op.play.iter().filter(|&&u| g.c(u).d.is_char()).count() as f32 / 6.0;
    // copies of each card index p has seen (not in hand or deck), and inked
    let mut seen: HashMap<u16, u32> = HashMap::new();
    for c in g.cards.iter() {
        if c.owner == o && !matches!(c.zone, Zone::Hand | Zone::Deck) {
            *seen.entry(c.d.idx).or_default() += 1;
        }
    }
    for &u in &known {
        *seen.entry(g.c(u).d.idx).or_default() += 1;
    }
    let mut inked: HashMap<u16, u32> = HashMap::new();
    for &(_, idx, _) in &op.ink_log {
        *inked.entry(idx).or_default() += 1;
    }
    let mut by_idx: Vec<(u16, Vec<Uid>)> = vec![];
    for &u in &pool {
        let i = g.c(u).d.idx;
        match by_idx.iter_mut().find(|x| x.0 == i) {
            Some(x) => x.1.push(u),
            None => by_idx.push((i, vec![u])),
        }
    }
    let rows = by_idx
        .into_iter()
        .map(|(idx, uids)| {
            let d = g.c(uids[0]).d;
            let cost = d.cost;
            let c10 = cost as f32 / 10.0;
            let aff = cost - (ink + 1);
            let can = castable(d);
            let could_last = can && last.map_or(false, |u| u >= cost);
            let could3 = if can { last3.iter().filter(|&&u| u >= cost).count() as f32 / 3.0 } else { 0.0 };
            let base_in_play = d.shift.is_some()
                && op.play.iter().any(|&b| {
                    let bd = g.c(b).d;
                    bd.idx != d.idx && d.shift_names.iter().any(|nm| bd.name_parts.contains(nm))
                });
            let shift_aff = base_in_play && d.shift.map_or(false, |s| s <= ink + 1);
            let mut x = [0f32; N_DENSE];
            x[0] = 1.0;
            x[1] = t;
            x[2] = k as f32 / 7.0;
            x[3] = ink as f32 / 7.0;
            x[4] = c10;
            x[5] = d.inkable as i32 as f32;
            x[6] = d.is_char() as i32 as f32;
            x[7] = (d.is(CardType::Action) && !d.song) as i32 as f32;
            x[8] = d.song as i32 as f32;
            x[9] = d.is(CardType::Item) as i32 as f32;
            x[10] = d.is(CardType::Location) as i32 as f32;
            x[11] = d.shift.is_some() as i32 as f32;
            x[12 + (aff.clamp(-3, 4) + 3) as usize] = 1.0;
            x[20] = could_last as i32 as f32;
            x[21] = could3;
            x[22] = (d.song && could_last) as i32 as f32;
            x[23] = x[5] * skipped;
            x[24] = x[5] * missed;
            x[25] = c10 * t;
            x[26] = c10 * c10;
            x[27] = x[7] * t;
            x[28] = mull * c10 * early;
            x[29] = *seen.get(&idx).unwrap_or(&0) as f32 / 4.0;
            x[30] = *inked.get(&idx).unwrap_or(&0) as f32 / 4.0;
            x[31] = base_in_play as i32 as f32;
            x[32] = shift_aff as i32 as f32;
            x[33] = x[6] * my_board;
            x[34] = x[7] * their_board;
            x[35] = uids.len() as f32 / 4.0;
            x[36] = last.unwrap_or(0) as f32 / 5.0;
            x[37] = hand7 * c10;
            let c = [1.0, t, x[20]];
            Row { idx, uids, x, c }
        })
        .collect();
    Obs { k, n, known, rows }
}

#[derive(Clone, Debug, Default, Serialize, Deserialize)]
pub struct HandModel {
    /// feature names, for checking a weights file against the code
    pub names: Vec<String>,
    pub w: Vec<f32>,
    /// optional hidden layer: score += sum_j v[j] * relu(h[j] . x + hb[j])
    #[serde(default)]
    pub h: Vec<Vec<f32>>,
    #[serde(default)]
    pub hb: Vec<f32>,
    #[serde(default)]
    pub v: Vec<f32>,
    /// per card id (CardDef.id): N_CARD weights
    pub cards: HashMap<String, Vec<f32>>,
    #[serde(skip)]
    by_idx: HashMap<u16, [f32; N_CARD]>,
    /// training notes (data, scores)
    #[serde(default)]
    pub info: serde_json::Value,
}

impl HandModel {
    pub fn from_json(s: &str) -> Result<Self, String> {
        let mut m: HandModel = serde_json::from_str(s).map_err(|e| e.to_string())?;
        if m.w.len() != N_DENSE || m.names.iter().zip(DENSE.iter()).any(|(a, b)| a != b) {
            return Err(format!("hand model inputs {:?} don't match the code's {:?}", m.names, DENSE));
        }
        m.index();
        Ok(m)
    }

    pub fn load(path: &str) -> Result<Self, String> {
        Self::from_json(&std::fs::read_to_string(path).map_err(|e| format!("{path}: {e}"))?)
    }

    /// Fill the card-index lookup from `cards` (ids unknown to this build are skipped).
    pub fn index(&mut self) {
        self.by_idx.clear();
        for (id, v) in &self.cards {
            if let Some(d) = crate::cards::by_id(id) {
                let mut a = [0f32; N_CARD];
                for (x, y) in a.iter_mut().zip(v) {
                    *x = *y;
                }
                self.by_idx.insert(d.idx, a);
            }
        }
    }

    pub fn card_w(&self, idx: u16) -> Option<&[f32; N_CARD]> {
        self.by_idx.get(&idx)
    }

    /// The row's score (log odds of a copy being in hand, relative to the base rate k / N).
    /// The score of the dense inputs alone.
    pub fn dense(&self, x: &[f32; N_DENSE]) -> f32 {
        let mut s: f32 = self.w.iter().zip(x.iter()).map(|(a, b)| a * b).sum();
        for j in 0..self.v.len() {
            let z: f32 = self.hb[j] + self.h[j].iter().zip(x.iter()).map(|(a, b)| a * b).sum::<f32>();
            if z > 0.0 {
                s += self.v[j] * z;
            }
        }
        s
    }

    pub fn score(&self, r: &Row) -> f64 {
        let mut s: f32 = self.dense(&r.x);
        if let Some(cw) = self.by_idx.get(&r.idx) {
            s += cw.iter().zip(r.c.iter()).map(|(a, b)| a * b).sum::<f32>();
        }
        s as f64
    }
}

/// The model shipped in data/hand_model.json, or the file named by LORCANA_HAND_MODEL.
pub fn model() -> &'static HandModel {
    static M: OnceLock<HandModel> = OnceLock::new();
    M.get_or_init(|| match std::env::var("LORCANA_HAND_MODEL") {
        Ok(path) if !path.is_empty() => HandModel::load(&path).expect("LORCANA_HAND_MODEL"),
        _ => HandModel::from_json(include_str!("../../data/hand_model.json")).expect("data/hand_model.json"),
    })
}

pub fn logit(p: f64) -> f64 {
    let p = p.clamp(1e-6, 1.0 - 1e-6);
    (p / (1.0 - p)).ln()
}

/// Each unseen card of p's opponent with its chance to be in their hand (by the shipped model). Cards p saw go
/// to the hand are left out (they are in hand for sure).
pub fn hand_probs(g: &Game, p: u8) -> Vec<(Uid, f64)> {
    hand_probs_with(g, p, model())
}

pub fn hand_probs_with(g: &Game, p: u8, m: &HandModel) -> Vec<(Uid, f64)> {
    let obs = observe(g, p);
    if obs.n == 0 {
        return vec![];
    }
    let base = logit(obs.k as f64 / obs.n as f64);
    let mut out = vec![];
    for r in &obs.rows {
        let q = if obs.k == 0 { 0.0 } else { 1.0 / (1.0 + (-(base + m.score(r))).exp()) };
        out.extend(r.uids.iter().map(|&u| (u, q)));
    }
    out
}

/// How the redeal fills the opponent's hidden hand.
#[derive(Clone, Copy, Debug, PartialEq)]
pub enum Guess {
    /// every unseen card equally likely (the search's original redeal)
    Uniform,
    /// weighted by the hand model
    Model,
    /// keep the opponent's real hand (cheating; an upper bound for any guesser)
    Oracle,
}

impl Guess {
    pub fn parse(s: &str) -> Result<Guess, String> {
        match s {
            "" | "uniform" => Ok(Guess::Uniform),
            "model" => Ok(Guess::Model),
            "oracle" => Ok(Guess::Oracle),
            x => Err(format!("unknown guess {x} (uniform, model, oracle)")),
        }
    }
}

/// k of `pool` drawn without replacement, each draw proportional to `w` (successive sampling).
fn weighted_pick(pool: &[Uid], w: &[f64], k: usize, rng: &mut PyRandom) -> Vec<bool> {
    let mut taken = vec![false; pool.len()];
    let mut left: f64 = w.iter().sum();
    for _ in 0..k.min(pool.len()) {
        let mut r = rng.random() * left;
        let mut pick = None;
        for i in 0..pool.len() {
            if taken[i] {
                continue;
            }
            pick = Some(i);
            r -= w[i];
            if r <= 0.0 {
                break;
            }
        }
        let i = pick.unwrap();
        taken[i] = true;
        left -= w[i];
        if left <= 0.0 {
            left = pool.iter().enumerate().filter(|(j, _)| !taken[*j]).map(|(j, _)| w[j]).sum();
        }
    }
    taken
}

/// Hide what p can't know in a copy of the game, as search::determinize, but the opponent's hidden hand is
/// drawn by `how`. With `Guess::Uniform` this is exactly search::determinize (same RNG use).
pub fn redeal(h: &mut Game, p: u8, rng: &mut PyRandom, how: Guess) {
    match how {
        Guess::Uniform => crate::bot::search::determinize(h, p, rng),
        Guess::Oracle => {
            let o = Game::opp(p);
            let mut deck = std::mem::take(&mut h.plm(o).deck);
            rng.shuffle(&mut deck);
            h.plm(o).deck = deck;
            let mut mine = std::mem::take(&mut h.plm(p).deck);
            rng.shuffle(&mut mine);
            h.plm(p).deck = mine;
            crate::bot::search::pin_bottom(h, p, rng);
        }
        Guess::Model => redeal_with(h, p, rng, model()),
    }
}

pub fn redeal_with(h: &mut Game, p: u8, rng: &mut PyRandom, m: &HandModel) {
    let o = Game::opp(p);
    let obs = observe(h, p);
    let mut pool: Vec<Uid> = vec![];
    let mut w: Vec<f64> = vec![];
    for r in &obs.rows {
        let s = m.score(r).clamp(-20.0, 20.0).exp();
        for &u in &r.uids {
            pool.push(u);
            w.push(s);
        }
    }
    // shuffle first so the order of the pool carries no information
    let mut order: Vec<usize> = (0..pool.len()).collect();
    rng.shuffle(&mut order);
    let pool: Vec<Uid> = order.iter().map(|&i| pool[i]).collect();
    let w: Vec<f64> = order.iter().map(|&i| w[i]).collect();
    let taken = weighted_pick(&pool, &w, obs.k, rng);
    let mut hand = obs.known.clone();
    let mut deck = vec![];
    for (i, &u) in pool.iter().enumerate() {
        if taken[i] {
            hand.push(u);
        } else {
            deck.push(u);
        }
    }
    rng.shuffle(&mut deck);
    for &u in &hand {
        h.cm(u).zone = Zone::Hand;
    }
    for &u in &deck {
        h.cm(u).zone = Zone::Deck;
    }
    let opm = h.plm(o);
    opm.hand = hand;
    opm.deck = deck;
    let mut mine = std::mem::take(&mut h.plm(p).deck);
    rng.shuffle(&mut mine);
    h.plm(p).deck = mine;
    crate::bot::search::pin_bottom(h, p, rng);
}

impl crate::bot::search::HandGuess for Guess {
    fn redeal(&self, h: &mut Game, p: u8, rng: &mut PyRandom) {
        redeal(h, p, rng, *self)
    }
}

/// The search's hand guess for a `guess` setting ("uniform" keeps search::Uniform).
pub fn from_config(s: &str) -> std::sync::Arc<dyn crate::bot::search::HandGuess> {
    match Guess::parse(s).expect("search setting guess") {
        Guess::Uniform => std::sync::Arc::new(crate::bot::search::Uniform),
        g => std::sync::Arc::new(g),
    }
}

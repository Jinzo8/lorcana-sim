//! Training data, training and scoring for the hand guesser (guess/mod.rs).
//!
//! A position is one moment where a player decides (the first decision of each of their turns): the guesser's
//! rows for the opponent's unseen cards, each with how many of its copies are really in the hidden hand.
//! Positions come from bot self-play (`selfplay`) or duels.ink replays (the replay owner's hand is known, so
//! the other seat guesses it; `replay_positions`). Files are a small binary format (`write` / `read`).

use std::cell::RefCell;
use std::collections::HashMap;
use std::io::{Read, Write};
use std::rc::Rc;

use super::{observe, HandModel, Obs, DENSE, N_CARD, N_DENSE};
use crate::game::{Action, Game};
use crate::policy::{AskInfo, Choice, Policy};
use crate::state::Uid;

#[derive(Clone, Debug)]
pub struct PRow {
    /// card id (CardDef.id)
    pub id: String,
    pub copies: u8,
    /// copies really in the hidden hand
    pub y: u8,
    pub x: [f32; N_DENSE],
    pub c: [f32; N_CARD],
}

#[derive(Clone, Debug)]
pub struct Pos {
    /// game hash (for the split)
    pub gid: u64,
    /// 0 self-play, 1 replay
    pub src: u8,
    pub turn: u16,
    pub k: u16,
    pub n: u16,
    pub rows: Vec<PRow>,
}

/// The position for p's guess of their opponent in g, with the real answers from g.
pub fn label(g: &Game, p: u8, gid: u64, src: u8) -> Option<Pos> {
    let obs: Obs = observe(g, p);
    if obs.k == 0 || obs.rows.len() < 2 {
        return None;
    }
    let o = Game::opp(p);
    let hand = &g.pl(o).hand;
    let rows = obs
        .rows
        .iter()
        .map(|r| PRow {
            id: g.c(r.uids[0]).d.id.to_string(),
            copies: r.uids.len() as u8,
            y: r.uids.iter().filter(|u| hand.contains(u)).count() as u8,
            x: r.x,
            c: r.c,
        })
        .collect();
    Some(Pos { gid, src, turn: g.turn.max(0) as u16, k: obs.k as u16, n: obs.n as u16, rows })
}

/// 2 test, 1 validation, 0 training (by game)
pub fn split(gid: u64) -> u8 {
    match (gid.wrapping_mul(0x9E3779B97F4A7C15) >> 32) % 10 {
        0 => 2,
        1 => 1,
        _ => 0,
    }
}

// ------------------------------------------------------------------------------------------------ files

const MAGIC: &[u8; 8] = b"HANDG001";

pub fn write(path: &str, ps: &[Pos]) -> std::io::Result<()> {
    let mut ids: Vec<String> = vec![];
    let mut at: HashMap<String, u16> = HashMap::new();
    for p in ps {
        for r in &p.rows {
            if !at.contains_key(&r.id) {
                at.insert(r.id.clone(), ids.len() as u16);
                ids.push(r.id.clone());
            }
        }
    }
    let mut b: Vec<u8> = vec![];
    b.extend_from_slice(MAGIC);
    b.extend_from_slice(&(N_DENSE as u32).to_le_bytes());
    let idj = serde_json::to_vec(&ids).unwrap();
    b.extend_from_slice(&(idj.len() as u32).to_le_bytes());
    b.extend_from_slice(&idj);
    b.extend_from_slice(&(ps.len() as u64).to_le_bytes());
    for p in ps {
        b.extend_from_slice(&p.gid.to_le_bytes());
        b.push(p.src);
        b.extend_from_slice(&p.turn.to_le_bytes());
        b.extend_from_slice(&p.k.to_le_bytes());
        b.extend_from_slice(&p.n.to_le_bytes());
        b.extend_from_slice(&(p.rows.len() as u16).to_le_bytes());
        for r in &p.rows {
            b.extend_from_slice(&at[&r.id].to_le_bytes());
            b.push(r.copies);
            b.push(r.y);
            for v in r.x.iter().chain(r.c.iter()) {
                b.extend_from_slice(&v.to_le_bytes());
            }
        }
    }
    let f = std::fs::File::create(path)?;
    let mut z = flate2::write::GzEncoder::new(f, flate2::Compression::fast());
    z.write_all(&b)?;
    z.finish()?;
    Ok(())
}

pub fn read(path: &str) -> Result<Vec<Pos>, String> {
    let f = std::fs::File::open(path).map_err(|e| format!("{path}: {e}"))?;
    let mut b = vec![];
    flate2::read::GzDecoder::new(f).read_to_end(&mut b).map_err(|e| format!("{path}: {e}"))?;
    let mut i = 0usize;
    let mut take = |n: usize| -> &[u8] {
        let s = &b[i..i + n];
        i += n;
        s
    };
    if take(8) != MAGIC {
        return Err(format!("{path}: not a hand-guess file"));
    }
    let nd = u32::from_le_bytes(take(4).try_into().unwrap()) as usize;
    if nd != N_DENSE {
        return Err(format!("{path}: {nd} inputs, the code has {N_DENSE}"));
    }
    let nj = u32::from_le_bytes(take(4).try_into().unwrap()) as usize;
    let ids: Vec<String> = serde_json::from_slice(take(nj)).map_err(|e| e.to_string())?;
    let np = u64::from_le_bytes(take(8).try_into().unwrap()) as usize;
    let mut ps = Vec::with_capacity(np);
    let f32_ = |s: &[u8]| f32::from_le_bytes(s.try_into().unwrap());
    for _ in 0..np {
        let gid = u64::from_le_bytes(take(8).try_into().unwrap());
        let src = take(1)[0];
        let turn = u16::from_le_bytes(take(2).try_into().unwrap());
        let k = u16::from_le_bytes(take(2).try_into().unwrap());
        let n = u16::from_le_bytes(take(2).try_into().unwrap());
        let nr = u16::from_le_bytes(take(2).try_into().unwrap()) as usize;
        let mut rows = Vec::with_capacity(nr);
        for _ in 0..nr {
            let id = ids[u16::from_le_bytes(take(2).try_into().unwrap()) as usize].clone();
            let copies = take(1)[0];
            let y = take(1)[0];
            let mut x = [0f32; N_DENSE];
            for v in x.iter_mut() {
                *v = f32_(take(4));
            }
            let mut c = [0f32; N_CARD];
            for v in c.iter_mut() {
                *v = f32_(take(4));
            }
            rows.push(PRow { id, copies, y, x, c });
        }
        ps.push(Pos { gid, src, turn, k, n, rows });
    }
    Ok(ps)
}

// ------------------------------------------------------------------------------------------------ self-play

/// Wraps a bot and records the guess position at the first decision of each of its turns.
struct Recorder {
    inner: Box<dyn Policy>,
    out: Rc<RefCell<Vec<Pos>>>,
    last_turn: i32,
    gid: u64,
}

impl Policy for Recorder {
    fn typed_decisions(&self) -> bool {
        self.inner.typed_decisions()
    }
    fn tracks_calls(&self) -> bool {
        self.inner.tracks_calls()
    }
    fn has_decide(&self) -> bool {
        self.inner.has_decide()
    }
    fn has_prefer(&self) -> bool {
        self.inner.has_prefer()
    }
    fn mulligan(&mut self, g: &Game, p: u8, hand: &[Uid]) -> Vec<Uid> {
        self.inner.mulligan(g, p, hand)
    }
    fn choose_action(&mut self, g: &Game, p: u8, actions: &[Action]) -> usize {
        if g.turn != self.last_turn && g.active == p {
            self.last_turn = g.turn;
            if let Some(pos) = label(g, p, self.gid, 0) {
                self.out.borrow_mut().push(pos);
            }
        }
        self.inner.choose_action(g, p, actions)
    }
    fn choose(&mut self, g: &Game, p: u8, kind: &'static str, options: &[Choice], info: &AskInfo) -> Option<usize> {
        self.inner.choose(g, p, kind, options, info)
    }
}

pub const DECKS: [&str; 8] = [
    "porfiry",
    "porfiry-v1",
    "amber-steel-worlds",
    "circle-of-life-worlds",
    "detectives-worlds",
    "princess-aggro-worlds",
    "emerald-ruby-worlds",
    "emerald-amethyst-red",
];

/// One self-play game between two roster bots (names), recording both sides' positions.
pub fn selfplay_game(bots: [&str; 2], decks: [&str; 2], seed: u64) -> Vec<Pos> {
    let out = Rc::new(RefCell::new(vec![]));
    let gid = seed.wrapping_mul(0xA24BAED4963EE407) ^ 0x5EED;
    let mk = |i: usize| -> Box<dyn Policy> {
        let inner = crate::bot::roster::build(bots[i], seed * 7 + i as u64).expect("bot");
        Box::new(Recorder { inner, out: out.clone(), last_turn: -1, gid })
    };
    let d0 = crate::cards::deck(decks[0]).expect("deck");
    let d1 = crate::cards::deck(decks[1]).expect("deck");
    let mut g = Game::new([&d0, &d1], [mk(0), mk(1)], seed, Some((seed % 2) as u8));
    g.play_game();
    drop(g);
    Rc::try_unwrap(out).map(|c| c.into_inner()).unwrap_or_default()
}

// ------------------------------------------------------------------------------------------------ training

fn sigmoid(z: f64) -> f64 {
    1.0 / (1.0 + (-z.clamp(-40.0, 40.0)).exp())
}

/// Per-copy log loss and top-k hit rate of a scorer over positions.
#[derive(Default, Clone, Debug, serde::Serialize)]
pub struct Score {
    pub positions: usize,
    pub copies: f64,
    /// mean log loss per unseen copy (in hand or not)
    pub log_loss: f64,
    /// share of the real hidden hand found in the scorer's top k copies
    pub topk: f64,
    /// mean over positions of the sum of log q over the real hidden hand's cards (a rough hand score, not a
    /// likelihood: it ignores the cards not in hand)
    pub hand_ll: f64,
}

pub fn score_with(ps: &[&Pos], f: &dyn Fn(&PRow) -> f64) -> Score {
    let mut s = Score::default();
    for p in ps {
        let base = super::logit(p.k as f64 / p.n as f64);
        let mut ranked: Vec<(f64, u8, u8)> = vec![];
        for r in &p.rows {
            let z = f(r);
            let q = sigmoid(base + z).clamp(1e-6, 1.0 - 1e-6);
            s.log_loss -= r.y as f64 * q.ln() + (r.copies - r.y) as f64 * (1.0 - q).ln();
            s.copies += r.copies as f64;
            s.hand_ll += r.y as f64 * q.ln();
            ranked.push((z, r.copies, r.y));
        }
        // top k copies: rows by score, ties broken by an even share
        ranked.sort_by(|a, b| b.0.partial_cmp(&a.0).unwrap());
        let mut left = p.k as f64;
        let mut hit = 0.0;
        let mut i = 0;
        while left > 0.0 && i < ranked.len() {
            let mut j = i;
            let (mut c, mut y) = (0.0, 0.0);
            while j < ranked.len() && (ranked[j].0 - ranked[i].0).abs() < 1e-9 {
                c += ranked[j].1 as f64;
                y += ranked[j].2 as f64;
                j += 1;
            }
            let take = left.min(c);
            hit += y * take / c;
            left -= take;
            i = j;
        }
        s.topk += hit / p.k as f64;
        s.positions += 1;
    }
    s.log_loss /= s.copies.max(1.0);
    s.topk /= s.positions.max(1) as f64;
    s.hand_ll /= s.positions.max(1) as f64;
    s
}

pub struct TrainOpts {
    pub epochs: usize,
    pub lr: f64,
    pub l2_card: f64,
    pub batch: usize,
    pub cards: bool,
    /// hidden units (0: logistic regression)
    pub hidden: usize,
}

/// Adam state for a flat parameter vector.
struct Adam {
    m: Vec<f64>,
    v: Vec<f64>,
}

impl Adam {
    fn new(n: usize) -> Self {
        Adam { m: vec![0.0; n], v: vec![0.0; n] }
    }
    fn step(&mut self, p: &mut [f64], g: &[f64], lr: f64, t: i32) {
        let (b1, b2, eps) = (0.9f64, 0.999f64, 1e-8);
        let (c1, c2) = (1.0 - b1.powi(t), 1.0 - b2.powi(t));
        for i in 0..p.len() {
            self.m[i] = b1 * self.m[i] + (1.0 - b1) * g[i];
            self.v[i] = b2 * self.v[i] + (1.0 - b2) * g[i] * g[i];
            p[i] -= lr * (self.m[i] / c1) / ((self.v[i] / c2).sqrt() + eps);
        }
    }
}

/// Fit the model on `train` (Adam on the per-copy log loss); returns it with the best validation epoch.
/// Parameters, flat: w (N_DENSE), then per hidden unit j: h[j] (N_DENSE), hb[j], v[j].
pub fn train(train: &[&Pos], valid: &[&Pos], o: &TrainOpts, log: &mut dyn FnMut(String)) -> HandModel {
    let nh = o.hidden;
    let stride = N_DENSE + 2;
    let np = N_DENSE + nh * stride;
    let mut p = vec![0f64; np];
    let mut rng = crate::rng::PyRandom::new(17);
    for j in 0..nh {
        for i in 0..N_DENSE {
            p[N_DENSE + j * stride + i] = (rng.random() - 0.5) * 0.6;
        }
        p[N_DENSE + j * stride + N_DENSE] = 0.1;
        p[N_DENSE + j * stride + N_DENSE + 1] = (rng.random() - 0.5) * 0.2;
    }
    let mut adam = Adam::new(np);
    let mut card: HashMap<String, [f64; N_CARD]> = HashMap::new();
    let mut mc: HashMap<String, ([f64; N_CARD], [f64; N_CARD])> = HashMap::new();
    let (b1, b2, eps) = (0.9, 0.999, 1e-8);
    let mut step = 0i32;
    let mut order: Vec<usize> = (0..train.len()).collect();
    let mut best: Option<(f64, HandModel)> = None;
    let build = |p: &[f64], card: &HashMap<String, [f64; N_CARD]>| -> HandModel {
        let f = |x: &[f64]| -> Vec<f32> { x.iter().map(|&y| y as f32).collect() };
        let mut m = HandModel {
            names: DENSE.iter().map(|s| s.to_string()).collect(),
            w: f(&p[..N_DENSE]),
            h: (0..nh).map(|j| f(&p[N_DENSE + j * stride..N_DENSE + j * stride + N_DENSE])).collect(),
            hb: (0..nh).map(|j| p[N_DENSE + j * stride + N_DENSE] as f32).collect(),
            v: (0..nh).map(|j| p[N_DENSE + j * stride + N_DENSE + 1] as f32).collect(),
            cards: card.iter().map(|(k, v)| (k.clone(), v.iter().map(|&x| x as f32).collect())).collect(),
            ..Default::default()
        };
        m.index();
        m
    };
    let mut hz = vec![0f64; nh];
    for ep in 0..o.epochs {
        rng.shuffle(&mut order);
        for chunk in order.chunks(o.batch) {
            let mut gp = vec![0f64; np];
            let mut gc: HashMap<String, [f64; N_CARD]> = HashMap::new();
            let mut cnt = 0.0;
            for &pi in chunk {
                let ps = train[pi];
                let base = super::logit(ps.k as f64 / ps.n as f64);
                for r in &ps.rows {
                    let x: [f64; N_DENSE] = std::array::from_fn(|i| r.x[i] as f64);
                    let mut z = base;
                    for i in 0..N_DENSE {
                        z += p[i] * x[i];
                    }
                    for j in 0..nh {
                        let o0 = N_DENSE + j * stride;
                        let mut a = p[o0 + N_DENSE];
                        for i in 0..N_DENSE {
                            a += p[o0 + i] * x[i];
                        }
                        hz[j] = a;
                        if a > 0.0 {
                            z += p[o0 + N_DENSE + 1] * a;
                        }
                    }
                    let cw = card.get(&r.id).copied().unwrap_or([0.0; N_CARD]);
                    if o.cards {
                        for j in 0..N_CARD {
                            z += cw[j] * r.c[j] as f64;
                        }
                    }
                    let q = sigmoid(z);
                    let d = r.copies as f64 * q - r.y as f64;
                    for i in 0..N_DENSE {
                        gp[i] += d * x[i];
                    }
                    for j in 0..nh {
                        if hz[j] > 0.0 {
                            let o0 = N_DENSE + j * stride;
                            let vj = p[o0 + N_DENSE + 1];
                            gp[o0 + N_DENSE + 1] += d * hz[j];
                            let dh = d * vj;
                            gp[o0 + N_DENSE] += dh;
                            for i in 0..N_DENSE {
                                gp[o0 + i] += dh * x[i];
                            }
                        }
                    }
                    if o.cards {
                        let e = gc.entry(r.id.clone()).or_insert([0.0; N_CARD]);
                        for j in 0..N_CARD {
                            e[j] += d * r.c[j] as f64;
                        }
                    }
                    cnt += r.copies as f64;
                }
            }
            step += 1;
            for g in gp.iter_mut() {
                *g /= cnt;
            }
            adam.step(&mut p, &gp, o.lr, step);
            let (c1, c2) = (1.0 - b1f(b1, step), 1.0 - b1f(b2, step));
            for (id, g) in gc {
                let cw = card.entry(id.clone()).or_insert([0.0; N_CARD]);
                let st = mc.entry(id).or_insert(([0.0; N_CARD], [0.0; N_CARD]));
                for j in 0..N_CARD {
                    let gj = g[j] / cnt + o.l2_card * cw[j];
                    st.0[j] = b1 * st.0[j] + (1.0 - b1) * gj;
                    st.1[j] = b2 * st.1[j] + (1.0 - b2) * gj * gj;
                    cw[j] -= o.lr * (st.0[j] / c1) / ((st.1[j] / c2).sqrt() + eps);
                }
            }
        }
        let m = build(&p, &card);
        let v = score_with(valid, &|r| score_row(&m, r));
        log(format!("epoch {}: validation log loss {:.5}, top-k {:.4}", ep + 1, v.log_loss, v.topk));
        if best.as_ref().map_or(true, |b| v.log_loss < b.0) {
            best = Some((v.log_loss, m));
        }
    }
    best.unwrap().1
}

fn b1f(b: f64, t: i32) -> f64 {
    b.powi(t)
}

/// A stored row scored by a model (card weights looked up by id).
pub fn score_row(m: &HandModel, r: &PRow) -> f64 {
    let mut s = m.dense(&r.x) as f64;
    if let Some(cw) = m.cards.get(&r.id) {
        s += cw.iter().zip(r.c.iter()).map(|(a, b)| (*a as f64) * (*b as f64)).sum::<f64>();
    }
    s
}

// ------------------------------------------------------------------------------------------------ replays

/// The guess positions of one duels.ink replay: at the first decision of each of the non-owner's turns, the
/// non-owner guesses the replay owner's hand (which the replay shows). The owner's public history (inked cards,
/// unspent ink per turn, skipped inks) is rebuilt from the decisions. Needs the owner's deck order in the replay.
pub fn replay_positions(path: &std::path::Path, history: Option<&serde_json::Value>) -> Result<Vec<Pos>, String> {
    use crate::replay::check::{apply_history, build_replay_game};
    use crate::replay::registry as reg;
    let (mut rec, mut ds) = build_replay_game(path, false)?;
    if let Some(h) = history {
        apply_history(&mut rec, h);
    }
    let gid_s = rec["game_id"].as_str().map(|s| s.to_string()).unwrap_or_else(|| rec["game_id"].to_string());
    let gid = crate::learn::data::hash64(&gid_s);
    ds.sort_by_key(|d| d["i"].as_i64().unwrap_or(0));
    let mut out = vec![];
    // owner's history
    let mut ink_log: Vec<(i32, u16, usize)> = vec![];
    let mut stats: Vec<(i32, i32, i32, i32)> = vec![];
    let (mut missed, mut skipped) = (0, false);
    let mut owner_turn: Option<(i64, bool, usize)> = None; // (turn, inked, owner turns so far)
    let mut owner_turns = 0usize;
    let mut last_turn = -1i64;
    for d in ds.iter() {
        let s = &d["state"];
        let Some(me) = s.get("me").and_then(|v| v.as_i64()) else { continue };
        let turn = d["turn"].as_i64().unwrap_or(-1);
        let seat = d["seat"].as_i64().unwrap_or(-1);
        let a = &d["action"];
        let kind = a["kind"].as_str().unwrap_or("");
        if seat == me && turn >= 0 {
            match owner_turn {
                Some((t, _, _)) if t == turn => {}
                _ => {
                    owner_turns += 1;
                    owner_turn = Some((turn, false, owner_turns));
                }
            }
            if kind == "ink" {
                if let Some(cid) = a["cards"].get(0).and_then(|c| c.as_str()) {
                    if let Some(def) = reg::get(&reg::canon(cid)) {
                        ink_log.push((turn as i32, def.idx, 0));
                    }
                }
                if let Some(t) = owner_turn.as_mut() {
                    t.1 = true;
                }
            }
            continue;
        }
        if seat != 1 - me || turn == last_turn {
            continue;
        }
        last_turn = turn;
        let players = s.get("players").and_then(|p| p.as_array());
        let Some(players) = players else { continue };
        let Some(ps) = players.get(me as usize) else { continue };
        // close the owner's last turn: their ready ink now is what they left unspent
        if let Some((_, inked, n)) = owner_turn.take() {
            let hand_n = ps.get("hand").and_then(|h| h.as_array()).map_or(0, |h| h.len());
            if !inked && n <= 6 {
                missed += 1;
            }
            skipped = !inked && hand_n > 0;
            let unspent = ps.get("ink_ready").and_then(|v| v.as_i64()).unwrap_or(0) as i32;
            stats.push((0, 0, 0, unspent));
        }
        if !crate::replay::py::truthy(ps.get("deck")) || !crate::replay::py::truthy(ps.get("hand")) {
            continue;
        }
        let built = std::panic::catch_unwind(std::panic::AssertUnwindSafe(|| {
            crate::replay::advisor::build_game(s, [crate::bot::greedy::quick(), crate::bot::greedy::quick()], 1)
        }));
        let Ok(Ok(b)) = built else { continue };
        let mut g = b.game;
        let o = me as u8;
        {
            let pl = &mut g.players[o as usize];
            pl.ink_log = ink_log.clone();
            pl.turn_stats = stats.clone();
            pl.missed_ink = missed;
            pl.skipped_ink_last = skipped;
            pl.mulligan_n = -1;
        }
        if let Some(pos) = label(&g, 1 - o, gid, 1) {
            out.push(pos);
        }
    }
    Ok(out)
}

/// Every replay under `dir` (shard K/M: every M-th file from the K-th): positions, files read, files failed.
pub fn replay_dir(
    dir: &std::path::Path,
    history: Option<&HashMap<String, serde_json::Value>>,
    shard: Option<(usize, usize)>,
) -> (Vec<Pos>, usize, usize) {
    let mut paths = vec![];
    crate::replay::check::walk(dir, &mut |p| {
        let n = p.file_name().map(|n| n.to_string_lossy().to_string()).unwrap_or_default();
        // _p3.._p9 files are other games of a Bo3 seen from a third seat: skipped, as bin/replays does
        let two = n
            .strip_suffix(".replay.gz")
            .map(|s| s.rsplit_once("_p").map_or(true, |(_, d)| !(d.len() == 1 && ('3'..='9').contains(&d.chars().next().unwrap()))));
        if two == Some(true) {
            paths.push(p.to_path_buf());
        }
    });
    paths.sort();
    let mut out = vec![];
    let (mut files, mut bad) = (0, 0);
    for (i, p) in paths.iter().enumerate() {
        if let Some((k, m)) = shard {
            if i % m != k {
                continue;
            }
        }
        files += 1;
        let name = p.file_name().unwrap().to_string_lossy().to_string();
        let h = history.and_then(|h| crate::replay::check::history_for(h, &name));
        match std::panic::catch_unwind(std::panic::AssertUnwindSafe(|| replay_positions(p, h))) {
            Ok(Ok(ps)) => out.extend(ps),
            _ => bad += 1,
        }
    }
    (out, files, bad)
}

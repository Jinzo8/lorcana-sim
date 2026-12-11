//! Training positions for the v5 policy model, from duels.ink replays (tools/human_policy2.py's featurize and
//! with_partial_hands, natively).
//!
//! A position is a main-phase, non-ink decision whose mover's hand we know (the replay owner's moves), or, with
//! the hand rebuilt from what the mover plays later that turn, a decision of the other player ("partial").
//! It is kept when it rebuilds in the sim with the human's move legal and at least two different moves.
//! Each position stores the model's inputs, which legal moves match the human's move, and on the same
//! position the v4 model's and the greedy pick's verdicts, so every model is scored on the same positions.
//!
//! Split by game id as tools/human_policy.py: md5 < 10% held out (test), < 20% validation, else training.

use std::collections::HashMap;
use std::io::{Read, Write};
use std::panic::{catch_unwind, AssertUnwindSafe};
use std::path::Path;

use md5::{Digest, Md5};
use serde_json::{json, Map, Value};

use super::policy::{move_inputs, observe, Ctx, MoveIn};
use crate::bot::greedy::{quick, Greedy};
use crate::bot::human::human_logp;
use crate::bot::nets::{KINDS, N_PHI};
use crate::game::{Action, Game};
use crate::replay::advisor::build_game;
use crate::replay::check::{apply_history, build_replay_game};
use crate::replay::registry::hg_canon;

/// tools/human_policy.held_out: md5(game id)[:8] as a fraction of 0xFFFFFFFF, below frac.
pub fn hash_frac(gid: &str) -> f64 {
    let h = Md5::digest(gid.as_bytes());
    let x = u32::from_be_bytes([h[0], h[1], h[2], h[3]]);
    x as f64 / 0xFFFF_FFFFu32 as f64
}

/// 2 = held out (test), 1 = validation, 0 = training
pub fn split_of(gid: &str) -> u8 {
    let f = hash_frac(gid);
    if f < 0.1 {
        2
    } else if f < 0.2 {
        1
    } else {
        0
    }
}

pub fn hash64(s: &str) -> u64 {
    let h = Md5::digest(s.as_bytes());
    u64::from_le_bytes(h[..8].try_into().unwrap())
}

pub const F_PARTIAL: u8 = 1;
pub const F_S14: u8 = 2;
/// (bot games, bin/fastsim --log) the mover went on to win the game
pub const F_WON: u8 = 8;
/// from the overlay's live logs (spectated or own games, tools/human_games.py decisions), not a replay
pub const F_LIVE: u8 = 16;

/// One training position.
pub struct RawPos {
    pub gid: u64,
    pub file: u64,
    pub seat: u8,
    pub flags: u8,
    pub split: u8,
    pub turn: u16,
    /// observation dense + context
    pub dense: Vec<f32>,
    pub cards: Vec<(u8, &'static str)>,
    pub moves: Vec<MoveIn>,
    /// moves that do what the human did
    pub target: Vec<bool>,
    /// v4's pick, the best rank v4 gives a target move (0 = top), and log P_v4(target set)
    pub v4_top: u16,
    pub v4_rank: u16,
    pub v4_lp: f32,
    /// the greedy pick (largest one-step gain)
    pub greedy_top: u16,
}

// ------------------------------------------------------------------ ai_agreement.py keys
fn group(kind: &str) -> &str {
    match kind {
        "shift" | "sing" => "play",
        "gen_ability" => "ability",
        k => k,
    }
}

type Key = (String, Option<String>, Option<String>);

/// ai_agreement.human_key
fn human_key(a: &Value) -> Option<Key> {
    let kind = group(a["kind"].as_str().unwrap_or(""));
    if kind == "end" {
        return Some(("end".into(), None, None));
    }
    let cards: Vec<Option<String>> = a
        .get("cards")
        .and_then(|v| v.as_array())
        .map(|v| v.iter().map(|c| c.as_str().filter(|s| !s.is_empty()).map(hg_canon)).collect())
        .unwrap_or_default();
    let first = cards.first().cloned().flatten()?;
    let two = kind == "challenge" || kind == "move";
    let second = if two { cards.get(1).cloned().flatten() } else { None };
    if two && second.is_none() {
        return None;
    }
    Some((kind.into(), Some(first), second))
}

/// ai_agreement.sim_key
fn sim_key(g: &Game, a: &Action) -> Key {
    let kind = group(a.kind());
    if kind == "end" {
        return ("end".into(), None, None);
    }
    let first = crate::bot::nets::act_card(a).map(|u| hg_canon(g.c(u).d.id));
    let second = match a {
        Action::Challenge(_, t) | Action::Move(_, t) => Some(hg_canon(g.c(*t).d.id)),
        _ => None,
    };
    (kind.into(), first, second)
}

fn hand_known(state: &Value, seat: usize) -> bool {
    match state.get("players").and_then(|p| p.get(seat)).and_then(|p| p.get("hand")) {
        Some(Value::Array(h)) => h.iter().all(|x| match x {
            Value::String(s) => !s.is_empty(),
            Value::Object(o) => o.get("id").map_or(false, |v| v.as_str().map_or(!v.is_null(), |s| !s.is_empty())),
            _ => false,
        }),
        _ => false,
    }
}

const SKIP_KINDS: [&str; 3] = ["mulligan", "boost", "choose_starting_player"];

/// ai_agreement.usable (+ not an ink move)
fn usable(d: &Value) -> bool {
    let a = &d["action"];
    let s = &d["state"];
    let kind = a["kind"].as_str().unwrap_or("");
    let seat = d["seat"].as_i64();
    if SKIP_KINDS.contains(&kind) || kind == "ink" || !matches!(seat, Some(0) | Some(1)) {
        return false;
    }
    let seat = seat.unwrap();
    if !matches!(s.get("phase"), None | Some(Value::Null)) && s["phase"] != "main" {
        return false;
    }
    if crate::replay::py::truthy(s.get("prompt")) {
        return false;
    }
    let active = s.get("active").and_then(|v| v.as_i64());
    if !(active.is_none() || active == Some(seat)) || s.get("me").and_then(|v| v.as_i64()) != Some(seat) {
        return false;
    }
    hand_known(s, seat as usize) && human_key(a).is_some()
}

fn from_hand(a: &Value) -> bool {
    let k = a["kind"].as_str().unwrap_or("");
    ["ink", "play", "shift", "sing"].contains(&k)
        && match a.get("detail").and_then(|d| d.get("from")) {
            None | Some(Value::Null) => true,
            Some(v) => v == "hand",
        }
}

/// human_policy2.with_partial_hands for decision j of a game (sorted by "i"): the state with the mover's hand
/// rebuilt from the cards they play, shift, sing or ink later that turn, or None when the hand is known.
fn partial_state(ds: &[Value], j: usize) -> Option<Value> {
    let d = &ds[j];
    let s = d.get("state")?;
    let seat = d["seat"].as_i64().filter(|&x| x == 0 || x == 1)? as usize;
    let players = s.get("players")?.as_array()?;
    if players.is_empty() || hand_known(s, seat) {
        return None;
    }
    if let Some(a) = s.get("active").filter(|v| !v.is_null()) {
        if a.as_i64() != Some(seat as i64) {
            return None;
        }
    }
    let mut hand: Vec<Value> = vec![];
    let mut seen: Vec<Value> = vec![];
    for e in ds[j..].iter() {
        if e.get("turn") != d.get("turn") {
            break;
        }
        let a = &e["action"];
        let c0 = a.get("cards").and_then(|c| c.get(0)).filter(|c| c.as_str().map_or(false, |s| !s.is_empty()));
        if e["seat"].as_i64() != Some(seat as i64) || !from_hand(a) || c0.is_none() {
            continue;
        }
        let c0 = c0.unwrap().clone();
        let r = a.get("refs").and_then(|r| r.get(0)).filter(|r| crate::replay::py::truthy(Some(r))).cloned();
        let key = match &r {
            Some(r) => r.clone(),
            None => json!([c0, hand.len()]),
        };
        if seen.contains(&key) {
            continue;
        }
        seen.push(key);
        hand.push(match r {
            Some(r) => json!({"id": c0, "ref": r}),
            None => c0,
        });
    }
    let mut st: Map<String, Value> = s.as_object()?.clone();
    st.insert("me".into(), json!(seat));
    let mut pls: Vec<Value> = players.clone();
    let n = hand.len();
    pls[seat]["hand"] = Value::Array(hand);
    pls[seat]["hand_count"] = json!(n);
    st.insert("players".into(), Value::Array(pls));
    let mut d2 = d.clone();
    d2["state"] = Value::Object(st);
    Some(d2)
}

fn argmax(v: &[f64]) -> usize {
    let mut b = 0;
    for i in 1..v.len() {
        if v[i] > v[b] {
            b = i;
        }
    }
    b
}

/// One position from a usable decision, or None (doesn't rebuild, human move not legal, < 2 distinct moves).
fn featurize(d: &Value, ctx: Ctx, gr: &Greedy) -> Option<(Vec<f32>, Vec<(u8, &'static str)>, Vec<MoveIn>, Vec<bool>, [f32; 4], u16)> {
    let hk = human_key(&d["action"])?;
    let seat = d["seat"].as_i64()? as u8;
    let built = build_game(&d["state"], [quick(), quick()], 1).ok()?;
    let mut g = built.game;
    g.state_check().ok()?;
    if g.ended {
        return None;
    }
    let acts: Vec<Action> = g.legal_actions().into_iter().filter(|a| !matches!(a, Action::Ink(_))).collect();
    let keys: Vec<Key> = acts.iter().map(|a| sim_key(&g, a)).collect();
    let target: Vec<bool> = keys.iter().map(|k| *k == hk).collect();
    if !target.iter().any(|&t| t) {
        return None;
    }
    let mut uniq = keys.clone();
    uniq.sort();
    uniq.dedup();
    if uniq.len() < 2 {
        return None;
    }
    let gains = super::policy::gains(gr, &g, seat, &acts);
    let lp = human_logp(gr, &g, seat, &acts, Some(&gains));
    let v4_top = argmax(&lp);
    let mut order: Vec<usize> = (0..acts.len()).collect();
    order.sort_by(|&i, &j| lp[j].partial_cmp(&lp[i]).unwrap());
    let v4_rank = order.iter().position(|&i| target[i]).unwrap();
    let m = lp.iter().zip(&target).filter(|(_, &t)| t).map(|(x, _)| *x).fold(f64::NEG_INFINITY, f64::max);
    let v4_lp = m + lp.iter().zip(&target).filter(|(_, &t)| t).map(|(x, _)| (x - m).exp()).sum::<f64>().ln();
    let greedy_top = argmax(&gains);
    let obs = observe(&g, seat);
    let mut dense = obs.dense;
    ctx.push(&mut dense);
    let moves = move_inputs(&g, seat, &acts, Some(&gains));
    Some((dense, obs.cards, moves, target, [v4_top as f32, v4_rank as f32, v4_lp as f32, 0.0], greedy_top as u16))
}

/// Every training position of one replay file.
pub fn extract_file(path: &Path, history: Option<&Value>) -> Result<Vec<RawPos>, String> {
    let (mut rec, mut ds) = build_replay_game(path, false)?;
    if let Some(h) = history {
        apply_history(&mut rec, h);
    }
    let gid_s = rec["game_id"].as_str().map(|s| s.to_string()).unwrap_or_else(|| rec["game_id"].to_string());
    let s14 = rec.get("queue").and_then(|q| q.as_str()).map_or(false, |q| q.to_uppercase().starts_with("S14"));
    let split = split_of(&gid_s);
    let file = hash64(&path.file_name().unwrap().to_string_lossy());
    ds.sort_by_key(|d| d["i"].as_i64().unwrap_or(0));
    Ok(extract_decisions(&gid_s, s14, split, file, 0, &ds))
}

/// Every training position of one game's decisions (sorted by "i"), as tools/human_games.py writes them to
/// decisions.jsonl. extract_file does this for a replay; bin/policy_data --decisions for the overlay's live logs
/// (flags |= F_LIVE there). `split` as split_of, or 2 to hold the game out.
pub fn extract_decisions(gid_s: &str, s14: bool, split: u8, file: u64, flags: u8, ds: &[Value]) -> Vec<RawPos> {
    let gid = hash64(gid_s);
    let gr = Greedy::default();
    let mut out = vec![];
    let mut ctx: HashMap<(i64, i64), Ctx> = HashMap::new();
    for j in 0..ds.len() {
        let d = &ds[j];
        let turn = d["turn"].as_i64().unwrap_or(-1);
        let seat = d["seat"].as_i64().unwrap_or(-1);
        let kind = d["action"]["kind"].as_str().unwrap_or("").to_string();
        let c = ctx.get(&(turn, seat)).copied().unwrap_or_default();
        let (dd, partial) = if usable(d) {
            (Some(d.clone()), false)
        } else {
            match partial_state(ds, j) {
                Some(d2) if usable(&d2) => (Some(d2), true),
                _ => (None, false),
            }
        };
        if let Some(dd) = dd {
            let r = catch_unwind(AssertUnwindSafe(|| featurize(&dd, c, &gr))).ok().flatten();
            if let Some((dense, cards, moves, target, v4, greedy_top)) = r {
                out.push(RawPos {
                    gid,
                    file,
                    seat: seat as u8,
                    flags: (partial as u8 * F_PARTIAL) | (s14 as u8 * F_S14) | flags,
                    split,
                    turn: turn.max(0) as u16,
                    dense,
                    cards,
                    moves,
                    target,
                    v4_top: v4[0] as u16,
                    v4_rank: v4[1] as u16,
                    v4_lp: v4[2],
                    greedy_top,
                });
            }
        }
        if let Some(k) = KINDS.iter().position(|k| *k == kind) {
            let e = ctx.entry((turn, seat)).or_default();
            e.prev = Some(k);
            e.n += 1;
        } else if ["shift", "sing", "gen_ability", "boost", "move"].contains(&kind.as_str()) {
            let e = ctx.entry((turn, seat)).or_default();
            e.prev = Some(action_kind_name(&kind));
            e.n += 1;
        }
    }
    out
}

fn action_kind_name(k: &str) -> usize {
    KINDS.iter().position(|x| *x == k).unwrap_or(11)
}

// ------------------------------------------------------------------ shard files
const MAGIC: &[u8; 4] = b"LPD1";

struct W<T: Write>(T);
impl<T: Write> W<T> {
    fn u8(&mut self, x: u8) {
        self.0.write_all(&[x]).unwrap();
    }
    fn u16(&mut self, x: u16) {
        self.0.write_all(&x.to_le_bytes()).unwrap();
    }
    fn u32(&mut self, x: u32) {
        self.0.write_all(&x.to_le_bytes()).unwrap();
    }
    fn u64(&mut self, x: u64) {
        self.0.write_all(&x.to_le_bytes()).unwrap();
    }
    fn f32(&mut self, x: f32) {
        self.0.write_all(&x.to_le_bytes()).unwrap();
    }
}

/// Writes positions to a shard file (gzip).
pub fn write_shard(path: &Path, pos: &[RawPos]) {
    let mut strings: Vec<&'static str> = vec![];
    let mut sidx: HashMap<&'static str, u32> = HashMap::new();
    let mut id = |s: &'static str| -> u32 {
        *sidx.entry(s).or_insert_with(|| {
            strings.push(s);
            strings.len() as u32 - 1
        })
    };
    // assign ids first
    let mut body: Vec<u8> = vec![];
    {
        let mut w = W(&mut body);
        w.u32(pos.len() as u32);
        for p in pos {
            w.u64(p.gid);
            w.u64(p.file);
            w.u8(p.seat);
            w.u8(p.flags);
            w.u8(p.split);
            w.u16(p.turn);
            w.u16(p.moves.len() as u16);
            w.u16(p.v4_top);
            w.u16(p.v4_rank);
            w.f32(p.v4_lp);
            w.u16(p.greedy_top);
            w.u16(p.dense.len() as u16);
            for &x in &p.dense {
                w.f32(x);
            }
            w.u16(p.cards.len() as u16);
            for &(z, c) in &p.cards {
                w.u8(z);
                w.u32(id(c));
            }
            for (m, &t) in p.moves.iter().zip(&p.target) {
                w.u8(m.kind | if t { 0x80 } else { 0 });
                w.u32(m.card.map_or(u32::MAX, |c| id(c)));
                w.u32(m.target.map_or(u32::MAX, |c| id(c)));
                for &x in &m.phi {
                    w.f32(x);
                }
            }
        }
    }
    let f = std::fs::File::create(path).expect("create shard");
    let mut w = W(flate2::write::GzEncoder::new(std::io::BufWriter::new(f), flate2::Compression::fast()));
    w.0.write_all(MAGIC).unwrap();
    w.u32(N_PHI as u32);
    w.u32(strings.len() as u32);
    for s in &strings {
        w.u16(s.len() as u16);
        w.0.write_all(s.as_bytes()).unwrap();
    }
    w.0.write_all(&body).unwrap();
    w.0.finish().unwrap();
}

/// All positions of a set of shards, flattened for training.
#[derive(Default)]
pub struct Data {
    pub nd: usize,
    pub vocab_counts: HashMap<String, u64>,
    pub pos: Vec<Pos>,
    pub dense: Vec<f32>,
    /// (zone, card string index into `strings`)
    pub cards: Vec<(u8, u32)>,
    /// (kind | 0x80 if a target, card string, target string), u32::MAX = none
    pub moves: Vec<(u8, u32, u32)>,
    pub phi: Vec<f32>,
    pub strings: Vec<String>,
}

#[derive(Clone, Debug)]
pub struct Pos {
    pub gid: u64,
    pub file: u64,
    pub seat: u8,
    pub flags: u8,
    pub split: u8,
    pub turn: u16,
    pub v4_top: u16,
    pub v4_rank: u16,
    pub v4_lp: f32,
    pub greedy_top: u16,
    pub dense: usize,
    pub cards: (usize, usize),
    pub moves: (usize, usize),
}

struct R<'a>(&'a [u8], usize);
impl<'a> R<'a> {
    fn take(&mut self, n: usize) -> &'a [u8] {
        let s = &self.0[self.1..self.1 + n];
        self.1 += n;
        s
    }
    fn u8(&mut self) -> u8 {
        self.take(1)[0]
    }
    fn u16(&mut self) -> u16 {
        u16::from_le_bytes(self.take(2).try_into().unwrap())
    }
    fn u32(&mut self) -> u32 {
        u32::from_le_bytes(self.take(4).try_into().unwrap())
    }
    fn u64(&mut self) -> u64 {
        u64::from_le_bytes(self.take(8).try_into().unwrap())
    }
    fn f32(&mut self) -> f32 {
        f32::from_le_bytes(self.take(4).try_into().unwrap())
    }
}

impl Data {
    /// Appends one shard file.
    pub fn load_shard(&mut self, path: &Path) {
        let mut buf = vec![];
        flate2::read::GzDecoder::new(std::fs::File::open(path).expect("open shard")).read_to_end(&mut buf).expect("read shard");
        let mut r = R(&buf, 0);
        assert_eq!(r.take(4), MAGIC, "not a policy data shard: {}", path.display());
        assert_eq!(r.u32() as usize, N_PHI, "shard has another move feature count");
        let ns = r.u32() as usize;
        let mut local: Vec<u32> = Vec::with_capacity(ns);
        let mut gidx: HashMap<String, u32> = self.strings.iter().enumerate().map(|(i, s)| (s.clone(), i as u32)).collect();
        for _ in 0..ns {
            let n = r.u16() as usize;
            let s = String::from_utf8(r.take(n).to_vec()).unwrap();
            let i = *gidx.entry(s.clone()).or_insert_with(|| {
                self.strings.push(s);
                self.strings.len() as u32 - 1
            });
            local.push(i);
        }
        let map = |x: u32| if x == u32::MAX { u32::MAX } else { local[x as usize] };
        let n = r.u32() as usize;
        for _ in 0..n {
            let gid = r.u64();
            let file = r.u64();
            let seat = r.u8();
            let flags = r.u8();
            let split = r.u8();
            let turn = r.u16();
            let nm = r.u16() as usize;
            let v4_top = r.u16();
            let v4_rank = r.u16();
            let v4_lp = r.f32();
            let greedy_top = r.u16();
            let nd = r.u16() as usize;
            if self.nd == 0 {
                self.nd = nd;
            }
            assert_eq!(nd, self.nd, "shards differ in position feature count");
            let dense = self.dense.len();
            for _ in 0..nd {
                let x = r.f32();
                self.dense.push(x);
            }
            let nc = r.u16() as usize;
            let c0 = self.cards.len();
            for _ in 0..nc {
                let z = r.u8();
                let c = map(r.u32());
                self.cards.push((z, c));
            }
            let m0 = self.moves.len();
            for _ in 0..nm {
                let k = r.u8();
                let c = map(r.u32());
                let t = map(r.u32());
                self.moves.push((k, c, t));
                for _ in 0..N_PHI {
                    let x = r.f32();
                    self.phi.push(x);
                }
            }
            self.pos.push(Pos {
                gid,
                file,
                seat,
                flags,
                split,
                turn,
                v4_top,
                v4_rank,
                v4_lp,
                greedy_top,
                dense,
                cards: (c0, c0 + nc),
                moves: (m0, m0 + nm),
            });
        }
    }

    /// Keeps one view of each game: per (game, seat), the positions of the first file where that seat's hand
    /// is known, else the first file's rebuilt-hand positions. Returns how many positions were dropped.
    pub fn dedup_views(&mut self) -> usize {
        let mut best: HashMap<(u64, u8), (bool, u64)> = HashMap::new();
        for p in &self.pos {
            let full = p.flags & F_PARTIAL == 0;
            let e = best.entry((p.gid, p.seat)).or_insert((full, p.file));
            if (full && !e.0) || (full == e.0 && p.file < e.1) {
                *e = (full, p.file);
            }
        }
        let before = self.pos.len();
        self.pos.retain(|p| best[&(p.gid, p.seat)] == (p.flags & F_PARTIAL == 0, p.file));
        before - self.pos.len()
    }
}

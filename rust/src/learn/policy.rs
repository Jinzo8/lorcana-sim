//! The v5 human move model: which legal move would a real player pick here?
//!
//! Trained on every duels.ink replay (bin/policy_data + bin/policy_train), it replaces v4 (lorcana/humannet.py,
//! `bot::nets::HumanNet`) in the `-v5` bots and gives the search its move ordering. Compared with v4 it adds
//!
//! - a learned card embedding, used both for the move's own cards and, pooled per zone, for the whole visible
//!   position (my hand, both boards ready / exerted, both discards, my inkwell, the opponent's revealed ink and
//!   known hand cards), so it can learn which cards people play into which boards;
//! - a position network whose output conditions every move score;
//! - the turn's context: what kind of move the player made just before (ink, play, quest, ...) and how many moves
//!   they have made this turn, so it learns the order people do things in (ink, then play, then quest, ...);
//! - a per-card, per-move-kind bias (how keen players are to play / quest with / challenge with each card).
//!
//! Everything it reads is visible to the mover: no opponent hand (beyond cards revealed to us), no deck order.
//! The move features (`nets::move_features`) and the one-step greedy gain are v4's.
//!
//! Score of a move = w3 . relu(W2h h + W2m m + b2) + wl . m + B[kind, card], with
//! h = relu(W1 [position dense, context, pooled zone embeddings] + b1) and m = [move features, kind, card
//! embedding, target embedding]. Softmax over the legal non-ink moves.

use std::collections::HashMap;
use std::sync::OnceLock;

use serde_json::{json, Value};

use super::train::Dims;
use crate::bot::eval::evaluate;
use crate::bot::greedy::Greedy;
use crate::bot::nets::{self, act_card, action_kind, KINDS, N_PHI};
use crate::game::{Action, Game};
use crate::state::{intern, Uid};

pub const N_KINDS: usize = KINDS.len();
/// context: previous move kind this turn (none + the 12 kinds) and moves made this turn / 5
pub const N_CTX: usize = N_KINDS + 2;
pub const ZONE_NAMES: [&str; 10] = [
    "my_hand",
    "my_play_ready",
    "my_play_exerted",
    "opp_play_ready",
    "opp_play_exerted",
    "my_discard",
    "opp_discard",
    "my_ink",
    "opp_revealed_ink",
    "opp_known_hand",
];
pub const N_ZONES: usize = ZONE_NAMES.len();

/// What the mover can see: dense numbers and (zone, card id) pairs.
pub struct Obs {
    pub dense: Vec<f32>,
    pub cards: Vec<(u8, &'static str)>,
}

/// The card id the model knows a card by (reprints and aliases folded together).
pub fn card_key(g: &Game, u: Uid) -> &'static str {
    let id = g.c(u).d.id;
    let c = crate::replay::registry::hg_canon(id);
    if c == id {
        id
    } else {
        intern(&c)
    }
}

/// The position as player p sees it. Never reads the opponent's hidden hand or either deck's order.
pub fn observe(g: &Game, p: u8) -> Obs {
    let dense: Vec<f32> = nets::dense(g, p).into_iter().map(|x| x as f32).collect();
    let (me, op) = (g.pl(p), g.pl(1 - p));
    let mut cards = vec![];
    for &u in me.hand.iter() {
        cards.push((0, card_key(g, u)));
    }
    for (base, pl) in [(1u8, me), (3u8, op)] {
        for &u in pl.play.iter() {
            cards.push((base + g.c(u).exerted as u8, card_key(g, u)));
        }
    }
    for &u in me.discard.iter() {
        cards.push((5, card_key(g, u)));
    }
    for &u in op.discard.iter() {
        cards.push((6, card_key(g, u)));
    }
    for &u in me.inkwell.iter() {
        cards.push((7, card_key(g, u)));
    }
    for &u in op.inkwell.iter() {
        if op.revealed_ink.contains(u) {
            cards.push((8, card_key(g, u)));
        }
    }
    for &u in op.hand.iter() {
        if op.known_hand.contains(u) {
            cards.push((9, card_key(g, u)));
        }
    }
    Obs { dense, cards }
}

/// What the mover has done so far this turn.
#[derive(Clone, Copy, Debug, Default, PartialEq)]
pub struct Ctx {
    /// kind index (nets::KINDS) of the mover's previous move this turn, None at the start of the turn
    pub prev: Option<usize>,
    /// moves made this turn (inks included)
    pub n: u32,
}

impl Ctx {
    pub fn push(&self, out: &mut Vec<f32>) {
        for i in 0..=N_KINDS {
            out.push(if self.prev.map_or(0, |k| k + 1) == i { 1.0 } else { 0.0 });
        }
        out.push(self.n.min(15) as f32 / 5.0);
    }
}

/// Tracks a player's Ctx through a game: call `before` with the game at each of the player's moves and `after`
/// with the move made.
#[derive(Clone, Debug, Default)]
pub struct CtxTracker {
    turn: i32,
    ctx: Ctx,
}

impl CtxTracker {
    pub fn get(&mut self, g: &Game) -> Ctx {
        if g.turn != self.turn {
            self.turn = g.turn;
            self.ctx = Ctx::default();
        }
        self.ctx
    }
    pub fn record(&mut self, g: &Game, a: &Action) {
        self.get(g);
        self.ctx.prev = Some(action_kind(a));
        self.ctx.n += 1;
    }
}

/// The other card a move is about: the challenged card, the location moved to, the character shifted onto,
/// the song sung, the ability's target.
pub fn second_card(a: &Action) -> Option<Uid> {
    match a {
        Action::Challenge(_, t) | Action::Move(_, t) | Action::Shift(_, t, _) => Some(*t),
        Action::Sing(_, s) => s.first().copied(),
        Action::Ability(_, _, t) => *t,
        _ => None,
    }
}

/// One legal move as the model sees it.
#[derive(Clone, Debug)]
pub struct MoveIn {
    pub kind: u8,
    pub card: Option<&'static str>,
    pub target: Option<&'static str>,
    pub phi: [f32; N_PHI],
}

/// Inputs for every move in `acts` (v4's move features, with the one-step greedy gains if given).
pub fn move_inputs(g: &Game, p: u8, acts: &[Action], gains: Option<&[f64]>) -> Vec<MoveIn> {
    let phi = nets::move_features(g, p, acts, gains);
    acts.iter()
        .zip(phi)
        .map(|(a, f)| {
            let mut ph = [0f32; N_PHI];
            for i in 0..N_PHI {
                ph[i] = f[i] as f32;
            }
            MoveIn {
                kind: action_kind(a) as u8,
                card: act_card(a).map(|u| card_key(g, u)),
                target: second_card(a).map(|u| card_key(g, u)),
                phi: ph,
            }
        })
        .collect()
}

/// The one-step greedy gain of every move (0 for passing), as HumanPolicy and v4 use it.
pub fn gains(gr: &Greedy, g: &Game, p: u8, acts: &[Action]) -> Vec<f64> {
    let base = evaluate(g, p);
    acts.iter().map(|a| if matches!(a, Action::End) { 0.0 } else { gr.score_action(g, p, a) - base }).collect()
}

/// An encoded move: kind, card and target vocabulary indices (0 = none, 1 = unknown card).
#[derive(Clone, Copy, Debug)]
pub struct EncMove {
    pub kind: u8,
    pub card: u32,
    pub tgt: u32,
}

/// The trained model.
pub struct PolicyNet {
    pub dims: Dims,
    pub params: Vec<f32>,
    pub vocab: Vec<String>,
    vmap: HashMap<String, u32>,
    pub dmean: Vec<f32>,
    pub dstd: Vec<f32>,
    pub pmean: Vec<f32>,
    pub pstd: Vec<f32>,
    /// trained with the greedy gain features (else they are zero and need not be computed)
    pub gain: bool,
    pub meta: Value,
    /// the hidden weights transposed for the fast forward (built on first use)
    wt: std::sync::OnceLock<Vec<f32>>,
}

fn arr(v: &Value) -> Vec<f32> {
    v.as_array().unwrap().iter().map(|x| x.as_f64().unwrap() as f32).collect()
}

impl PolicyNet {
    pub fn new(dims: Dims, params: Vec<f32>, vocab: Vec<String>, norm: [Vec<f32>; 4], gain: bool, meta: Value) -> Self {
        let vmap = vocab.iter().enumerate().map(|(i, s)| (s.clone(), i as u32)).collect();
        let [dmean, dstd, pmean, pstd] = norm;
        PolicyNet { dims, params, vocab, vmap, dmean, dstd, pmean, pstd, gain, meta, wt: Default::default() }
    }

    pub fn from_json(d: &Value) -> Self {
        let dims: Dims = serde_json::from_value(d["dims"].clone()).unwrap();
        let vocab: Vec<String> = d["vocab"].as_array().unwrap().iter().map(|x| x.as_str().unwrap().to_string()).collect();
        let net = PolicyNet::new(
            dims,
            arr(&d["params"]),
            vocab,
            [arr(&d["dmean"]), arr(&d["dstd"]), arr(&d["pmean"]), arr(&d["pstd"])],
            d["gain"].as_bool().unwrap_or(true),
            d["meta"].clone(),
        );
        assert_eq!(net.params.len(), net.dims.n_params(), "policy model: parameter count does not match its dims");
        assert_eq!(net.dims.z, N_ZONES, "policy model: zone count differs from this build");
        assert_eq!(net.dims.np, N_PHI, "policy model: move feature count differs from this build");
        net
    }

    pub fn to_json(&self) -> Value {
        let r = |v: &[f32]| Value::Array(v.iter().map(|&x| json!((x as f64 * 1e6).round() / 1e6)).collect());
        json!({
            "version": 5,
            "dims": self.dims,
            "gain": self.gain,
            "vocab": self.vocab,
            "dmean": r(&self.dmean), "dstd": r(&self.dstd), "pmean": r(&self.pmean), "pstd": r(&self.pstd),
            "params": r(&self.params),
            "meta": self.meta,
        })
    }

    pub fn idx(&self, c: Option<&str>) -> u32 {
        match c {
            None => 0,
            Some(c) => self.vmap.get(c).copied().unwrap_or(1),
        }
    }

    /// Normalised position dense (observation + context) and encoded cards.
    pub fn enc_pos(&self, obs: &Obs, ctx: &Ctx) -> (Vec<f32>, Vec<(u8, u32)>) {
        let mut d = obs.dense.clone();
        ctx.push(&mut d);
        assert_eq!(d.len(), self.dims.nd, "policy model: position feature count differs from this build");
        for i in 0..d.len() {
            d[i] = (d[i] - self.dmean[i]) / self.dstd[i];
        }
        (d, obs.cards.iter().map(|&(z, c)| (z, self.idx(Some(c)))).collect())
    }

    pub fn enc_moves(&self, ms: &[MoveIn]) -> (Vec<EncMove>, Vec<f32>) {
        let mut phi = Vec::with_capacity(ms.len() * N_PHI);
        let enc = ms
            .iter()
            .map(|m| {
                for i in 0..N_PHI {
                    phi.push(if !self.gain && i < 4 { 0.0 } else { (m.phi[i] - self.pmean[i]) / self.pstd[i] });
                }
                EncMove { kind: m.kind, card: self.idx(m.card), tgt: self.idx(m.target) }
            })
            .collect();
        (enc, phi)
    }

    /// One logit per move in `acts`. Scores the moves among themselves only (callers pass every legal non-ink
    /// move, as the model was trained, or a subset when that is all they need).
    pub fn scores(&self, g: &Game, p: u8, acts: &[Action], ctx: &Ctx, gains: Option<&[f64]>) -> Vec<f64> {
        let obs = observe(g, p);
        let (dense, cards) = self.enc_pos(&obs, ctx);
        let gains = if self.gain { gains } else { None };
        let (moves, phi) = self.enc_moves(&move_inputs(g, p, acts, gains));
        let wt = self.wt.get_or_init(|| super::train::transpose_hidden(&self.params, &self.dims));
        super::train::forward_t(&self.params, wt, &self.dims, &dense, &cards, &moves, &phi).into_iter().map(|x| x as f64).collect()
    }
}

/// log P_human over `acts` under v5, normalised over the legal non-ink moves when acts is a subset of them
/// (as bot::human::human_logp does for v4). Computes the greedy gains it needs unless given (for `acts`).
pub fn v5_logp(gr: &Greedy, g: &Game, p: u8, acts: &[Action], ctx: &Ctx, given: Option<&[f64]>) -> Vec<f64> {
    logp_with(policy_net(), gr, g, p, acts, ctx, given)
}

/// v5_logp with a given model (policy_net or policy_net_fast).
pub fn logp_with(net: &PolicyNet, gr: &Greedy, g: &Game, p: u8, acts: &[Action], ctx: &Ctx, given: Option<&[f64]>) -> Vec<f64> {
    let mut full: Vec<Action> =
        if g.active == p { g.legal_actions().into_iter().filter(|a| !matches!(a, Action::Ink(_))).collect() } else { vec![] };
    if full.is_empty() || acts.iter().any(|a| !full.contains(a)) {
        full = acts.to_vec();
    }
    let pos: Vec<usize> = acts.iter().map(|a| full.iter().position(|b| b == a).unwrap()).collect();
    let gs: Option<Vec<f64>> = if net.gain {
        let mut base: Option<f64> = None;
        Some(
            full.iter()
                .enumerate()
                .map(|(j, a)| {
                    if let Some(v) = given.and_then(|gv| pos.iter().position(|&x| x == j).map(|k| gv[k])) {
                        return v;
                    }
                    if matches!(a, Action::End) {
                        return 0.0;
                    }
                    let b = *base.get_or_insert_with(|| evaluate(g, p));
                    gr.score_action(g, p, a) - b
                })
                .collect(),
        )
    } else {
        None
    };
    let z = net.scores(g, p, &full, ctx, gs.as_deref());
    let z: Vec<f64> = pos.iter().map(|&j| z[j]).collect();
    log_softmax(&z)
}

pub fn log_softmax(z: &[f64]) -> Vec<f64> {
    let m = z.iter().copied().fold(f64::NEG_INFINITY, f64::max);
    let s: f64 = z.iter().map(|x| (x - m).exp()).sum();
    let ls = m + s.ln();
    z.iter().map(|x| x - ls).collect()
}

/// rust/data/policy_v5.json, or the file named by LORCANA_POLICY.
pub fn policy_net() -> &'static PolicyNet {
    static N: OnceLock<PolicyNet> = OnceLock::new();
    N.get_or_init(|| {
        let d: Value = match std::env::var("LORCANA_POLICY") {
            Ok(path) => serde_json::from_str(&std::fs::read_to_string(&path).expect("read LORCANA_POLICY")).unwrap(),
            Err(_) => serde_json::from_str(include_str!("../../data/policy_v5.json")).unwrap(),
        };
        PolicyNet::from_json(&d)
    })
}

/// rust/data/policy_v5_fast.json (v5 without the greedy-gain inputs), or the file named by LORCANA_POLICY_FAST.
pub fn policy_net_fast() -> &'static PolicyNet {
    static N: OnceLock<PolicyNet> = OnceLock::new();
    N.get_or_init(|| {
        let d: Value = match std::env::var("LORCANA_POLICY_FAST") {
            Ok(path) => serde_json::from_str(&std::fs::read_to_string(&path).expect("read LORCANA_POLICY_FAST")).unwrap(),
            Err(_) => serde_json::from_str(include_str!("../../data/policy_v5_fast.json")).unwrap(),
        };
        PolicyNet::from_json(&d)
    })
}

/// rust/data/policy_d1.json, or the file named by LORCANA_POLICY_D1: v5 retrained so that MOOO's own move scores
/// pick the move its search (MOOO+search) picks (learn::distill, results/distill/README.md). The `-d1` bots.
pub fn policy_net_d1() -> &'static PolicyNet {
    static N: OnceLock<PolicyNet> = OnceLock::new();
    N.get_or_init(|| {
        let d: Value = match std::env::var("LORCANA_POLICY_D1") {
            Ok(path) => serde_json::from_str(&std::fs::read_to_string(&path).expect("read LORCANA_POLICY_D1")).unwrap(),
            Err(_) => serde_json::from_str(include_str!("../../data/policy_d1.json")).unwrap(),
        };
        PolicyNet::from_json(&d)
    })
}

/// rust/data/policy_d2.json, or the file named by LORCANA_POLICY_D2: round two of the distillation, d1 retrained on
/// the choices of MOOO+search playing on d1 (results/distill/README.md). The `-d2` bots.
pub fn policy_net_d2() -> &'static PolicyNet {
    static N: OnceLock<PolicyNet> = OnceLock::new();
    N.get_or_init(|| {
        let d: Value = match std::env::var("LORCANA_POLICY_D2") {
            Ok(path) => serde_json::from_str(&std::fs::read_to_string(&path).expect("read LORCANA_POLICY_D2")).unwrap(),
            Err(_) => serde_json::from_str(include_str!("../../data/policy_d2.json")).unwrap(),
        };
        PolicyNet::from_json(&d)
    })
}

/// v6 (rust/data/policy_v6.json): v5 fine-tuned on the overlay's watched games as well (results/human-v6)
pub fn policy_net_v6() -> &'static PolicyNet {
    static N: OnceLock<PolicyNet> = OnceLock::new();
    N.get_or_init(|| {
        let d: Value = match std::env::var("LORCANA_POLICY_V6") {
            Ok(path) => serde_json::from_str(&std::fs::read_to_string(&path).expect("read LORCANA_POLICY_V6")).unwrap(),
            Err(_) => serde_json::from_str(include_str!("../../data/policy_v6.json")).unwrap(),
        };
        PolicyNet::from_json(&d)
    })
}

/// Move ordering for a search: v5's log P_human of every move in `acts` (any subset of the legal moves, inks
/// included: an ink move gets the lowest score, as the model doesn't rank inks). Uses the fast model, so no
/// move is simulated.
pub fn order_scores(g: &Game, p: u8, acts: &[Action], ctx: &Ctx) -> Vec<f64> {
    let net = policy_net_fast();
    let non_ink: Vec<Action> = acts.iter().filter(|a| !matches!(a, Action::Ink(_))).cloned().collect();
    if non_ink.is_empty() {
        return vec![0.0; acts.len()];
    }
    let lp = log_softmax(&net.scores(g, p, &non_ink, ctx, None));
    let low = lp.iter().copied().fold(f64::INFINITY, f64::min) - 1.0;
    let mut k = 0;
    acts.iter()
        .map(|a| {
            if matches!(a, Action::Ink(_)) {
                low
            } else {
                k += 1;
                lp[k - 1]
            }
        })
        .collect()
}

/// Zone index of a card in `observe` (for tests and tools).
pub fn zone_of(name: &str) -> Option<u8> {
    ZONE_NAMES.iter().position(|z| *z == name).map(|i| i as u8)
}

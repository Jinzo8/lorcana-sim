//! The small nets the bots read, in plain f64 (Python: numpy): the position encoding (lorcana/encode.py `dense`),
//! the human-trained value net the ink choice consults (lorcana/nets.py ValueNet, results/baseline/value.json),
//! the human ink model (lorcana/human_ink.py, lorcana/data/human_ink.json) and the human move model
//! (lorcana/humannet.py HumanNet, lorcana/data/human_policy4.json) with its move features.
//!
//! Sums run in index order and tanh / exp / ln are the C library's, the same as Python's math module; numpy's
//! BLAS and SIMD kernels can round the last bit differently, so the parity harness swaps those kernels for the
//! same plain loops (parity/py_bots.py).

use std::collections::HashMap;
use std::sync::OnceLock;

use serde_json::Value;

use super::eval::{self, py_sum};
use crate::abilities as ab;
use crate::cards::CardType;
use crate::game::{Action, Game, WIN_LORE};
use crate::state::{Uid, Zone};

fn fv(v: &Value) -> Vec<f64> {
    v.as_array().unwrap().iter().map(|x| x.as_f64().unwrap()).collect()
}
fn fm(v: &Value) -> Vec<Vec<f64>> {
    v.as_array().unwrap().iter().map(fv).collect()
}
fn vocab(v: &Value) -> HashMap<&'static str, usize> {
    v.as_array()
        .unwrap()
        .iter()
        .enumerate()
        .map(|(i, x)| (crate::state::intern(x.as_str().unwrap()), i + 1))
        .collect()
}

// ---------------------------------------------------------------- encode.py
/// encode.dense(g, p): the learned model's 19 features, the turn, both race clocks, deck size, opponent's hand.
pub fn dense(g: &Game, p: u8) -> Vec<f64> {
    let mut f = eval::learned_features(g, p);
    let clock = |q: u8| -> f64 {
        let need = (WIN_LORE - g.pl(q).lore).max(0);
        let lore: i32 = g.chars(q).iter().map(|&u| ab::lore_value(g, u)).sum();
        if need != 0 {
            10.0f64.min(need as f64 / (lore as f64 + 0.6))
        } else {
            0.0
        }
    };
    f.push(g.turn.min(30) as f64 / 10.0);
    f.push(clock(p));
    f.push(clock(1 - p));
    f.push(g.pl(p).deck.len() as f64 / 30.0);
    f.push(g.pl(1 - p).hand.len() as f64);
    f
}

pub const KINDS: [&str; 12] =
    ["end", "play", "quest", "challenge", "sing", "shift", "ability", "gen_ability", "boost", "move", "ink", "other"];

pub fn action_kind(a: &Action) -> usize {
    KINDS.iter().position(|k| *k == a.kind()).unwrap_or(11)
}

/// The card an action uses (Python a[1] when it is a card uid).
pub fn act_card(a: &Action) -> Option<Uid> {
    match a {
        Action::Ink(u) | Action::Play(u) | Action::Quest(u) | Action::Boost(u) => Some(*u),
        Action::Shift(u, ..) | Action::Sing(u, _) | Action::Challenge(u, _) | Action::Ability(u, ..) => Some(*u),
        Action::GenAbility(u, _) | Action::Move(u, _) => Some(*u),
        Action::End => None,
    }
}

// ---------------------------------------------------------------- nets.py ValueNet
pub struct ValueNet {
    vmap: HashMap<&'static str, usize>,
    nc: usize,
    mean: Vec<f64>,
    std: Vec<f64>,
    wd: Vec<Vec<f64>>,
    ws: Vec<Vec<f64>>,
    b1: Vec<f64>,
    w2: Vec<f64>,
    b2: f64,
    wlin: Vec<f64>,
}

/// results/baseline/value.json (the ink_vnet weight's net)
pub fn ink_vnet() -> &'static ValueNet {
    static N: OnceLock<ValueNet> = OnceLock::new();
    N.get_or_init(|| {
        let d: Value = serde_json::from_str(include_str!("../../../results/baseline/value.json")).unwrap();
        let vmap = vocab(&d["vocab"]);
        let nc = vmap.len() + 1;
        let std = fv(&d["std"]).into_iter().map(|s| if s < 1e-3 { 1.0 } else { s }).collect();
        ValueNet {
            vmap,
            nc,
            mean: fv(&d["mean"]),
            std,
            wd: fm(&d["Wd"]),
            ws: fm(&d["Ws"]),
            b1: fv(&d["b1"]),
            w2: fv(&d["w2"]),
            b2: d["b2"].as_f64().unwrap(),
            wlin: fv(&d["wlin"]),
        }
    })
}

impl ValueNet {
    pub fn logit(&self, g: &Game, p: u8) -> f64 {
        let x: Vec<f64> = dense(g, p).iter().enumerate().map(|(i, v)| (v - self.mean[i]) / self.std[i]).collect();
        let (me, op) = (g.pl(p), g.pl(1 - p));
        let mut idx = vec![];
        for (z, cards) in [&me.hand, &me.play, &op.play, &op.discard].iter().enumerate() {
            for &u in cards.iter() {
                idx.push(z * self.nc + self.vmap.get(g.c(u).d.id).copied().unwrap_or(0));
            }
        }
        let hn = self.b1.len();
        let mut h = vec![0.0; hn];
        for j in 0..hn {
            let mut acc = 0.0;
            for (i, xi) in x.iter().enumerate() {
                acc += xi * self.wd[i][j];
            }
            h[j] = self.b1[j] + acc;
        }
        if !idx.is_empty() {
            let mut s = self.ws[idx[0]].clone();
            for &k in &idx[1..] {
                for j in 0..hn {
                    s[j] += self.ws[k][j];
                }
            }
            for j in 0..hn {
                h[j] += s[j];
            }
        }
        let mut t = 0.0;
        for j in 0..hn {
            t += h[j].tanh() * self.w2[j];
        }
        let mut l = 0.0;
        for (i, xi) in x.iter().enumerate() {
            l += xi * self.wlin[i];
        }
        t + self.b2 + l
    }
}

// ---------------------------------------------------------------- human_ink.py
struct InkModel {
    pref: HashMap<&'static str, f64>,
    w: Vec<f64>,
}

fn ink_model() -> &'static InkModel {
    static M: OnceLock<InkModel> = OnceLock::new();
    M.get_or_init(|| {
        let d: Value = serde_json::from_str(include_str!("../../../lorcana/data/human_ink.json")).unwrap();
        let pref = d["pref"]
            .as_object()
            .unwrap()
            .iter()
            .map(|(k, v)| (crate::state::intern(k), v.as_f64().unwrap()))
            .collect();
        InkModel { pref, w: fv(&d["feat_w"]) }
    })
}

/// cards.REPRINTS
fn reprint(id: &str) -> &str {
    match id {
        "3-18" => "9-21",
        "4-132" => "9-134",
        _ => id,
    }
}

/// human_ink.ink_score(card_id, cost, copies, ink)
pub fn ink_score(card_id: &str, cost: i32, copies: i32, ink: i32) -> f64 {
    let m = ink_model();
    let p = m.pref.get(card_id).or_else(|| m.pref.get(reprint(card_id))).copied().unwrap_or(0.0);
    let nxt = ink + 1;
    let f = [
        (copies - 1).min(2) as f64,
        (cost - nxt - 1).max(0) as f64,
        if cost == nxt { 1.0 } else { 0.0 },
        if cost == nxt + 1 { 1.0 } else { 0.0 },
        if cost < nxt { 1.0 } else { 0.0 },
        if cost >= 7 { 1.0 } else { 0.0 },
    ];
    p + py_sum(m.w.iter().zip(f.iter()).map(|(w, x)| w * x))
}

// ---------------------------------------------------------------- humannet.py
pub const N_PHI: usize = 37;

pub struct HumanNet {
    vmap: HashMap<&'static str, usize>,
    pub hidden: usize,
    pub no_gain: bool,
    mean: Vec<f64>,
    std: Vec<f64>,
    pmean: Vec<f64>,
    pstd: Vec<f64>,
    wk: Vec<Vec<f64>>,
    wc: Vec<Vec<f64>>,
    wt: Vec<f64>,
    wp: Vec<f64>,
    hm: Vec<Vec<f64>>,
    b: Vec<f64>,
    v: Vec<f64>,
}

/// lorcana/data/human_policy4.json (bots.NET)
pub fn human_net() -> &'static HumanNet {
    static N: OnceLock<HumanNet> = OnceLock::new();
    N.get_or_init(|| {
        let d: Value = serde_json::from_str(include_str!("../../../lorcana/data/human_policy4.json")).unwrap();
        assert_eq!(d["kind"].as_str(), Some("human2"));
        assert!(!d["rating_input"].as_bool().unwrap_or(false), "rating input not ported");
        let pp = &d["P"];
        HumanNet {
            vmap: vocab(&d["vocab"]),
            hidden: d["hidden"].as_u64().unwrap() as usize,
            no_gain: d["no_gain"].as_bool().unwrap_or(false),
            mean: fv(&d["mean"]),
            std: fv(&d["std"]),
            pmean: fv(&d["pmean"]),
            pstd: fv(&d["pstd"]),
            wk: fm(&pp["Wk"]),
            wc: fm(&pp["Wc"]),
            wt: fv(&pp["Wt"]),
            wp: fv(&pp["Wp"]),
            hm: fm(&pp["H"]),
            b: fv(&pp["b"]),
            v: fv(&pp["v"]),
        }
    })
}

/// humannet._cost: ink this move spends
fn move_cost(g: &Game, p: u8, a: &Action) -> i32 {
    match a {
        Action::Play(u) => {
            let d = g.c(*u).d;
            if d.is_char() {
                g.char_cost(p, *u, d.cost)
            } else {
                g.other_cost(p, *u)
            }
        }
        Action::Shift(u, ..) => {
            let d = g.c(*u).d;
            g.char_cost(p, *u, d.shift.unwrap_or(d.cost))
        }
        Action::Move(u, l) => g.move_cost(*u, *l),
        Action::Boost(u) => g.c(*u).d.boost.unwrap_or(0),
        _ => 0,
    }
}

/// humannet._exposed: would this ready character be banished by a challenge next turn if it exerts now?
fn exposed(g: &Game, u: Uid) -> bool {
    if g.c(u).exerted {
        return false;
    }
    eval::threatened_ex(g, u, None, None, false, true)
}

fn b2f(b: bool) -> f64 {
    if b {
        1.0
    } else {
        0.0
    }
}

/// humannet.move_features: one row of N_PHI numbers per action.
pub fn move_features(g: &Game, p: u8, actions: &[Action], gains: Option<&[f64]>) -> Vec<[f64; N_PHI]> {
    let no_gain = gains.is_none();
    let gains: Vec<f64> = match gains {
        None => vec![0.0; actions.len()],
        Some(gs) => gs.iter().map(|&x| (-20.0f64).max(20.0f64.min(x))).collect(),
    };
    let gmax = gains.iter().copied().fold(None, |m: Option<f64>, x| Some(match m { Some(m) if !(x > m) => m, _ => x }));
    let gmax = gmax.unwrap_or(0.0);
    let mut order: Vec<usize> = (0..gains.len()).collect();
    order.sort_by(|&i, &j| (-gains[i]).partial_cmp(&-gains[j]).unwrap());
    let mut rank = vec![0usize; gains.len()];
    for (r, &i) in order.iter().enumerate() {
        rank[i] = r;
    }
    let n = (actions.len() as i64 - 1).max(1) as f64;
    let (me, op) = (g.pl(p), g.pl(1 - p));
    let ink = g.ink_available(p);
    let costs: Vec<i32> = actions.iter().map(|a| move_cost(g, p, a)).collect();
    let castable: Vec<i32> = actions
        .iter()
        .enumerate()
        .filter(|(_, a)| matches!(a, Action::Play(_) | Action::Shift(..)))
        .map(|(i, _)| costs[i])
        .collect();
    let biggest = castable.iter().copied().max().unwrap_or(-1);
    let mut cheapest = castable.clone();
    cheapest.sort();
    let hand_ids: Vec<&str> = me.hand.iter().map(|&u| g.c(u).d.id).collect();
    let n_other = actions.iter().filter(|a| !matches!(a, Action::End)).count();
    let chars_p = g.chars(p);
    let mut out = vec![];
    for (i, a) in actions.iter().enumerate() {
        let mut f = [0.0f64; N_PHI];
        let k = a.kind();
        if !no_gain {
            f[0] = gains[i] / 5.0;
            f[1] = (-4.0f64).max((gains[i] - gmax) / 5.0);
            f[2] = b2f(gains[i] >= gmax);
            f[3] = rank[i] as f64 / n;
        }
        f[28] = me.lore as f64 / 20.0;
        f[29] = op.lore as f64 / 20.0;
        f[30] = g.turn.min(30) as f64 / 10.0;
        let cost = costs[i];
        let after = ink - cost;
        f[5] = after as f64 / 10.0;
        let u = act_card(a);
        if let Some(u) = u {
            let c = g.c(u);
            let d = c.d;
            f[4] = d.cost as f64 / 10.0;
            f[11] = b2f(d.ctype == CardType::Character);
            f[12] = b2f(d.ctype == CardType::Action);
            f[13] = b2f(d.ctype == CardType::Item);
            f[14] = b2f(d.ctype == CardType::Location);
            f[15] = b2f(d.song);
            f[16] = if c.zone == Zone::Hand { hand_ids.iter().filter(|x| **x == d.id).count() as f64 / 4.0 } else { 0.0 };
            f[34] = b2f(d.inkable);
            if d.is_char() {
                if c.zone == Zone::Play {
                    f[8] = ab::lore_value(g, u) as f64 / 3.0;
                    f[9] = ab::strength(g, u, false) as f64 / 5.0;
                    f[10] = (ab::willpower(g, u) - c.damage) as f64 / 5.0;
                } else {
                    f[8] = d.lore as f64 / 3.0;
                    f[9] = d.strength as f64 / 5.0;
                    f[10] = d.willpower as f64 / 5.0;
                }
                f[31] = b2f(if c.zone == Zone::Play { ab::has_evasive(g, u) } else { d.evasive });
                f[32] = b2f(d.bodyguard);
                f[33] = b2f(d.rush);
            }
        }
        if matches!(k, "play" | "shift" | "boost" | "move") {
            f[6] = b2f(after == 0 && cost > 0);
            f[7] = b2f(matches!(k, "play" | "shift") && cost == biggest);
            let mut rest = cheapest.clone();
            if let Some(j) = rest.iter().position(|&x| x == cost) {
                rest.remove(j);
            }
            f[36] = b2f(!rest.is_empty() && rest[0] <= after);
        }
        match a {
            Action::Quest(q) => {
                let lv = ab::lore_value(g, *q);
                f[17] = b2f(me.lore + lv >= 20);
                f[18] = b2f(exposed(g, *q));
            }
            Action::Challenge(att, t) => {
                let (att, t) = (*att, *t);
                let tc = g.c(t);
                f[19] = b2f(ab::challenge_damage(g, att, true) >= ab::willpower(g, t) - tc.damage);
                f[20] = b2f(ab::challenge_damage(g, t, false) >= ab::willpower(g, att) - g.c(att).damage);
                f[21] = ab::lore_value(g, t) as f64 / 3.0;
                f[22] = tc.d.cost as f64 / 10.0;
                f[23] = b2f(tc.damage != 0);
            }
            Action::Sing(_, singers) => {
                f[26] = singers.iter().map(|&s| g.c(s).d.cost).sum::<i32>() as f64 / 10.0;
            }
            Action::Move(_, l) => {
                f[27] = g.c(*l).d.lore as f64 / 3.0;
            }
            Action::End => {
                f[24] = ink as f64 / 10.0;
                f[25] = n_other as f64 / 10.0;
            }
            _ => {}
        }
        f[35] = if matches!(k, "quest" | "challenge" | "sing") {
            chars_p.iter().filter(|&&q| !g.c(q).exerted && Some(q) != u).count() as f64 / 5.0
        } else {
            chars_p.iter().filter(|&&q| !g.c(q).exerted).count() as f64 / 5.0
        };
        out.push(f);
    }
    out
}

impl HumanNet {
    fn idx(&self, cid: Option<&str>) -> usize {
        cid.and_then(|c| self.vmap.get(c).copied()).unwrap_or(0)
    }

    /// HumanNet.scores(g, p, actions, gains): one logit per action.
    pub fn scores(&self, g: &Game, p: u8, actions: &[Action], gains: Option<&[f64]>) -> Vec<f64> {
        let phis = move_features(g, p, actions, if self.no_gain { None } else { gains });
        let dn = dense(g, p);
        let x: Vec<f64> = dn.iter().enumerate().map(|(i, v)| (v - self.mean[i]) / self.std[i]).collect();
        let mut xb = vec![1.0];
        xb.extend_from_slice(&x);
        let mut out = vec![];
        for (a, phi) in actions.iter().zip(phis.iter()) {
            let kk = action_kind(a);
            let c = act_card(a).map(|u| g.c(u).d.id);
            let t = match a {
                Action::Challenge(_, t) => Some(g.c(*t).d.id),
                _ => None,
            };
            let (cc, tt) = (self.idx(c), self.idx(t));
            let ph: Vec<f64> = phi.iter().enumerate().map(|(i, v)| (v - self.pmean[i]) / self.pstd[i]).collect();
            let mut s = 0.0;
            for (w, xv) in self.wk[kk].iter().zip(xb.iter()) {
                s += w * xv;
            }
            let mut pw = 0.0;
            for (w, v) in self.wp.iter().zip(ph.iter()) {
                pw += w * v;
            }
            let lin = s + self.wc[kk][cc] + self.wt[tt] + pw;
            if self.hidden == 0 {
                out.push(lin);
                continue;
            }
            // Z = [phi, x, one-hot kind]
            let mut z = ph.clone();
            z.extend_from_slice(&x);
            let mut onehot = [0.0f64; 12];
            onehot[kk] = 1.0;
            z.extend_from_slice(&onehot);
            let mut av = 0.0;
            for j in 0..self.hidden {
                let mut acc = 0.0;
                for (i, zi) in z.iter().enumerate() {
                    acc += zi * self.hm[i][j];
                }
                av += (acc + self.b[j]).tanh() * self.v[j];
            }
            out.push(lin + av);
        }
        out
    }
}

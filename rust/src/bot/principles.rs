//! lorcana/principles.py: the start-of-turn principles assessment (initiative, clocks, threat values, challenge
//! exchanges, quest safety, flip turn) and the per-move bonus in lore units. KRISTON-LITE (HumanPolicy with
//! principles > 0) weighs it at the first decision of each of his turns.

use super::eval::threatened;
use super::greedy::end_index;
use crate::abilities as ab;
use crate::cards::CardType;
use crate::game::{Action, Game};
use crate::policy::{AskInfo, Choice, Policy};
use crate::state::{Uid, Zone};

const WIN_LORE: i32 = 20;

/// principles._Quiet: no optional effects, the first option, end the turn
struct Quiet;

impl Policy for Quiet {
    fn mulligan(&mut self, _g: &Game, _p: u8, _hand: &[Uid]) -> Vec<Uid> {
        vec![]
    }
    fn choose_action(&mut self, _g: &Game, _p: u8, actions: &[Action]) -> usize {
        end_index(actions)
    }
    fn choose(&mut self, _g: &Game, _p: u8, _k: &'static str, options: &[Choice], info: &AskInfo) -> Option<usize> {
        if info.may || options.is_empty() {
            None
        } else {
            Some(0)
        }
    }
}

/// principles._after: the game after move a (None if it ended)
fn after(g: &Game, a: &Action) -> Option<Game> {
    let mut h = g.clone_with([Box::new(Quiet), Box::new(Quiet)]);
    match h.do_action(a) {
        Ok(_) => Some(h),
        Err(_) => None,
    }
}

/// CPython float // (float_floor_div)
fn py_floordiv(vx: f64, wx: f64) -> f64 {
    let mut m = vx % wx;
    let mut div = (vx - m) / wx;
    if m != 0.0 {
        if (wx < 0.0) != (m < 0.0) {
            m += wx;
            div -= 1.0;
        }
    }
    let _ = m;
    if div != 0.0 {
        let mut f = div.floor();
        if div - f > 0.5 {
            f += 1.0;
        }
        f
    } else {
        0.0f64.copysign(vx / wx)
    }
}

fn rate(g: &Game, q: u8) -> i32 {
    g.chars(q).iter().map(|&u| ab::lore_value(g, u)).sum()
}

/// principles.clock: whole turns until q reaches 20 at its board's lore rate (+0.6 from future plays)
pub fn clock(g: &Game, q: u8) -> f64 {
    let need = WIN_LORE - g.pl(q).lore;
    if need <= 0 {
        return 0.0;
    }
    let r = rate(g, q) as f64 + 0.6;
    -py_floordiv(-(need as f64), r)
}

/// principles._kills: could a banish u in one challenge?
fn kills(g: &Game, a: Uid, u: Uid) -> bool {
    let (ac, c) = (g.c(a), g.c(u));
    if ac.d.cant_challenge {
        return false;
    }
    if ab::has_evasive(g, u) && !(ab::has_evasive(g, a) || ac.d.alert) {
        return false;
    }
    ab::challenge_damage(g, a, false) + ac.d.challenger - c.d.resist >= ab::willpower(g, u) - c.damage
}

fn can_banish(g: &Game, u: Uid, by: u8) -> bool {
    g.chars(by).iter().any(|&a| kills(g, a, u))
}

/// principles.power
fn power(g: &Game, q: u8) -> f64 {
    let mut s = 0.0;
    for u in g.chars(q) {
        let c = g.c(u);
        s += 2.0 * ab::lore_value(g, u) as f64
            + ab::challenge_damage(g, u, false) as f64
            + (ab::willpower(g, u) - c.damage).max(0) as f64;
    }
    s + 0.5 * g.pl(q).inkwell.len() as f64
}

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Posture {
    Race,
    Defend,
    Flip,
}

#[derive(Clone, Debug)]
pub struct Assessment {
    pub turn: i32,
    pub p: u8,
    pub t_me: f64,
    pub t_op: f64,
    pub h: f64,
    pub init_score: f64,
    /// "me" / "them" / "even"
    pub initiative: &'static str,
    /// our questers and whether the opponent's board can't banish them
    pub safe: Vec<(Uid, bool)>,
    pub killers: usize,
    pub posture: Posture,
}

impl Assessment {
    pub fn new(g: &Game, p: u8) -> Self {
        let o = 1 - p;
        let (t_me, t_op) = (clock(g, p), clock(g, o));
        let h = t_me.min(t_op).min(5.0).max(1.0);
        let (pm, po) = (power(g, p), power(g, o));
        let init_score = (pm - po) / (pm + po).max(1.0);
        let initiative = if init_score > 0.15 {
            "me"
        } else if init_score < -0.15 {
            "them"
        } else {
            "even"
        };
        let questers: Vec<Uid> = g.chars(p).into_iter().filter(|&u| ab::lore_value(g, u) != 0).collect();
        let safe: Vec<(Uid, bool)> = questers.iter().map(|&u| (u, !can_banish(g, u, o))).collect();
        let killers = g.chars(o).iter().filter(|&&a| questers.iter().any(|&u| kills(g, a, u))).count();
        let posture = if t_me <= t_op {
            Posture::Race
        } else if !questers.is_empty() && safe.iter().all(|x| x.1) {
            Posture::Flip
        } else {
            Posture::Defend
        };
        Assessment { turn: g.turn, p, t_me, t_op, h, init_score, initiative, safe, killers, posture }
    }

    /// principles.Assessment.value: lore/turn x turns alive, plus card and attacker worth
    pub fn value(&self, g: &Game, u: Uid) -> f64 {
        let d = &g.c(u).d;
        ab::lore_value(g, u) as f64 * self.h + 0.5 + 0.1 * d.cost as f64 + 0.15 * ab::challenge_damage(g, u, false) as f64
    }
}

/// principles.exchange: their loss minus ours, in lore
fn exchange(g: &Game, att: Uid, dfn: Uid, a: &Action, ass: &Assessment) -> f64 {
    if g.c(dfn).d.ctype != CardType::Character {
        return 0.0;
    }
    let d0 = g.c(dfn).damage;
    let left0 = (ab::willpower(g, dfn) - d0).max(1);
    let (v_d, v_a) = (ass.value(g, dfn), ass.value(g, att));
    let Some(h) = after(g, a) else { return 0.0 };
    let d_dead = h.c(dfn).zone != Zone::Play;
    let a_dead = h.c(att).zone != Zone::Play;
    let theirs = if d_dead { v_d } else { 0.5 * v_d * (1.0f64).min((h.c(dfn).damage - d0) as f64 / left0 as f64) };
    let mut ours = if a_dead { v_a } else { 0.0 };
    ours += 0.5 * ab::lore_value(g, att) as f64;
    theirs - ours
}

fn develops(g: &Game, a: &Action) -> bool {
    match a {
        Action::Play(u) | Action::Shift(u, ..) => g.c(*u).d.ctype == CardType::Character,
        _ => false,
    }
}

/// principles.bonus: the principles' nudge for move a, in lore units
pub fn bonus(g: &Game, p: u8, a: &Action, ass: &Assessment, actions: &[Action]) -> f64 {
    let lean = if ass.initiative == "them" { 1.5 } else { 1.0 };
    match a {
        Action::Challenge(att, dfn) => {
            let mut x = exchange(g, *att, *dfn, a, ass);
            match ass.posture {
                Posture::Defend => x *= 1.3,
                Posture::Flip => x *= 0.7,
                Posture::Race => {}
            }
            x.min(6.0).max(-6.0)
        }
        Action::Quest(u) => {
            let u = *u;
            let lv = ab::lore_value(g, u);
            if lv == 0 {
                return 0.0;
            }
            let me = g.pl(p).lore;
            if me + lv >= WIN_LORE || me + rate(g, p) >= WIN_LORE {
                return 0.0;
            }
            let Some(h) = after(g, a) else { return 0.0 };
            if h.c(u).zone == Zone::Play && threatened(&h, u) {
                if ass.posture != Posture::Defend {
                    return 0.0;
                }
                let loss = ass.value(g, u) - lv as f64;
                let share = (1.0f64).min(ass.killers as f64 / ass.safe.len().max(1) as f64);
                return -(loss.max(0.0)) * share;
            }
            let f = if ass.posture == Posture::Flip { 1.0 } else { 0.5 };
            f * lv as f64
        }
        Action::Play(_) | Action::Shift(..) => {
            if develops(g, a) {
                0.5 * lean
            } else {
                0.0
            }
        }
        Action::End => {
            if actions.iter().any(|x| develops(g, x)) {
                -0.5 * lean
            } else {
                0.0
            }
        }
        _ => 0.0,
    }
}

/// The principles as numbers, from p's side, for the search leaf's principles head (leaf "value+princ"):
/// clock gap, lore-rate gap, initiative, posture (race / flip), safe share of our questers, their killers, the
/// biggest threat on each side and p to move.
pub const FEATURE_NAMES: [&str; 10] =
    ["clock_gap", "rate_gap", "init", "race", "flip", "safe_share", "killers", "threat_them", "threat_us", "to_move"];

pub fn features(g: &Game, p: u8) -> [f64; 10] {
    let a = Assessment::new(g, p);
    let b = Assessment::new(g, 1 - p);
    let top = |ass: &Assessment, q: u8| g.chars(q).iter().map(|&u| ass.value(g, u)).fold(0.0f64, f64::max);
    let safe = if a.safe.is_empty() { 0.0 } else { a.safe.iter().filter(|x| x.1).count() as f64 / a.safe.len() as f64 };
    [
        (a.t_op - a.t_me).clamp(-10.0, 10.0),
        (rate(g, p) - rate(g, 1 - p)) as f64,
        a.init_score,
        (a.posture == Posture::Race) as i32 as f64,
        (a.posture == Posture::Flip) as i32 as f64,
        safe,
        a.killers as f64,
        top(&a, 1 - p),
        top(&b, p),
        (g.active == p) as i32 as f64,
    ]
}

/// Weights of the principles head: logit = value logit + bias + w . features (fitted by tools/princ_head.py)
pub struct Head {
    pub bias: f64,
    pub w: Vec<f64>,
    pub mean: Vec<f64>,
    pub std: Vec<f64>,
}

pub fn head() -> &'static Head {
    static H: std::sync::OnceLock<Head> = std::sync::OnceLock::new();
    H.get_or_init(|| {
        let path = std::env::var("LORCANA_PRINC_HEAD").unwrap_or_else(|_| "data/princ_head.json".into());
        let text = std::fs::read_to_string(&path).unwrap_or_else(|e| panic!("{path}: {e}"));
        let v: serde_json::Value = serde_json::from_str(&text).expect("princ head json");
        let f = |k: &str| v[k].as_array().unwrap().iter().map(|x| x.as_f64().unwrap()).collect::<Vec<f64>>();
        Head { bias: v["bias"].as_f64().unwrap(), w: f("w"), mean: f("mean"), std: f("std") }
    })
}

/// Leaf "value+princ": the value model's logit plus the principles head, as a chance to win
pub fn leaf_win_prob(g: &Game, p: u8) -> f64 {
    let h = head();
    let f = features(g, p);
    let mut z = crate::value::model().logit(g, p) + h.bias;
    for i in 0..f.len() {
        z += h.w[i] * (f[i] - h.mean[i]) / h.std[i];
    }
    1.0 / (1.0 + (-z.clamp(-50.0, 50.0)).exp())
}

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
    /// version 2's extra answers (None: the six principles only)
    pub v2: Option<V2>,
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
        Assessment { turn: g.turn, p, t_me, t_op, h, init_score, initiative, safe, killers, posture, v2: None }
    }

    /// principles.Assessment.value: lore/turn x turns alive, plus card and attacker worth
    pub fn value(&self, g: &Game, u: Uid) -> f64 {
        if self.v2.is_some() && !(off("p10") && off("p11")) {
            // principles 3, 10, 11: future lore, card, attack and the questers it covers; cost left out
            return ab::lore_value(g, u) as f64 * self.h
                + 0.5
                + 0.15 * ab::challenge_damage(g, u, false) as f64
                + if off("p11") { 0.0 } else { 0.3 * covers(g, u) as f64 };
        }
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

// ---------------------------------------------------------------------------------------------------------------
// Version 2 (2026-12-10): every principle of the full fundamentals doc (principles.py, "Version 2"). KRISTON-LITE
// uses it (pv 2); "kriston-lite-v1" keeps the six.
// ---------------------------------------------------------------------------------------------------------------

/// Ablation switch for experiments (Rust only): LORCANA_PV_OFF="mull,ink,p7,p8,p9,p10,p11,p12,p13,p15,p16,p17"
/// turns those parts of version 2 off. Unset: everything on (the bot as in principles.py).
pub fn off(part: &str) -> bool {
    static OFF: std::sync::OnceLock<Vec<String>> = std::sync::OnceLock::new();
    OFF.get_or_init(|| {
        std::env::var("LORCANA_PV_OFF").map(|v| v.split(',').map(|x| x.trim().to_string()).collect()).unwrap_or_default()
    })
    .iter()
    .any(|x| x == part)
}

/// principles.own_turn
pub fn own_turn(g: &Game, p: u8) -> i32 {
    if g.first == p {
        (g.turn + 1).div_euclid(2)
    } else {
        g.turn.div_euclid(2)
    }
}

/// principles.covers: the other side's questers u could banish in one challenge (principle 11)
fn covers(g: &Game, u: Uid) -> usize {
    let o = 1 - g.c(u).owner;
    g.chars(o).iter().filter(|&&v| ab::lore_value(g, v) != 0 && kills(g, u, v)).count()
}

/// principles._Aim: _Quiet, but card choices aim at the opponent's biggest quester
struct Aim;

impl Policy for Aim {
    fn mulligan(&mut self, _g: &Game, _p: u8, _hand: &[Uid]) -> Vec<Uid> {
        vec![]
    }
    fn choose_action(&mut self, _g: &Game, _p: u8, actions: &[Action]) -> usize {
        end_index(actions)
    }
    fn choose(&mut self, g: &Game, p: u8, k: &'static str, options: &[Choice], info: &AskInfo) -> Option<usize> {
        if info.may || options.is_empty() {
            return None;
        }
        if k == "choose_mode" {
            return Some(0);
        }
        let mut best = 0usize;
        let mut key: Option<i32> = None;
        for (i, o) in options.iter().enumerate() {
            let Choice::Card(u) = o else { return Some(0) };
            let kk = (if g.c(*u).owner != p { 100 } else { 0 }) + 10 * ab::lore_value(g, *u);
            if key.map_or(true, |k0| kk > k0) {
                best = i;
                key = Some(kk);
            }
        }
        Some(best)
    }
}

fn after_aimed(g: &Game, a: &Action) -> Option<Game> {
    let mut h = g.clone_with([Box::new(Aim), Box::new(Aim)]);
    match h.do_action(a) {
        Ok(_) => Some(h),
        Err(_) => None,
    }
}

/// principles.Assessment2's extra answers
#[derive(Clone, Debug)]
pub struct V2 {
    pub own: i32,
    pub lead: i32,
    pub n_hand: usize,
    pub covered: usize,
    pub exposed: bool,
    pub urgent: bool,
    pub coming: bool,
}

impl V2 {
    fn new(g: &Game, p: u8, t_op: f64) -> Self {
        let o = 1 - p;
        let me = g.pl(p);
        let covered = g.chars(o).iter().filter(|&&v| ab::lore_value(g, v) != 0 && can_banish(g, v, p)).count();
        let mine = g.chars(p);
        let exposed = !mine.is_empty() && mine.iter().all(|&u| can_banish(g, u, o));
        let questers: Vec<Uid> = mine.iter().copied().filter(|&u| ab::lore_value(g, u) != 0).collect();
        let ks: Vec<Uid> = g.chars(o).into_iter().filter(|&a| questers.iter().any(|&u| kills(g, a, u))).collect();
        let mut coming = false;
        if !ks.is_empty() {
            let minwp = ks.iter().map(|&a| ab::willpower(g, a) - g.c(a).damage).min().unwrap();
            let nxt = me.inkwell.len() as i32 + 1;
            for &u in &me.hand {
                let d = &g.c(u).d;
                if d.cost <= nxt && (d.ctype == CardType::Action || (d.ctype == CardType::Character && d.strength >= minwp)) {
                    coming = true;
                    break;
                }
            }
        }
        V2 {
            own: own_turn(g, p),
            lead: me.lore - g.pl(o).lore,
            n_hand: me.hand.len(),
            covered,
            exposed,
            urgent: t_op <= 3.0,
            coming,
        }
    }
}

impl Assessment {
    /// principles.make_assessment
    pub fn make(g: &Game, p: u8, pv: u8) -> Self {
        let mut a = Assessment::new(g, p);
        if pv >= 2 {
            a.v2 = Some(V2::new(g, p, a.t_op));
        }
        a
    }
}

/// principles.bonuses: every action's bonus in lore units (version 1 or 2)
pub fn bonuses(g: &Game, p: u8, actions: &[Action], ass: &Assessment) -> Vec<f64> {
    let Some(v) = &ass.v2 else {
        return actions.iter().map(|a| bonus(g, p, a, ass, actions)).collect();
    };
    let o = 1 - p;
    let lean = if ass.initiative == "them" { 1.5 } else { 1.0 };
    let early = if v.own <= 5 && !off("p7") { 1.3 } else { 1.0 };
    let urgent = if v.urgent && !off("p17") { 1.3 } else { 1.0 };
    let mut ex: Vec<f64> = vec![0.0; actions.len()];
    let mut best_ch: Vec<(Uid, f64)> = Vec::new();
    for (i, a) in actions.iter().enumerate() {
        if let Action::Challenge(att, dfn) = a {
            let x = exchange(g, *att, *dfn, a, ass);
            ex[i] = x;
            match best_ch.iter_mut().find(|e| e.0 == *att) {
                Some(e) => e.1 = e.1.max(x),
                None => best_ch.push((*att, (-99.0f64).max(x))),
            }
        }
    }
    let has_quest = actions.iter().any(|a| matches!(a, Action::Quest(_)));
    let mut out = Vec::with_capacity(actions.len());
    for (i, a) in actions.iter().enumerate() {
        let b = match a {
            Action::Challenge(..) => {
                let mut x = ex[i];
                match ass.posture {
                    Posture::Defend => x *= 1.3,
                    Posture::Flip => x *= 0.7,
                    Posture::Race => {
                        if ass.t_me == ass.t_op && !off("p8") {
                            x *= 1.15
                        }
                    }
                }
                x.min(6.0).max(-6.0)
            }
            Action::Quest(u) => quest2(g, p, *u, a, ass, v, &best_ch),
            _ if develops(g, a) => {
                let u = match a {
                    Action::Play(u) | Action::Shift(u, ..) => *u,
                    _ => unreachable!(),
                };
                let mut b = 0.5 * lean * early * urgent;
                if let Some(h) = after(g, a) {
                    let cov = h.chars(o).iter().filter(|&&x| ab::lore_value(&h, x) != 0 && can_banish(&h, x, p)).count();
                    if !off("p11") {
                        b += 0.3 * (cov as f64 - v.covered as f64).max(0.0);
                    }
                    if !off("p9") && v.own >= 5 && v.n_hand == 1 && v.exposed && h.c(u).zone == Zone::Play && can_banish(&h, u, o) {
                        b -= 0.4;
                    }
                }
                b
            }
            Action::Play(_) | Action::Sing(..) | Action::Ability(..) | Action::GenAbility(..) => {
                if off("p13") {
                    0.0
                } else {
                    effect2(g, p, a, ass, has_quest)
                }
            }
            Action::End => {
                if actions.iter().any(|x| develops(g, x)) {
                    -0.5 * lean * early
                } else if !off("p16") && actions.iter().any(|x| matches!(x, Action::Play(_))) {
                    -0.25 * early
                } else {
                    0.0
                }
            }
            _ => 0.0,
        };
        out.push(b);
    }
    out
}

fn quest2(g: &Game, p: u8, u: Uid, a: &Action, ass: &Assessment, v: &V2, best_ch: &[(Uid, f64)]) -> f64 {
    let lv = ab::lore_value(g, u);
    if lv == 0 {
        return 0.0;
    }
    let me = g.pl(p).lore;
    if me + lv >= WIN_LORE || me + rate(g, p) >= WIN_LORE {
        return 0.0;
    }
    let bc = best_ch.iter().find(|e| e.0 == u).map(|e| e.1).unwrap_or(-99.0);
    if !off("p12") && ass.posture != Posture::Flip && bc > 0.5 {
        return -0.5;
    }
    let Some(h) = after(g, a) else { return 0.0 };
    if h.c(u).zone == Zone::Play && threatened(&h, u) {
        if ass.posture != Posture::Defend {
            return 0.0;
        }
        let loss = ass.value(g, u) - lv as f64;
        let share = (1.0f64).min(ass.killers as f64 / ass.safe.len().max(1) as f64);
        let wait = if v.coming || off("p15") { 1.0 } else { 0.4 };
        return -(loss.max(0.0)) * share * wait;
    }
    let f = match ass.posture {
        Posture::Race => if off("p8") { 0.5 } else { 0.75 },
        Posture::Flip => 1.0,
        Posture::Defend => 0.5,
    };
    f * lv as f64
}

fn effect2(g: &Game, p: u8, a: &Action, ass: &Assessment, has_quest: bool) -> f64 {
    let o = 1 - p;
    let Some(h) = after_aimed(g, a) else { return 0.0 };
    let mut gone_them = 0.0;
    for v in g.chars(o) {
        if h.c(v).zone != Zone::Play {
            gone_them += ass.value(g, v);
        }
    }
    let mut gone_us = 0.0;
    for v in g.chars(p) {
        if h.c(v).zone != Zone::Play {
            gone_us += ass.value(g, v);
        }
    }
    let mut x = gone_them * (if ass.posture == Posture::Defend { 1.3 } else { 1.0 }) - gone_us;
    let base = g.pl(p).hand.len() as i64 - if matches!(a, Action::Play(_) | Action::Sing(..)) { 1 } else { 0 };
    if has_quest && h.pl(p).hand.len() as i64 > base {
        x += 0.3;
    }
    x.min(6.0).max(-6.0)
}

/// principles.ink_choice
pub enum InkChoice {
    Skip,
    Force(Vec<Action>),
    Ink(Vec<Action>),
}

pub fn ink_choice(g: &Game, p: u8, mut inks: Vec<Action>, actions: &[Action]) -> InkChoice {
    let hand = &g.pl(p).hand;
    let own = own_turn(g, p);
    let has_rest = actions.iter().any(|a| !matches!(a, Action::Ink(_)));
    if (4..=6).contains(&own) && hand.len() == 1 && has_rest {
        return InkChoice::Skip;
    }
    let cheap = hand.iter().filter(|&&u| g.c(u).d.cost <= 2).count();
    if cheap >= 3 {
        let keep: Vec<Action> =
            inks.iter().filter(|a| matches!(a, Action::Ink(u) if g.c(*u).d.cost < 5)).cloned().collect();
        if !keep.is_empty() {
            inks = keep;
        }
    }
    let lead = g.pl(p).lore - g.pl(1 - p).lore;
    if own >= 7 && lead <= -3 && hand.len() >= 3 {
        return InkChoice::Force(inks);
    }
    InkChoice::Ink(inks)
}

/// principles.mulligan_v2. Experiment switch LORCANA_MULL_V (Rust only) for Mulligan 2 on a working hand (2+ cheap
/// cards, 4+ inkables): "strict" sends back only 5+ cards, "cap2" / "cap3" at most 2 / 3 cards (most expensive
/// first); unset leaves the bot's own choice.
pub fn mulligan_v2(g: &Game, hand: &[Uid], back: Vec<Uid>) -> Vec<Uid> {
    let cheap = hand.iter().filter(|&&u| g.c(u).d.cost <= 2).count();
    let ink = hand.iter().filter(|&&u| g.c(u).d.inkable).count();
    let mut back = back;
    if cheap >= 2 && ink >= 4 {
        match std::env::var("LORCANA_MULL_V").as_deref() {
            Ok("cap2") => {
                // keep the bot's own choice, but send back at most 2 (the most expensive first)
                if back.len() > 2 {
                    let mut idx: Vec<usize> = (0..back.len()).collect();
                    idx.sort_by(|&a, &b| g.c(back[b]).d.cost.cmp(&g.c(back[a]).d.cost).then(a.cmp(&b)));
                    let keep: Vec<Uid> = idx[..2].iter().map(|&i| back[i]).collect();
                    back.retain(|u| keep.contains(u));
                }
            }
            Ok("cap3") => {
                if back.len() > 3 {
                    let mut idx: Vec<usize> = (0..back.len()).collect();
                    idx.sort_by(|&a, &b| g.c(back[b]).d.cost.cmp(&g.c(back[a]).d.cost).then(a.cmp(&b)));
                    let keep: Vec<Uid> = idx[..3].iter().map(|&i| back[i]).collect();
                    back.retain(|u| keep.contains(u));
                }
            }
            Ok("strict") => back.retain(|&u| g.c(u).d.cost >= 5),
            // default: Mulligan 2 left to the bot's own (duels.ink-like) choice. Sending back only 5+ cards from a
            // working hand cost Princess 3.6 points vs CODY and capping at 2-3 cards 0.7 (results/kriston-v2/)
            _ => {}
        }
    }
    let unink: Vec<Uid> = hand.iter().copied().filter(|&u| !g.c(u).d.inkable).collect();
    if !unink.is_empty() && unink.iter().all(|u| back.contains(u)) {
        let kept_ink = hand.iter().filter(|&&u| !back.contains(&u) && g.c(u).d.inkable).count();
        if kept_ink >= 4 {
            let mut keep = unink[0];
            for &u in &unink[1..] {
                if g.c(u).d.cost < g.c(keep).d.cost {
                    keep = u;
                }
            }
            back.retain(|&u| u != keep);
        }
    }
    back
}

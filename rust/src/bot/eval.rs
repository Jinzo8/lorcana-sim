//! The greedy evaluation (lorcana/ai.py `evaluate` and its helpers) with the default weights
//! (lorcana/eval_weights.json over ai.BASE_W), plus the two extra terms those weights switch on: the learned
//! win-chance model (lorcana/learned.py, learned_blend 0.5) and the soft combo value (lorcana/combo_value.py,
//! combo_value 0.5). Every float is computed in the same order as Python, so scores match bit for bit.

use crate::abilities as ab;
use crate::cards::CardType;
use crate::game::{Game, WIN_LORE};
use crate::state::{Uid, Zone};
use std::sync::OnceLock;

// ---- weights (DEFAULT_W): BASE_W updated by eval_weights.json
pub const LORE_H: f64 = 2.0;
pub const RACE: f64 = 6.0;
pub const OPP_MULT: f64 = 1.0;
pub const THREAT_AHEAD: f64 = 0.65;
pub const THREAT_BEHIND: f64 = 0.45;
pub const HAND: f64 = 0.8;
pub const SHIELD: f64 = 0.0;
pub const INK: f64 = 0.7;
pub const LORE_LIN: f64 = 3.0;
pub const LORE_SQ: f64 = 0.08;
pub const RACE_CAP: f64 = 4.0;
pub const RACE_FUTURE: f64 = 0.6;
pub const C_LORE: f64 = 1.6;
pub const C_STR: f64 = 0.35;
pub const C_WP: f64 = 0.3;
pub const C_COST: f64 = 0.25;
pub const INK_DROP: f64 = 0.4;
pub const INK_OVER7: f64 = 0.15;
pub const COMBO14: f64 = 1.0;
pub const COMBO_VALUE: f64 = 0.5;
pub const LEARNED_BLEND: f64 = 0.5;
/// ink_big 1: keep inking past 7 toward a big card in hand
pub const INK_BIG: bool = true;
pub const HUMAN_INK: f64 = 8.0;
pub const INK_VNET: f64 = 1.0;

/// ai.char_value(g, u, h)
pub fn char_value(g: &Game, u: Uid, h: f64) -> f64 {
    let c = g.c(u);
    let d = c.d;
    let remaining = (ab::willpower(g, u) - c.damage).max(0);
    (C_LORE + LORE_H * h) * ab::lore_value(g, u) as f64
        + C_STR * d.strength as f64
        + C_WP * remaining as f64
        + C_COST * d.cost as f64
}

/// ai.char_value_static(d)
pub fn char_value_static(d: &crate::cards::CardDef) -> f64 {
    if d.is_char() {
        return 1.6 * d.lore as f64 + 0.35 * d.strength as f64 + 0.35 * d.willpower as f64 + 0.2 * d.cost as f64;
    }
    1.0 + 0.3 * d.cost as f64
}

/// One opposing character that could challenge next turn (ai._attackers).
#[derive(Clone, Copy, Debug)]
pub struct Attacker {
    pub uid: Uid,
    /// evasive or alert
    pub reach: bool,
    pub dmg: i32,
    pub left: i32,
    pub resist: i32,
}

/// ai._attackers(g, o)
pub fn attackers(g: &Game, o: u8) -> Vec<Attacker> {
    let mut out = vec![];
    for a in g.chars(o) {
        let ac = g.c(a);
        if ac.d.cant_challenge {
            continue;
        }
        out.push(Attacker {
            uid: a,
            reach: ab::has_evasive(g, a) || ac.d.alert,
            dmg: ab::challenge_damage(g, a, false) + ac.d.challenger,
            left: ab::willpower(g, a) - ac.damage,
            resist: ac.d.resist,
        });
    }
    out
}

/// ai.threatened(g, u, remaining, attackers, old). `assume_exerted`: judge u as if it were exerted (Python sets
/// c.exerted = True around the call).
pub fn threatened_ex(g: &Game, u: Uid, remaining: Option<i32>, atk: Option<&[Attacker]>, old: bool, assume_exerted: bool) -> bool {
    let c = g.c(u);
    if !c.exerted && !assume_exerted {
        return false;
    }
    if c.d.id == "11-195" {
        return false;
    }
    let remaining = remaining.unwrap_or_else(|| ab::willpower(g, u) - c.damage);
    let own;
    let atk = match atk {
        Some(a) => a,
        None => {
            own = attackers(g, Game::opp(c.owner));
            &own[..]
        }
    };
    if atk.is_empty() {
        return false;
    }
    let base_resist = c.d.resist + if c.d.id == "11-191" && g.pl(c.owner).hand.is_empty() { 2 } else { 0 };
    let mut guards: Vec<Uid> = vec![];
    if !old && !c.d.bodyguard {
        guards = g.chars(c.owner).into_iter().filter(|&b| b != u && g.c(b).exerted && g.c(b).d.bodyguard).collect();
    }
    let evasive = ab::has_evasive(g, u);
    let mut back: Option<i32> = None;
    let mut mine: Option<f64> = None;
    for a in atk {
        if evasive && !a.reach {
            continue;
        }
        if !guards.is_empty() && guards.iter().any(|&b| !ab::has_evasive(g, b) || a.reach) {
            continue;
        }
        if a.dmg - base_resist >= remaining {
            if old {
                return true;
            }
            let bk = *back.get_or_insert_with(|| ab::challenge_damage(g, u, false));
            if bk - a.resist < a.left {
                return true;
            }
            let m = *mine.get_or_insert_with(|| char_value(g, u, 0.0));
            if char_value(g, a.uid, 0.0) < m {
                return true;
            }
        }
    }
    false
}

pub fn threatened(g: &Game, u: Uid) -> bool {
    threatened_ex(g, u, None, None, false, false)
}

pub fn board_lore(g: &Game, p: u8) -> i32 {
    g.chars(p).iter().map(|&u| ab::lore_value(g, u)).sum()
}

fn toulouse_lock_value(g: &Game, p: u8) -> f64 {
    let o = Game::opp(p);
    if g.pl(o).no_actions_until != p as i8 {
        return 0.0;
    }
    let seen = g.pl(o).discard.iter().filter(|&&u| g.c(u).d.ctype == CardType::Action).count() as i32;
    seen.min(4) as f64 * 0.5
}

fn stone_by_day_penalty(g: &Game, p: u8) -> f64 {
    if g.pl(p).hand.len() < 3 || g.chars(p).iter().any(|&u| g.c(u).d.full_name() == "Angela - Night Warrior") {
        return 0.0;
    }
    py_sum(
        g.chars(p)
            .into_iter()
            .filter(|&u| g.c(u).exerted && g.c(u).d.text.to_uppercase().contains("STONE BY DAY"))
            .map(|u| 0.5 * char_value(g, u, 0.0)),
    )
}

/// Python's built-in sum() over floats (start 0): since 3.12 it adds with Neumaier compensation.
pub fn py_sum(it: impl IntoIterator<Item = f64>) -> f64 {
    let mut it = it.into_iter();
    let Some(x0) = it.next() else { return 0.0 };
    let mut f = 0.0 + x0;
    let mut c = 0.0f64;
    for x in it {
        let t = f + x;
        if f.abs() >= x.abs() {
            c += (f - t) + x;
        } else {
            c += (x - t) + f;
        }
        f = t;
    }
    if c != 0.0 && c.is_finite() {
        f += c;
    }
    f
}

/// ai.evaluate(g, p) (mover None: mid-turn, our exerted characters face the opponent's reply).
pub fn evaluate(g: &Game, p: u8) -> f64 {
    if g.ended {
        return match g.winner {
            Some(w) if w == p => 1e6,
            None => 0.0,
            _ => -1e6,
        };
    }
    let o = Game::opp(p);
    let (me, op) = (g.pl(p), g.pl(o));
    let lore_score = |l: i32| l as f64 * LORE_LIN + ((l * l) as f64) * LORE_SQ;
    let mut s = lore_score(me.lore) - lore_score(op.lore);
    let mine = g.chars(p);
    let theirs = g.chars(o);
    let lv_me: Vec<i32> = mine.iter().map(|&u| ab::lore_value(g, u)).collect();
    let lv_op: Vec<i32> = theirs.iter().map(|&u| ab::lore_value(g, u)).collect();
    let clock = |lore: i32, lv: &[i32]| -> f64 {
        let need = (WIN_LORE - lore).max(0);
        if need == 0 {
            0.0
        } else {
            need as f64 / (lv.iter().sum::<i32>() as f64 + RACE_FUTURE)
        }
    };
    let t_me = clock(me.lore, &lv_me);
    let t_op = clock(op.lore, &lv_op);
    s += RACE * (-RACE_CAP).max(RACE_CAP.min(t_op - t_me));
    let ahead = t_me < t_op - 1.0;
    let h = 0.0f64.max(4.0f64.min(t_me.min(t_op) - 1.0));
    let k_lore = C_LORE + LORE_H * h;
    // mover is None: the opponent moves next, our exerted characters are at risk
    let mut atk: Option<Vec<Attacker>> = None;
    let threat_mult = if ahead { THREAT_AHEAD } else { THREAT_BEHIND };
    for (&u, &lv) in mine.iter().zip(lv_me.iter()) {
        let c = g.c(u);
        let d = c.d;
        let wp = ab::willpower(g, u);
        let remaining = wp - c.damage;
        let kl = k_lore * lv as f64;
        let mut v = kl + C_STR * d.strength as f64 + C_WP * remaining.max(0) as f64 + C_COST * d.cost as f64;
        if c.exerted {
            let a = atk.get_or_insert_with(|| attackers(g, o));
            if threatened_ex(g, u, Some(remaining), Some(a), false, false) {
                v *= threat_mult;
            }
        }
        s += v;
    }
    for (&u, &lv) in theirs.iter().zip(lv_op.iter()) {
        let c = g.c(u);
        let d = c.d;
        let wp = ab::willpower(g, u);
        let remaining = wp - c.damage;
        let kl = k_lore * lv as f64;
        let mut v = kl + C_STR * d.strength as f64 + C_WP * remaining.max(0) as f64 + C_COST * d.cost as f64;
        if c.d.id == "11-195" && !c.used.has("extra_layers") {
            v += SHIELD;
        }
        s -= OPP_MULT * v;
    }
    for (q, sign) in [(p, 1.0), (o, -OPP_MULT)] {
        for &u in g.pl(q).play.iter() {
            let d = g.c(u).d;
            if d.ctype == CardType::Location {
                s += sign
                    * (C_LORE * ab::lore_value(g, u) as f64
                        + 0.15 * (ab::willpower(g, u) - g.c(u).damage) as f64
                        + 0.2 * d.cost as f64);
            } else if d.ctype == CardType::Item {
                s += sign * (0.5 + 0.25 * d.cost as f64);
            }
        }
    }
    s += INK_DROP * (me.ink_drops - op.ink_drops) as f64;
    s += HAND * me.hand.len() as f64 - HAND * op.hand.len() as f64;
    let ink = |n: usize| INK * (n.min(7)) as f64 + INK_OVER7 * (n.max(7) - 7) as f64;
    s += ink(me.inkwell.len());
    s -= ink(op.inkwell.len());
    s += COMBO_VALUE * combo_potential(g, p);
    s += COMBO14
        * (toulouse_lock_value(g, p) - toulouse_lock_value(g, o) - stone_by_day_penalty(g, p)
            + OPP_MULT * stone_by_day_penalty(g, o));
    s += LEARNED_BLEND * 10.0 * win_logit(g, p);
    s
}

// ---------------------------------------------------------------- learned.py
struct Learned {
    bias: f64,
    w: Vec<f64>,
    mean: Vec<f64>,
    std: Vec<f64>,
}

fn learned() -> &'static Learned {
    static M: OnceLock<Learned> = OnceLock::new();
    M.get_or_init(|| {
        let v: serde_json::Value = serde_json::from_str(include_str!("../../../lorcana/learned_weights.json")).unwrap();
        let fl = |k: &str| -> Vec<f64> {
            v[k].as_array().map(|a| a.iter().map(|x| x.as_f64().unwrap()).collect()).unwrap_or_default()
        };
        Learned { bias: v["bias"].as_f64().unwrap(), w: fl("w"), mean: fl("mean"), std: fl("std") }
    })
}

/// learned._side(g, p): p's half of the learned model's features.
fn side(g: &Game, p: u8) -> [f64; 16] {
    let pl = g.pl(p);
    let chars = g.chars(p);
    let (mut lore_board, mut strength, mut will, mut ready, mut evasive, mut guard, mut big) = (0, 0, 0, 0, 0, 0, 0);
    let mut at_risk = 0.0f64;
    let mut atk: Option<Vec<Attacker>> = None;
    for &u in chars.iter() {
        let c = g.c(u);
        let lv = ab::lore_value(g, u);
        lore_board += lv;
        strength += ab::strength(g, u, false);
        let wp = ab::willpower(g, u);
        will += (wp - c.damage).max(0);
        if !c.exerted {
            ready += 1;
        } else {
            let a = atk.get_or_insert_with(|| attackers(g, Game::opp(p)));
            if threatened_ex(g, u, Some(wp - c.damage), Some(a), true, false) {
                at_risk += lv as f64 + 0.25 * c.d.cost as f64;
            }
        }
        if ab::has_evasive(g, u) {
            evasive += lv;
        }
        if ab::has_bodyguard(g, u) {
            guard += 1;
        }
        if c.d.cost >= 5 {
            big += 1;
        }
    }
    let need = (WIN_LORE - pl.lore).max(0);
    let clock = if need != 0 { 10.0f64.min(need as f64 / (lore_board as f64 + 0.6)) } else { 0.0 };
    let n_ink = pl.inkwell.len() as i32;
    [
        pl.lore as f64,
        (pl.lore - 14).max(0) as f64,
        lore_board as f64,
        chars.len() as f64,
        strength as f64,
        will as f64,
        ready as f64,
        at_risk,
        evasive as f64,
        guard as f64,
        big as f64,
        pl.hand.len() as f64,
        n_ink.min(7) as f64,
        (n_ink - 7).max(0) as f64,
        clock,
        (5 - pl.deck.len() as i32).max(0) as f64,
    ]
}

const CLOCK: usize = 14;

/// learned.features(g, p): me-minus-opponent differences, who moves next, the race-clock gap.
pub fn learned_features(g: &Game, p: u8) -> Vec<f64> {
    let a = side(g, p);
    let b = side(g, Game::opp(p));
    let mut f: Vec<f64> = a.iter().zip(b.iter()).map(|(x, y)| x - y).collect();
    let me_to_move = if g.active == p { 1.0 } else { -1.0 };
    let gap = (-4.0f64).max(4.0f64.min(b[CLOCK] - a[CLOCK]));
    f.push(me_to_move);
    f.push(gap);
    f.push(me_to_move * gap);
    f
}

/// learned.win_logit(g, p)
pub fn win_logit(g: &Game, p: u8) -> f64 {
    let m = learned();
    let mut f = learned_features(g, p);
    if !m.mean.is_empty() {
        for (i, x) in f.iter_mut().enumerate() {
            *x = (*x - m.mean[i]) / m.std[i];
        }
    }
    m.bias + py_sum(m.w.iter().zip(f.iter()).map(|(a, b)| a * b))
}

// ---------------------------------------------------------------- combo_value.py
const OLAF: &str = "11-122";
const LEVIATHAN: &str = "12-125";
const RETRO: &str = "11-100";

fn comb(n: i64, k: i64) -> f64 {
    // exact for the small numbers here (n <= 60, k <= 3), as Python's integer math.comb
    if k < 0 || k > n {
        return 0.0;
    }
    let mut r: i128 = 1;
    for i in 0..k {
        r = r * (n - i) as i128 / (i + 1) as i128;
    }
    r as f64
}

fn p_draw(copies: i64, deck: i64, draws: i64) -> f64 {
    if copies <= 0 || draws <= 0 || deck <= 0 {
        return 0.0;
    }
    let draws = draws.min(deck);
    1.0 - comb(deck - copies, draws) / comb(deck, draws)
}

fn is_body(d: &crate::cards::CardDef) -> bool {
    d.is_char() && d.cost >= 8 && d.id != LEVIATHAN
}

fn wipe_payoff(g: &Game, p: u8) -> f64 {
    let o = 1 - p;
    let mut items: Vec<(f64, i32)> = g.chars(o).iter().map(|&u| (char_value(g, u, 0.0), ab::strength(g, u, false).max(0))).collect();
    items.sort_by(|a, b| (-a.0 / (a.1 as f64 + 0.5)).partial_cmp(&(-b.0 / (b.1 as f64 + 0.5))).unwrap());
    let mut left = 10;
    let mut out = 0.0;
    for (v, s) in items {
        if s <= left && v > 0.0 {
            out += v;
            left -= s;
        }
    }
    out
}

/// combo_value.potential(g, p, char_value)
pub fn combo_potential(g: &Game, p: u8) -> f64 {
    let pl = g.pl(p);
    if g.chars(1 - p).is_empty() {
        return 0.0;
    }
    let id = |u: &Uid| g.c(*u).d.id;
    let hand: Vec<&str> = pl.hand.iter().map(id).collect();
    let play: Vec<&str> = pl.play.iter().map(id).collect();
    if play.contains(&LEVIATHAN) {
        return 0.0;
    }
    let deck: Vec<&str> = pl.deck.iter().map(id).collect();
    if !hand.contains(&LEVIATHAN) && !deck.contains(&LEVIATHAN) {
        return 0.0;
    }
    let n = deck.len() as i64;
    let ink_now = pl.inkwell.len() as i64;
    let actions_disc = pl.discard.iter().filter(|&&u| g.c(u).d.ctype == CardType::Action).count() as i32;
    let olaf_cost = (9 - actions_disc).max(0);
    let lev_missing = !hand.contains(&LEVIATHAN);
    let count = |c: &str| deck.iter().filter(|x| **x == c).count() as i64;
    let body_cost = |d: &crate::cards::CardDef| if d.id == OLAF { olaf_cost } else { d.cost };
    let bodies_deck = pl.deck.iter().filter(|&&u| is_body(g.c(u).d)).count() as i64;
    let in_play = pl.play.iter().any(|&u| is_body(g.c(u).d));
    let hand_bodies: Vec<i32> = pl.hand.iter().filter(|&&u| is_body(g.c(u).d)).map(|&u| body_cost(g.c(u).d)).collect();
    let mut best = [0.0f64; 4];
    for t in 1..=3i64 {
        let mut pr = 1.0;
        if lev_missing {
            pr *= p_draw(count(LEVIATHAN), n, t);
        }
        let dev_in = play.contains(&RETRO);
        let dev_cost = if dev_in { 0 } else { 3 };
        let p_dev_piece = if dev_in || hand.contains(&RETRO) { 1.0 } else { p_draw(count(RETRO), n, t) };
        let (o_cost, p_body) = if in_play {
            (0, 1.0)
        } else if !hand_bodies.is_empty() {
            (*hand_bodies.iter().min().unwrap(), 1.0)
        } else {
            (olaf_cost, p_draw(bodies_deck, n, t))
        };
        let need = if t == 1 { dev_cost + o_cost + 1 } else { dev_cost.max(o_cost + 1).max(1) } as i64;
        let p_dev = if ink_now + t >= need { pr * p_dev_piece * p_body } else { 0.0 };
        let p_hard = if ink_now + t >= 10 { pr } else { 0.0 };
        best[t as usize] = p_dev.max(p_hard).max(best[t as usize - 1]);
    }
    let pay = wipe_payoff(g, p);
    if pay <= 0.0 {
        return 0.0;
    }
    let mut out = 0.0;
    let mut disc = 1.0;
    for t in 1..=3 {
        out += (best[t] - best[t - 1]) * disc;
        disc *= 0.75;
    }
    out * pay * 0.85
}

/// Python: g.c(u).zone == "play"
pub fn in_play(g: &Game, u: Uid) -> bool {
    g.c(u).zone == Zone::Play
}

// ---------------------------------------------------------------- STARSCREEN
/// STARSCREEN's principle terms (lorcana/ai.py evaluate's p_* weights and its other weight changes, lorcana/bots.py),
/// added to `evaluate` as a delta for the search leaf (`leaf: "starscreen"`). The Python STARSCREEN also runs the
/// strategy context (role/wipe/hwm/stage) that this port's `evaluate` doesn't have, so the two agree in spirit,
/// not bit for bit.
pub const SS_BODIES: f64 = 1.0;
pub const SS_CLOCK: f64 = 1.5;
pub const SS_ROLE: f64 = 0.5;
pub const SS_THREAT: f64 = 0.6;
pub const SS_RESERVE: f64 = 1.0;
pub const SS_THREAT_AHEAD: f64 = 0.5;
pub const SS_THREAT_BEHIND: f64 = 0.35;
pub const SS_HAND_EARLY: f64 = 0.4;
pub const SS_HAND_LATE: f64 = 1.4;
pub const SS_C_COST: f64 = 0.4;

pub fn starscreen_delta(g: &Game, p: u8) -> f64 {
    if g.ended {
        return 0.0;
    }
    let o = Game::opp(p);
    let (me, op) = (g.pl(p), g.pl(o));
    let mine = g.chars(p);
    let theirs = g.chars(o);
    let lv_me: Vec<i32> = mine.iter().map(|&u| ab::lore_value(g, u)).collect();
    let lv_op: Vec<i32> = theirs.iter().map(|&u| ab::lore_value(g, u)).collect();
    let rate_me = lv_me.iter().sum::<i32>() as f64;
    let rate_op = lv_op.iter().sum::<i32>() as f64;
    let clock = |lore: i32, r: f64| {
        let need = (WIN_LORE - lore).max(0);
        if need == 0 { 0.0 } else { need as f64 / (r + RACE_FUTURE) }
    };
    let (t_me, t_op) = (clock(me.lore, rate_me), clock(op.lore, rate_op));
    let ahead = t_me < t_op - 1.0;
    let h = 0.0f64.max(4.0f64.min(t_me.min(t_op) - 1.0));
    let mut s = 0.0;
    // 2 clocks, 6/8 role: lore per turn on board, the side deciding the race weighed more
    let k_me = if t_me < t_op - 0.5 { 1.0 + SS_ROLE } else { 1.0 };
    let k_op = if t_me > t_op + 0.5 { 1.0 + SS_ROLE } else { 1.0 };
    s += SS_CLOCK * (k_me * rate_me - OPP_MULT * k_op * rate_op);
    // 3 threat = lore per turn x turns it keeps questing
    s -= OPP_MULT * SS_THREAT * (1.0 + h) * rate_op;
    // 1, 4 initiative and clean exchanges: body count
    s += SS_BODIES * (mine.len() as f64 - theirs.len() as f64);
    // 5 quests are bets: exerted characters they can banish profitably count for less than in `evaluate`
    let atk = attackers(g, o);
    let k_lore = C_LORE + LORE_H * h;
    let (old_m, new_m) = if ahead { (THREAT_AHEAD, SS_THREAT_AHEAD) } else { (THREAT_BEHIND, SS_THREAT_BEHIND) };
    for (&u, &lv) in mine.iter().zip(lv_me.iter()) {
        let c = g.c(u);
        if !c.exerted {
            continue;
        }
        let remaining = ab::willpower(g, u) - c.damage;
        if threatened_ex(g, u, Some(remaining), Some(&atk), false, false) {
            let d = c.d;
            let v = k_lore * lv as f64 + C_STR * d.strength as f64 + C_WP * remaining.max(0) as f64 + C_COST * d.cost as f64;
            s -= (old_m - new_m) * v;
        }
    }
    // 7 on time: hand worth less early, more late; board cost counts more
    for (q, sign) in [(me, 1.0), (op, -1.0)] {
        let w = if q.inkwell.len() < 5 { SS_HAND_EARLY } else { SS_HAND_LATE };
        s += sign * (w - HAND) * q.hand.len() as f64;
    }
    let cost = |v: &[Uid]| v.iter().map(|&u| g.c(u).d.cost as f64).sum::<f64>();
    s += (SS_C_COST - C_COST) * (cost(&mine) - OPP_MULT * cost(&theirs));
    // 9 reserve: a character no single challenger can banish, and a card in hand
    let best = atk.iter().map(|a| a.dmg).max().unwrap_or(0);
    let sturdy = mine.iter().any(|&u| ab::willpower(g, u) - g.c(u).damage + g.c(u).d.resist > best);
    s += SS_RESERVE * ((sturdy as i32) as f64 + if me.hand.is_empty() { 0.0 } else { 0.5 });
    s
}

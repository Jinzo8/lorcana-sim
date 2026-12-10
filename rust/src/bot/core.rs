//! Shared principles for KRISTON and STARSCREEN (Hayden, 2026-12-10): the parts of docs/fundamentals.md that
//! helped at every weight in the KRISTON v2 tests (results/kriston-v2/), as one module the two bots share.
//! Every other bot is unchanged (BotConfig.core = 0). Python: lorcana/core_principles.py (without conditions).
//!
//!   Ink 1-2      when to ink past the usual stop and when to keep the last card; which card to ink
//!   11           a play that covers new opposing questers (could banish them next turn): +0.3 each
//!   12           turn order: a quest by a character that has a good challenge to make first -0.5; an action,
//!                song or ability that draws before we quest +0.3; payoff conditions (bot/conditions.rs): a
//!                payoff spent with its condition false -6 nats, a move that makes a waiting payoff's condition
//!                true +3 (Rust only)
//!
//! bonuses() is in lore units (multiplied by BotConfig.core, a logit per lore like `principles`); cond_logits()
//! is already in nats. LORCANA_PV_OFF=ink,p11,p12,cond turns parts off for experiments.

use super::principles::{after, after_aimed, can_banish, develops, exchange, off, own_turn, Assessment, Posture};
use crate::abilities as ab;
use crate::game::{Action, Game};
use crate::state::Uid;

const WIN_LORE: i32 = 20;

/// The shared principles' nudge for every action, in lore units. `ass`: the caller's version-2 assessment if it
/// has one (KRISTON); otherwise one is made here (STARSCREEN).
pub fn bonuses(g: &Game, p: u8, actions: &[Action], ass: Option<&Assessment>) -> Vec<f64> {
    let own;
    let ass = match ass {
        Some(a) if a.v2.is_some() => a,
        _ => {
            own = Assessment::make(g, p, 2);
            &own
        }
    };
    let v = ass.v2.as_ref().unwrap();
    let o = 1 - p;
    let mut best_ch: Vec<(Uid, f64)> = Vec::new();
    if !off("p12") {
        for a in actions {
            if let Action::Challenge(att, dfn) = a {
                let x = exchange(g, *att, *dfn, a, ass);
                match best_ch.iter_mut().find(|e| e.0 == *att) {
                    Some(e) => e.1 = e.1.max(x),
                    None => best_ch.push((*att, (-99.0f64).max(x))),
                }
            }
        }
    }
    let has_quest = actions.iter().any(|a| matches!(a, Action::Quest(_)));
    let mut out = Vec::with_capacity(actions.len());
    for a in actions {
        let b = match a {
            Action::Quest(u) => {
                let lv = ab::lore_value(g, *u);
                let me = g.pl(p).lore;
                let rate: i32 = g.chars(p).iter().map(|&x| ab::lore_value(g, x)).sum();
                let bc = best_ch.iter().find(|e| e.0 == *u).map(|e| e.1).unwrap_or(-99.0);
                if lv == 0 || me + lv >= WIN_LORE || me + rate >= WIN_LORE {
                    0.0
                } else if ass.posture != Posture::Flip && bc > 0.5 {
                    -0.5 // 12: settle the fight before committing this body to lore
                } else {
                    0.0
                }
            }
            _ if develops(g, a) => {
                if off("p11") {
                    0.0
                } else if let Some(h) = after(g, a) {
                    let cov = h.chars(o).iter().filter(|&&x| ab::lore_value(&h, x) != 0 && can_banish(&h, x, p)).count();
                    0.3 * (cov as f64 - v.covered as f64).max(0.0)
                } else {
                    0.0
                }
            }
            Action::Play(_) | Action::Sing(..) | Action::Ability(..) | Action::GenAbility(..) => {
                if off("p12") || !has_quest {
                    0.0
                } else if let Some(h) = after_aimed(g, a) {
                    let base = g.pl(p).hand.len() as i64 - if matches!(a, Action::Play(_) | Action::Sing(..)) { 1 } else { 0 };
                    if h.pl(p).hand.len() as i64 > base {
                        0.3 // 12: draw first, information before committing
                    } else {
                        0.0
                    }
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

/// 12 (payoffs): bot/conditions.rs at 6 nats a payoff spent with its condition false, times `w`.
pub fn cond_logits(g: &Game, p: u8, actions: &[Action], w: f64) -> Vec<f64> {
    if off("cond") {
        return vec![0.0; actions.len()];
    }
    super::conditions::logits(g, p, actions, 6.0 * w)
}

/// Ink 1 and 2 (python: core_principles.ink_choice)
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


//! lorcana/fundamentals.py: the six principles from the fundamentals study as move nudges (MOOO's `fund`) and as a
//! position score (ZACH-style evaluations). Every score is in lore-equivalents; the caller multiplies by its weight.
//! Arithmetic follows the Python line by line so the sums match to the last bit.

use crate::abilities as ab;
use crate::cards::CardType;
use crate::game::{Action, Game, WIN_LORE};
use crate::state::Uid;

pub const HORIZON: f64 = 3.0;
pub const CLOCK: f64 = 1.5;
pub const CARD: f64 = 1.0;

/// Lore per turn q's board makes if every character quests (principle 2).
pub fn rate(g: &Game, q: u8) -> i32 {
    g.chars(q)
        .into_iter()
        .filter(|&u| ab::can_quest(g, u) && !ab::has_reckless(g, u))
        .map(|u| ab::lore_value(g, u))
        .sum()
}

/// Turns until q reaches 20 at its current board rate. 99 for a board that scores nothing.
pub fn clock(g: &Game, q: u8) -> i32 {
    let need = (WIN_LORE - g.pl(q).lore) as f64 - 0.0;
    if need <= 0.0 {
        return 0;
    }
    let r = rate(g, q);
    if r <= 0 {
        99
    } else {
        (need / r as f64).ceil() as i32
    }
}

fn can_hit(g: &Game, att: Uid, tgt: Uid) -> bool {
    if g.c(att).d.cant_challenge || !ab::can_challenge(g, att) {
        return false;
    }
    if ab::has_evasive(g, tgt) && !(ab::has_evasive(g, att) || ab::has_alert(g, att)) {
        return false;
    }
    ab::can_be_challenged(g, tgt, Some(att))
}

pub fn kills(g: &Game, att: Uid, tgt: Uid, dmg_taken: i32, challenging: bool) -> bool {
    if g.c(tgt).tmp.get("shield") != 0 {
        return false;
    }
    let d = (ab::challenge_damage(g, att, challenging) - ab::resist(g, tgt)).max(0);
    d >= ab::willpower(g, tgt) - g.c(tgt).damage - dmg_taken
}

/// The opponent's characters that could cleanly banish u next turn if u is exerted (principle 5).
pub fn threats(g: &Game, u: Uid, dmg_taken: i32) -> Vec<Uid> {
    let o = Game::opp(g.c(u).owner);
    let mut out = vec![];
    for a in g.chars(o) {
        if can_hit(g, a, u) && kills(g, a, u, dmg_taken, true) {
            let back = (ab::challenge_damage(g, u, false) - ab::resist(g, a)).max(0);
            if back < ab::willpower(g, a) - g.c(a).damage {
                out.push(a);
            }
        }
    }
    out
}

pub fn threatened(g: &Game, u: Uid, dmg_taken: i32) -> bool {
    !threats(g, u, dmg_taken).is_empty()
}

/// Principle 3: lore per turn x turns it stays alive, plus the card.
pub fn worth(g: &Game, u: Uid, safe: Option<bool>) -> f64 {
    let safe = safe.unwrap_or_else(|| !threatened(g, u, 0));
    let q = g.c(u).owner;
    let turns = if safe { HORIZON } else { 1.0 };
    let turns = turns.min(clock(g, Game::opp(q)).max(1) as f64);
    ab::lore_value(g, u) as f64 * turns + CARD
}

/// Principle 4: what the challenge costs them minus what it costs us.
pub fn challenge_value(g: &Game, _p: u8, att: Uid, tgt: Uid) -> f64 {
    let k = kills(g, att, tgt, 0, true);
    let back = (ab::challenge_damage(g, tgt, false) - ab::resist(g, att)).max(0);
    let dies = back >= ab::willpower(g, att) - g.c(att).damage;
    let mut v = 0.0;
    if k {
        v += worth(g, tgt, None);
    } else {
        v += 0.15 * ab::lore_value(g, tgt) as f64;
    }
    if dies {
        v -= worth(g, att, None);
    } else if threatened(g, att, back) {
        v -= 0.5 * worth(g, att, Some(false));
    }
    if g.is_dry(att) && ab::can_quest(g, att) && !ab::has_reckless(g, att) {
        v -= ab::lore_value(g, att) as f64;
    }
    v
}

/// fundamentals.logits(g, p, actions, w) with all six principles (Q5 = 0: principle 5's quest penalty is off).
pub fn logits(g: &Game, p: u8, actions: &[Action], w: f64) -> Vec<f64> {
    let o = Game::opp(p);
    let (mine, theirs) = (clock(g, p), clock(g, o));
    let race = (theirs - mine).min(2).max(-2);
    let behind_lore = g.pl(p).lore < g.pl(o).lore;
    let can_play = actions.iter().any(|a| matches!(a, Action::Play(_) | Action::Shift(..) | Action::Sing(..)));
    let ink = g.ink_available(p);
    let mut out = Vec::with_capacity(actions.len());
    for a in actions {
        let mut s = 0.0f64;
        match a {
            Action::End => {
                if can_play && ink > 0 {
                    s -= 0.5 + 0.25 * ink.min(4) as f64;
                }
            }
            Action::Play(u) | Action::Shift(u, ..) => {
                if g.c(*u).d.is(CardType::Character) {
                    s += 0.25;
                }
            }
            Action::Quest(u) => {
                let u = *u;
                let lv = ab::lore_value(g, u);
                if g.pl(p).lore + lv >= WIN_LORE {
                    out.push(0.0);
                    continue;
                }
                let safe = !threatened(g, u, 0);
                s += 0.3 * race as f64 * lv as f64;
                if safe && (race >= 0 || behind_lore) && rate(g, p) >= rate(g, o) {
                    s += 0.5 * lv as f64;
                }
            }
            Action::Challenge(att, tgt) => {
                let (att, tgt) = (*att, *tgt);
                s += 0.5 * challenge_value(g, p, att, tgt);
                let k = kills(g, att, tgt, 0, true);
                if k {
                    let cleared: i32 = g
                        .chars(p)
                        .into_iter()
                        .filter(|&u| u != att && !g.c(u).exerted && g.is_dry(u) && threats(g, u, 0) == [tgt])
                        .map(|u| ab::lore_value(g, u))
                        .sum();
                    s += 0.5 * cleared as f64;
                }
                if k {
                    s += 0.3 * (-race).max(0) as f64 * ab::lore_value(g, tgt) as f64;
                }
            }
            _ => {}
        }
        out.push(w * s);
    }
    out
}

/// fundamentals.position(g, p, mover): the principles as a position score for p (mover None = the opponent).
pub fn position(g: &Game, p: u8, mover: Option<u8>) -> f64 {
    let o = Game::opp(p);
    let nxt = mover.unwrap_or(o);
    let mut s = CLOCK * (clock(g, o) - clock(g, p)).min(3).max(-3) as f64;
    for (q, sign) in [(p, 1.0), (o, -1.0)] {
        let other = clock(g, Game::opp(q));
        for u in g.chars(q) {
            let at_risk = q != nxt && g.c(u).exerted && threatened(g, u, 0);
            let turns = (if at_risk { 1.0 } else { HORIZON }).min(other.max(1) as f64);
            s += sign * (ab::lore_value(g, u) as f64 * turns + CARD);
        }
    }
    s
}

//! Focus fire: two challenges on one target that neither makes alone (results/spectate-2026-12-10).
//!
//! Strong players often send two characters into one opposing character or location: the first hit does not
//! banish it, the second does. Judged one move at a time the first challenge looks like a loss, and the rollout
//! bot rarely finds the follow-up, so the search almost never plays it (humans: 16 turns of 252, the bot's line:
//! 4 of those). `gangs` lists the best such pairs; the search (`SearchConfig::focus`) offers each as a two-move
//! line, and its rollouts, not a threshold here, decide whether it is played.

use super::control;
use super::greedy::Greedy;
use crate::abilities as ab;
use crate::game::{Action, Game};
use crate::state::{Uid, Zone};

/// What removing `t` is worth to p: its `worth`, and for a location the lore it gives plus one for its ability
/// (Merlin's Shop and Smithy draws a card every turn and quests for nothing).
fn target_worth(g: &Game, t: Uid) -> f64 {
    let c = g.c(t);
    if c.d.is_char() {
        control::worth(g, t)
    } else {
        let lore = ab::lore_value(g, t).max(0) as f64;
        lore * control::HORIZON + if c.d.abilities.is_empty() { 0.0 } else { 2.0 } + 0.5
    }
}

/// Up to `keep` pairs (first challenge, second challenge) on one target: the first does not banish it, the
/// second does (checked by making the first on a copy), and the target is worth more than either attacker the pair
/// loses. Best gain first.
pub fn gangs(g: &Game, p: u8, acts: &[Action], keep: usize) -> Vec<(Action, Action)> {
    if g.active != p || g.ended {
        return vec![];
    }
    let mut out: Vec<(f64, Action, Action)> = vec![];
    for a in acts {
        let Action::Challenge(a1, t) = *a else { continue };
        if control::kills(g, a1, t) {
            continue;
        }
        let gain0 = target_worth(g, t);
        let lost1 = if control::kills_back(g, a1, t) { control::worth(g, a1) } else { 0.0 };
        if gain0 <= lost1 {
            continue;
        }
        let mut h = g.clone_with(Greedy::default().sim_pols(p, false));
        if h.do_action(a).is_err() || h.ended || h.active != p || h.c(t).zone != Zone::Play {
            continue;
        }
        for b in h.legal_actions() {
            let Action::Challenge(a2, t2) = b else { continue };
            if t2 != t || a2 == a1 || !control::kills(&h, a2, t) {
                continue;
            }
            let lost2 = if control::kills_back(&h, a2, t) { control::worth(&h, a2) } else { 0.0 };
            // loose on purpose: the rollouts judge the trade; only pairs that throw away more than they take are cut
            if lost2 >= gain0 {
                continue;
            }
            let gain = gain0 - 0.5 * (lost1 + lost2);
            if gain > 0.0 {
                out.push((gain, a.clone(), b.clone()));
            }
        }
    }
    out.sort_by(|x, y| y.0.partial_cmp(&x.0).unwrap());
    // one pair per target
    let mut res: Vec<(Action, Action)> = vec![];
    for (_, a, b) in out {
        let tgt = |x: &Action| if let Action::Challenge(_, t) = x { *t } else { 0 };
        if res.iter().any(|(x, _)| tgt(x) == tgt(&a)) {
            continue;
        }
        res.push((a, b));
        if res.len() >= keep {
            break;
        }
    }
    res
}

/// Three on one (spectated games, 2026-12-11: three attackers into Judy Hopps - Day Camp Instructor, a target no
/// pair could banish): the best line of three challenges on one target where only the third banishes it, for
/// targets no pair of `gangs` reaches, worth more than half of what the three attackers lose. At most `keep` lines,
/// one per target.
pub fn triples(g: &Game, p: u8, acts: &[Action], keep: usize) -> Vec<Vec<Action>> {
    if keep == 0 || g.active != p || g.ended {
        return vec![];
    }
    let paired: Vec<Uid> = gangs(g, p, acts, usize::MAX)
        .iter()
        .filter_map(|(a, _)| if let Action::Challenge(_, t) = a { Some(*t) } else { None })
        .collect();
    let chal = |h: &Game, a: &Action| -> Option<Game> {
        let mut h = h.clone_with(Greedy::default().sim_pols(p, false));
        (h.do_action(a).is_ok() && !h.ended && h.active == p).then_some(h)
    };
    let lost = |h: &Game, a: Uid, t: Uid| if control::kills_back(h, a, t) { control::worth(h, a) } else { 0.0 };
    let mut out: Vec<(f64, Uid, Vec<Action>)> = vec![];
    for a in acts {
        let Action::Challenge(a1, t) = *a else { continue };
        if paired.contains(&t) || control::kills(g, a1, t) || out.iter().any(|x| x.1 == t) {
            continue;
        }
        let gain0 = target_worth(g, t);
        let l1 = lost(g, a1, t);
        let Some(h1) = chal(g, a) else { continue };
        if h1.c(t).zone != Zone::Play {
            continue;
        }
        let mut best: Option<(f64, Vec<Action>)> = None;
        for b in h1.legal_actions() {
            let Action::Challenge(a2, t2) = b else { continue };
            if t2 != t || a2 == a1 || control::kills(&h1, a2, t) {
                continue;
            }
            let l2 = lost(&h1, a2, t);
            let Some(h2) = chal(&h1, &b) else { continue };
            if h2.c(t).zone != Zone::Play {
                continue;
            }
            for c in h2.legal_actions() {
                let Action::Challenge(a3, t3) = c else { continue };
                if t3 != t || a3 == a1 || a3 == a2 || !control::kills(&h2, a3, t) {
                    continue;
                }
                let gain = gain0 - 0.5 * (l1 + l2 + lost(&h2, a3, t));
                if gain > 0.0 && best.as_ref().map_or(true, |x| gain > x.0) {
                    best = Some((gain, vec![a.clone(), b.clone(), c.clone()]));
                }
            }
        }
        if let Some((gain, line)) = best {
            out.push((gain, t, line));
        }
    }
    out.sort_by(|x, y| y.0.partial_cmp(&x.0).unwrap());
    out.into_iter().take(keep).map(|x| x.2).collect()
}

//! Turn lines: short sequences of moves this turn whose payoff a one-move ranking can't see, for any deck.
//!
//! The search (bot/search.rs) judges one move at a time and lets its rollout bot finish the turn, so a line whose
//! first step looks poor on its own (Malicious, Mean, and Scary before To Wither a Flower or Prince Phillip, a
//! cheap character before Judy Hopps' GOT YOU NOW, a singer's song before the sweeper it sets up) is only found
//! if the rollout bot happens to play the rest. The planner here walks the moves that set things up (plays,
//! songs, shifts, abilities, and challenges that banish or hit a damaged character) a few steps deep on a copy of
//! the game and returns the lines that swing the board by more than any single move does. The search adds each
//! as one more candidate and plays the whole line in that candidate's rollouts, so the leaf judge, not a
//! threshold here, decides whether the line is played.
//!
//! `pieces` is the other half: the cards of the best line available now or within `ahead` more ink, which the
//! search keeps out of the inkwell (holding a sweeper for the turn it comes online instead of inking it).
//!
//! Hidden information: the planner is given the copy the search ranks on (redealt under `hide`), reads only the
//! board and the mover's own hand, and lets the stand-in policies answer effect choices.

use std::collections::HashSet;

use super::control;
use super::greedy::Greedy;
use crate::game::{Action, Game};
use crate::state::{Uid, Zone};

#[derive(Clone, Debug)]
pub struct Line {
    pub steps: Vec<Action>,
    /// the board swing of the whole line, in lore-like units (control::worth)
    pub gain: f64,
}

#[derive(Clone, Debug)]
pub struct Plan {
    /// positions tried
    pub nodes: usize,
    /// moves per line
    pub depth: usize,
    /// a line must swing the board by at least this much
    pub min_gain: f64,
    /// and by this much more than the best single move, and than its moves made one by one
    pub edge: f64,
    /// lines returned at most
    pub keep: usize,
}

impl Default for Plan {
    fn default() -> Self {
        Plan { nodes: 300, depth: 5, min_gain: 3.0, edge: 1.5, keep: 2 }
    }
}

/// The card a move puts on the table from the hand.
fn played(a: &Action) -> Option<Uid> {
    match a {
        Action::Play(u) | Action::Shift(u, ..) | Action::Sing(u, _) => Some(*u),
        _ => None,
    }
}

/// The moves a line may use, most promising first: actions and songs, abilities, then characters (dearest first),
/// then challenges that banish or hit a damaged character.
fn branch(h: &Game, p: u8) -> Vec<Action> {
    let acts = h.legal_actions();
    let mut out: Vec<(i32, Action)> = vec![];
    let mut sung: HashSet<Uid> = HashSet::new();
    for a in acts {
        let rank = match &a {
            Action::Sing(u, _) => {
                if !sung.insert(*u) {
                    continue;
                }
                0
            }
            Action::Play(u) | Action::Shift(u, ..) => {
                let d = h.c(*u).d;
                if d.is_char() {
                    20 - d.cost.min(10)
                } else {
                    1
                }
            }
            Action::Ability(..) | Action::GenAbility(..) | Action::Boost(_) => 5,
            Action::Challenge(att, t) => {
                if !h.c(*t).d.is_char() || !(control::kills(h, *att, *t) || h.c(*t).damage > 0) {
                    continue;
                }
                30
            }
            _ => continue,
        };
        out.push((rank, a));
    }
    let _ = p;
    out.sort_by_key(|x| x.0); // stable
    out.truncate(10);
    out.into_iter().map(|x| x.1).collect()
}

fn sig(h: &Game, p: u8) -> (Vec<(Uid, bool, i32)>, Vec<Uid>, i32, usize) {
    let mut play: Vec<(Uid, bool, i32)> =
        h.pl(p).play.iter().chain(h.pl(1 - p).play.iter()).map(|&u| (u, h.c(u).exerted, h.c(u).damage)).collect();
    play.sort();
    let mut hand = h.pl(p).hand.clone();
    hand.sort();
    (play, hand, h.ink_available(p), h.pl(p).discard.len())
}

struct Walk<'a> {
    p: u8,
    cfg: &'a Plan,
    /// (card, its worth at the root)
    theirs: Vec<(Uid, f64)>,
    mine: Vec<(Uid, f64)>,
    lore0: [i32; 2],
    nodes: usize,
    seen: HashSet<(Vec<(Uid, bool, i32)>, Vec<Uid>, i32, usize)>,
    /// the swing of each single move from the root
    singles: Vec<(Action, f64)>,
    found: Vec<Line>,
}

impl Walk<'_> {
    /// The board swing for p between the root and h, in lore-like units: what the opponent lost minus what we
    /// lost, the lore that moved, and half the bodies we added.
    fn gain(&self, h: &Game) -> f64 {
        let p = self.p;
        let o = 1 - p;
        if h.ended {
            return if h.winner == Some(p) { 1e6 } else { -1e6 };
        }
        let gone = |v: &[(Uid, f64)]| -> f64 { v.iter().filter(|(u, _)| h.c(*u).zone != Zone::Play).map(|x| x.1).sum() };
        let new: f64 = h
            .chars(p)
            .into_iter()
            .filter(|u| !self.mine.iter().any(|m| m.0 == *u))
            .map(|u| control::worth(h, u))
            .sum();
        gone(&self.theirs) - gone(&self.mine) + 0.5 * new + (h.pl(p).lore - self.lore0[p as usize]) as f64
            - (h.pl(o).lore - self.lore0[o as usize]) as f64
    }

    fn dfs(&mut self, h: &Game, path: &mut Vec<Action>) {
        for a in branch(h, self.p) {
            if self.nodes >= self.cfg.nodes {
                return;
            }
            self.nodes += 1;
            let mut k = h.clone_with(Greedy::default().sim_pols(self.p, false));
            if k.do_action(&a).is_ok() && !k.ended {
                let _ = k.state_check();
            }
            let v = self.gain(&k);
            path.push(a);
            if path.len() == 1 {
                self.singles.push((path[0].clone(), v));
            } else if v >= self.cfg.min_gain {
                self.found.push(Line { steps: path.clone(), gain: v });
            }
            if !k.ended && path.len() < self.cfg.depth && self.seen.insert(sig(&k, self.p)) {
                self.dfs(&k, path);
            }
            path.pop();
        }
    }
}

fn walk(g: &Game, p: u8, cfg: &Plan) -> Vec<Line> {
    let o = 1 - p;
    let theirs: Vec<(Uid, f64)> = g.chars(o).into_iter().map(|u| (u, control::worth(g, u))).collect();
    if theirs.is_empty() {
        return vec![];
    }
    let mine: Vec<(Uid, f64)> = g.chars(p).into_iter().map(|u| (u, control::worth(g, u))).collect();
    let mut w = Walk {
        p,
        cfg,
        theirs,
        mine,
        lore0: [g.pl(0).lore, g.pl(1).lore],
        nodes: 0,
        seen: HashSet::new(),
        singles: vec![],
        found: vec![],
    };
    let root = g.clone_with(Greedy::default().sim_pols(p, false));
    w.dfs(&root, &mut vec![]);
    // a line is more than its moves made one by one: it must beat the best single move, and the sum of what its
    // moves swing on their own, by `edge` (a play and an unrelated challenge is not a line)
    let single = w.singles.iter().map(|x| x.1).fold(0.0, f64::max);
    let alone = |l: &Line| -> f64 {
        l.steps.iter().map(|a| w.singles.iter().find(|x| x.0 == *a).map_or(0.0, |x| x.1.max(0.0))).sum()
    };
    let mut lines: Vec<Line> =
        w.found.iter().filter(|l| l.gain >= single + cfg.edge && l.gain >= alone(l) + cfg.edge).cloned().collect();
    // the biggest swing first, the shorter line on a tie
    lines.sort_by(|a, b| b.gain.partial_cmp(&a.gain).unwrap().then(a.steps.len().cmp(&b.steps.len())));
    // one line per first move and per set of cards used
    let mut out: Vec<Line> = vec![];
    for l in lines {
        let mut cards: Vec<Uid> = l.steps.iter().filter_map(played).collect();
        cards.sort();
        let dup = out.iter().any(|x| {
            let mut c: Vec<Uid> = x.steps.iter().filter_map(played).collect();
            c.sort();
            c == cards || x.steps[0] == l.steps[0]
        });
        if !dup {
            out.push(l);
        }
        if out.len() >= cfg.keep {
            break;
        }
    }
    out
}

/// The lines p could start now: at least two moves, swinging the board by `min_gain` and by `edge` more than any
/// single move. Empty when it is not p's turn to act or the opponent has no characters.
pub fn plan(g: &Game, p: u8, cfg: &Plan) -> Vec<Line> {
    if g.active != p || g.ended {
        return vec![];
    }
    // a line needs two moves that put a card or an ability to work
    let n = g
        .legal_actions()
        .iter()
        .filter(|a| matches!(a, Action::Play(_) | Action::Shift(..) | Action::Sing(..) | Action::Ability(..) | Action::GenAbility(..)))
        .count();
    if n < 1 || g.pl(p).hand.len() + g.pl(p).play.len() < 2 {
        return vec![];
    }
    walk(g, p, cfg)
}

/// The hand cards of the best line p has with `extra` more ink this turn (0 = as things stand): the cards to keep
/// out of the inkwell. Judged against the board as it is now.
pub fn pieces(g: &Game, p: u8, extra: i32, cfg: &Plan) -> Vec<Uid> {
    best(g, p, extra, cfg).map(|b| b.1).unwrap_or_default()
}

/// The swing and the hand cards of the best line (or single banishing move) p has with `extra` more ink.
pub fn best(g: &Game, p: u8, extra: i32, cfg: &Plan) -> Option<(f64, Vec<Uid>)> {
    if g.active != p || g.ended {
        return None;
    }
    let mut h = g.clone_with(Greedy::default().sim_pols(p, false));
    h.plm(p).ink_drops += extra;
    let hand = g.pl(p).hand.clone();
    // single moves count here too: a sweeper that is one more ink away is worth holding on its own
    let one = Plan { edge: f64::NEG_INFINITY, ..cfg.clone() };
    let mut best: Option<(f64, Vec<Uid>)> = None;
    let o = 1 - p;
    let theirs: Vec<(Uid, f64)> = h.chars(o).into_iter().map(|u| (u, control::worth(&h, u))).collect();
    if theirs.is_empty() {
        return None;
    }
    for l in walk(&h, p, &one) {
        let cards: Vec<Uid> = l.steps.iter().filter_map(played).filter(|u| hand.contains(u)).collect();
        if !cards.is_empty() && best.as_ref().map_or(true, |b| l.gain > b.0) {
            best = Some((l.gain, cards));
        }
    }
    // the best single move that banishes something, if no line beats it
    for a in branch(&h, p) {
        let Some(u) = played(&a) else { continue };
        if !hand.contains(&u) {
            continue;
        }
        let mut k = h.clone_with(Greedy::default().sim_pols(p, false));
        if k.do_action(&a).is_ok() && !k.ended {
            let _ = k.state_check();
        }
        let v: f64 = theirs.iter().filter(|(t, _)| k.c(*t).zone != Zone::Play).map(|x| x.1).sum();
        if v >= cfg.min_gain && best.as_ref().map_or(true, |b| v > b.0) {
            best = Some((v, vec![u]));
        }
    }
    best
}

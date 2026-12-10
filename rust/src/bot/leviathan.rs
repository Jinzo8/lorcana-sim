//! lorcana/leviathan.py `combo_turn` in Rust: the Emerald/Ruby Leviathan plan's combo-turn search, for the human
//! bots with `er_plan` on ("<bot>-er", bot/roster.rs).
//!
//! Before its normal move the bot tries short lines of plays, songs, item abilities, one ink and challenges into
//! damaged characters on redealt copies of the game, and plays the first step of the best line that wipes a real
//! part of the opposing board this turn (Olaf -> Retro Evolution Device -> The Leviathan, hard-cast Leviathan,
//! Malicious, Mean, and Scary -> Prince Phillip, ...). The one-move ranking can't see these lines: every step but
//! the last looks poor on its own. Only our own cards and the public board are read: the copy redeals the
//! opponent's hand and our deck order first.
use std::collections::{HashMap, HashSet};

use super::eval::char_value;
use super::greedy::Greedy;
use super::hardrules::opp_threat;
use super::search::determinize;
use crate::cards::CardType;
use crate::game::{Action, Game};
use crate::rng::PyRandom;
use crate::state::Uid;

pub const OLAF: &str = "11-122";
pub const LEVIATHAN: &str = "12-125";
pub const RETRO: &str = "11-100";
pub const PHILLIP: &str = "9-73";
pub const MMS: &str = "10-97";

/// The actions a combo line may use, most promising first (leviathan._branch).
fn branch(h: &Game, p: u8, gr: &Greedy) -> Vec<Action> {
    let acts = h.legal_actions();
    let mut out: Vec<Action> = vec![];
    let mut sung: HashSet<Uid> = HashSet::new();
    for a in &acts {
        match a {
            Action::Challenge(_, t) => {
                let c = h.c(*t);
                if c.d.ctype == CardType::Character && c.damage > 0 {
                    out.push(a.clone());
                }
            }
            Action::Sing(u, _) => {
                if sung.insert(*u) {
                    out.push(a.clone());
                }
            }
            Action::Play(_) | Action::Shift(..) | Action::GenAbility(..) => out.push(a.clone()),
            _ => {}
        }
    }
    if !h.pl(p).inked {
        let inks: Vec<Action> = acts.iter().filter(|a| matches!(a, Action::Ink(_))).cloned().collect();
        if !inks.is_empty() {
            out.push(inks[gr.ink_pick(h, p, &inks)].clone());
        }
    }
    let key = |a: &Action| -> i32 {
        let u = match a {
            Action::Ink(_) => return 5,
            Action::Challenge(..) => return 2,
            Action::Play(u) | Action::Shift(u, ..) | Action::Sing(u, _) | Action::GenAbility(u, _) => *u,
            _ => return 6,
        };
        let d = h.c(u).d;
        match d.id {
            RETRO | LEVIATHAN => 0,
            PHILLIP | OLAF => 1,
            MMS => 2,
            _ if d.ctype == CardType::Action || d.cost <= 3 => 3,
            _ => 4,
        }
    };
    out.sort_by_key(key); // stable, like Python's sort
    out
}

fn sig(h: &Game, p: u8) -> String {
    let pl = h.pl(p);
    let mut hand: Vec<&str> = pl.hand.iter().map(|&u| h.c(u).d.id).collect();
    hand.sort();
    let mut play: Vec<(&str, bool)> = pl.play.iter().map(|&u| (h.c(u).d.id, h.c(u).exerted)).collect();
    play.sort();
    format!("{hand:?}|{play:?}|{}|{}|{}|{}", h.ink_available(p), pl.discarded_turn.min(2), pl.inked, h.chars(1 - p).len())
}

/// First action of the best short line this turn that wipes part of the opposing board, or None.
pub fn combo_turn(g: &Game, p: u8, actions: &[Action], seed: u64) -> Option<Action> {
    const BUDGET: usize = 500;
    const DEPTH: usize = 6;
    const MIN_GAIN: f64 = 5.0;
    let o = 1 - p;
    let theirs = g.chars(o);
    if theirs.is_empty() {
        return None;
    }
    let pl = g.pl(p);
    let ids: HashSet<&str> = pl.hand.iter().chain(pl.play.iter()).map(|&u| g.c(u).d.id).collect();
    let sweep = ids.contains(MMS) && g.chars(p).iter().any(|&u| !g.c(u).exerted);
    let lev = ids.contains(LEVIATHAN)
        && (ids.contains(RETRO) || pl.inkwell.len() as i32 + if pl.inked { 0 } else { 1 } >= 10);
    if !(lev || ids.contains(PHILLIP) || sweep) {
        return None;
    }
    let before: HashMap<Uid, f64> = theirs.iter().map(|&u| (u, char_value(g, u, 0.0))).collect();
    let mine: Vec<(Uid, f64)> = g.chars(p).iter().map(|&u| (u, char_value(g, u, 0.0))).collect();
    let lore0 = g.pl(o).lore;
    let total: f64 = before.values().sum();
    let urgent = opp_threat(g, p) >= 16;
    let gr = Greedy { simulating: true, ..Default::default() };
    let mut root = g.clone_with(gr.sim_pols(p, false));
    let mut rng = PyRandom::new(seed);
    determinize(&mut root, p, &mut rng);
    root.rng = PyRandom::new(seed ^ 0x5EED);

    let gain = |h: &Game| -> f64 {
        if h.ended {
            return if h.winner == Some(p) { 1e6 } else { -1e6 };
        }
        let left: HashSet<Uid> = h.chars(o).into_iter().collect();
        let removed: f64 = before.iter().filter(|(u, _)| !left.contains(u)).map(|(_, v)| v).sum();
        if removed < 4.0 || (!urgent && removed < 0.5 * total) {
            return 0.0;
        }
        let now: HashSet<Uid> = h.chars(p).into_iter().collect();
        let lost: f64 = mine.iter().filter(|(u, _)| !now.contains(u)).map(|(_, v)| v).sum();
        let new_bodies: f64 =
            now.iter().filter(|u| !mine.iter().any(|(m, _)| m == *u)).map(|&u| char_value(h, u, 0.0)).sum();
        removed + 1.5 * (lore0 - h.pl(o).lore) as f64 - lost + 0.5 * new_bodies
    };

    struct S {
        best: Option<Action>,
        best_v: f64,
        best_steps: usize,
        best_lost: Vec<Uid>,
        seen: HashSet<String>,
        nodes: usize,
    }
    let mut s = S { best: None, best_v: MIN_GAIN, best_steps: 0, best_lost: vec![], seen: HashSet::new(), nodes: 0 };

    fn dfs(h: &Game, p: u8, first: Option<&Action>, steps: usize, s: &mut S, gr: &Greedy, mine: &[(Uid, f64)],
           gain: &dyn Fn(&Game) -> f64) {
        if s.nodes >= 500 {
            return;
        }
        for a in branch(h, p, gr) {
            if s.nodes >= 500 {
                return;
            }
            s.nodes += 1;
            let mut k = h.clone_with(gr.sim_pols(p, false));
            if k.do_action(&a).is_ok() && !k.ended {
                let _ = k.state_check();
            }
            let f = first.cloned().unwrap_or_else(|| a.clone());
            let v = gain(&k);
            if v > s.best_v + 1e-6 || ((v - s.best_v).abs() <= 1e-6 && s.best.is_some() && steps + 1 < s.best_steps) {
                let now: HashSet<Uid> = k.chars(p).into_iter().collect();
                s.best = Some(f.clone());
                s.best_v = v;
                s.best_steps = steps + 1;
                s.best_lost = mine.iter().filter(|(u, _)| !now.contains(u)).map(|(u, _)| *u).collect();
            }
            if k.ended || steps + 1 >= 6 {
                continue;
            }
            let sg = sig(&k, p);
            if !s.seen.insert(sg) {
                continue;
            }
            dfs(&k, p, Some(&f), steps + 1, s, gr, mine, gain);
        }
    }
    let _ = (BUDGET, DEPTH);
    dfs(&root, p, None, 0, &mut s, &gr, &mine, &gain);
    let best = s.best?;
    // a character the line banishes (Olaf, or an old Leviathan under the Device) quests first if it can
    for u in &s.best_lost {
        let q = Action::Quest(*u);
        if actions.contains(&q) {
            return Some(q);
        }
    }
    actions.contains(&best).then_some(best)
}

/// p's own 60 holds the Olaf + Retro Evolution Device + The Leviathan engine (we know our own list).
pub fn is_leviathan_deck(g: &Game, p: u8) -> bool {
    let pl = g.pl(p);
    let ids: HashSet<&str> = pl
        .hand
        .iter()
        .chain(pl.deck.iter())
        .chain(pl.play.iter())
        .chain(pl.discard.iter())
        .chain(pl.inkwell.iter())
        .map(|&u| g.c(u).d.id)
        .collect();
    ids.contains(OLAF) && ids.contains(LEVIATHAN) && ids.contains(RETRO)
}

pub const RIVERA: &str = "14-132";
pub const TORN: &str = "14-133";

/// leviathan.fuel: the discard pile and engine on the board as progress toward the wipe (actions make Olaf cheaper,
/// 10+ cards turn on the Photo's lore and the Torn Corner's draw).
pub fn fuel(g: &Game, p: u8) -> f64 {
    let pl = g.pl(p);
    let n = pl.discard.len();
    let acts = pl.discard.iter().filter(|&&u| g.c(u).d.ctype == CardType::Action).count();
    let mut v = 0.3 * acts.min(9) as f64 + 0.1 * n.min(10) as f64;
    if n >= 10 {
        v += 1.0;
    }
    let out: HashSet<&str> = pl.play.iter().map(|&u| g.c(u).d.id).collect();
    v += 1.0 * out.contains(RETRO) as i32 as f64 + 1.0 * out.contains(RIVERA) as i32 as f64 + 0.5 * out.contains(TORN) as i32 as f64;
    v
}

/// How much the plan is still worth against the opponent's clock (leviathan.clock_scale): 1 while they need 4+
/// turns to reach 20, fading to 0 when they can win next turn.
pub fn clock_scale(g: &Game, p: u8) -> f64 {
    let t = super::fundamentals::clock(g, 1 - p) as f64;
    ((t - 1.0) / 3.0).clamp(0.0, 1.0)
}

/// The Emerald/Ruby setup score a search leaf adds (in lore-like units): the chance-weighted Leviathan wipe still
/// to come (eval::combo_potential) plus the fuel, faded on a short opponent clock. 0 for other decks.
pub fn setup(g: &Game, p: u8) -> f64 {
    if !is_leviathan_deck(g, p) {
        return 0.0;
    }
    clock_scale(g, p) * (super::eval::combo_potential(g, p) + fuel(g, p))
}

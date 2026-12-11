//! lorcana/hardrules.py: quest for the win when the ready characters reach 20 (lethal), and when the opponent's
//! board quests to 20 next turn, the cheapest challenges or removal that keep them below 20 (lethal defense).

use std::collections::HashMap;

use super::greedy::end_index;
use crate::abilities as ab;
use crate::cards::CardType;
use crate::game::{Action, Game, WIN_LORE};
use crate::policy::{AskInfo, Choice, Policy};
use crate::state::Uid;

/// hardrules._Quiet: first option, declines "may", never acts.
pub(crate) struct Quiet;
impl Policy for Quiet {
    fn mulligan(&mut self, _g: &Game, _p: u8, _hand: &[Uid]) -> Vec<Uid> {
        vec![]
    }
    fn choose_action(&mut self, _g: &Game, _p: u8, actions: &[Action]) -> usize {
        end_index(actions)
    }
    fn choose(&mut self, _g: &Game, _p: u8, _kind: &'static str, options: &[Choice], info: &AskInfo) -> Option<usize> {
        if info.may || options.is_empty() {
            None
        } else {
            Some(0)
        }
    }
}

const HOSTILE: [&str; 6] = ["damage", "debuff", "debuff_strength", "banish", "bounce", "banish_target"];

/// hardrules._Trial: harmful effects to the opposing character with the most lore, "may" taken, else the
/// rules-only defaults of mcts.default_options.
pub(crate) struct Trial;
impl Policy for Trial {
    fn mulligan(&mut self, _g: &Game, _p: u8, _hand: &[Uid]) -> Vec<Uid> {
        vec![]
    }
    fn choose_action(&mut self, _g: &Game, _p: u8, actions: &[Action]) -> usize {
        end_index(actions)
    }
    fn choose(&mut self, g: &Game, p: u8, kind: &'static str, options: &[Choice], _info: &AskInfo) -> Option<usize> {
        if options.is_empty() {
            return None;
        }
        if options.iter().all(|o| matches!(o, Choice::Bool(_))) {
            return Some(options.iter().position(|o| *o == Choice::Bool(true)).unwrap_or(0));
        }
        let cards: Vec<(usize, Uid)> =
            options.iter().enumerate().filter_map(|(i, o)| if let Choice::Card(u) = o { Some((i, *u)) } else { None }).collect();
        if HOSTILE.contains(&kind) {
            let theirs: Vec<(usize, Uid)> = cards.iter().copied().filter(|&(_, u)| g.c(u).owner != p).collect();
            if let Some(b) = crate::custom::kit::max_by(&theirs, |x| lore(g, x.1)) {
                return Some(b.0);
            }
        }
        default_option(g, p, kind, options, &cards).or(Some(0))
    }
}

/// mcts.default_options(g, p, kind, opts)[0] for card options (no info)
fn default_option(g: &Game, p: u8, kind: &str, options: &[Choice], cards: &[(usize, Uid)]) -> Option<usize> {
    if cards.len() != options.len() {
        return None; // mode numbers: no default
    }
    match kind {
        "shuffle_away" => {
            let val = |u: Uid| g.c(u).d.cost + g.c(u).under.len() as i32;
            let top = cards.iter().map(|x| val(x.1)).max()?;
            let owner = g.c(cards[0].1).owner;
            let back = g.pl(owner).discard.iter().filter(|&&u| g.c(u).d.is_char()).map(|&u| g.c(u).d.cost).max().unwrap_or(-1);
            if top > back {
                return cards.iter().find(|x| val(x.1) == top).map(|x| x.0);
            }
            None
        }
        "cauldron" => {
            let theirs: Vec<(usize, Uid)> = cards.iter().copied().filter(|x| g.c(x.1).owner != p).collect();
            let ch: Vec<(usize, Uid)> = theirs.iter().copied().filter(|x| g.c(x.1).d.is_char()).collect();
            let pool = if ch.is_empty() { theirs } else { ch };
            let top = pool.iter().map(|x| g.c(x.1).d.cost).max()?;
            pool.iter().find(|x| g.c(x.1).d.cost == top).map(|x| x.0)
        }
        "support" | "heal" | "buff" | "pump_alien" | "damage" | "debuff" | "debuff_strength" | "banish" | "bounce" => {
            let friendly = matches!(kind, "support" | "heal" | "buff" | "pump_alien");
            let side = if friendly { p } else { 1 - p };
            let pref: Vec<(usize, Uid)> = cards.iter().copied().filter(|x| g.c(x.1).owner == side).collect();
            if !pref.is_empty() && kind == "heal" {
                let hurt: Vec<(usize, Uid)> = pref.iter().copied().filter(|x| g.c(x.1).damage > 0).collect();
                if !hurt.is_empty() {
                    let top = hurt.iter().map(|x| g.c(x.1).damage).max().unwrap();
                    return hurt.iter().find(|x| g.c(x.1).damage == top).map(|x| x.0);
                }
                return Some(pref[0].0);
            }
            pref.first().map(|x| x.0)
        }
        _ => None,
    }
}

pub(crate) fn copy(g: &Game) -> Game {
    g.clone_with([Box::new(Quiet), Box::new(Quiet)])
}
pub(crate) fn trial_copy(g: &Game) -> Game {
    g.clone_with([Box::new(Trial), Box::new(Trial)])
}

fn lore(g: &Game, u: Uid) -> i32 {
    ab::lore_value(g, u)
}

/// hardrules._quests: quests, most lore first (stable)
fn quests(g: &Game, actions: &[Action]) -> Vec<Action> {
    let mut q: Vec<Action> = actions.iter().filter(|a| matches!(a, Action::Quest(_))).cloned().collect();
    q.sort_by_key(|a| if let Action::Quest(u) = a { -lore(g, *u) } else { 0 });
    q
}

fn quest_out(h: &mut Game) -> crate::Res {
    for _ in 0..40 {
        let nxt = quests(h, &h.quest_actions());
        if nxt.is_empty() {
            break;
        }
        h.do_action(&nxt[0])?;
        h.state_check()?;
    }
    Ok(())
}

/// hardrules.lethal_quest
pub fn lethal_quest(g: &Game, p: u8, actions: &[Action]) -> Option<Action> {
    let qs = quests(g, actions);
    if qs.is_empty() {
        return None;
    }
    let pot: i32 = qs.iter().map(|a| if let Action::Quest(u) = a { lore(g, *u).max(0) } else { 0 }).sum();
    if g.pl(p).lore + pot + 2 * (qs.len() as i32) < WIN_LORE {
        return None;
    }
    let mut h = copy(g);
    let _ = quest_out(&mut h);
    if h.ended && h.winner == Some(p) {
        return Some(qs[0].clone());
    }
    for first in &qs[1..] {
        let mut h = copy(g);
        let _ = (|| -> crate::Res {
            h.do_action(first)?;
            h.state_check()?;
            quest_out(&mut h)
        })();
        if h.ended && h.winner == Some(p) {
            return Some(first.clone());
        }
    }
    None
}

/// hardrules.opp_threat: lore the opponent reaches next turn questing with what is in play
pub fn opp_threat(g: &Game, p: u8) -> i32 {
    let o = 1 - p;
    let mut n = g.pl(o).lore;
    for &u in g.pl(o).play.iter() {
        let c = g.c(u);
        match c.d.ctype {
            CardType::Location => n += lore(g, u).max(0),
            CardType::Character => {
                if c.mods.iter().any(|m| m.until != o as i8 && (m.key == "cant_quest" || (m.key == "cant_ready" && c.exerted))) {
                    continue;
                }
                if ab::has_reckless(g, u) {
                    continue;
                }
                n += lore(g, u).max(0);
            }
            _ => {}
        }
    }
    n
}

/// hardrules.sim_threat: their next turn played out on a copy, questing with everything
pub(crate) fn sim_threat(g: &Game, p: u8) -> i32 {
    let o = 1 - p;
    let mut h = copy(g);
    let _ = (|| -> crate::Res {
        if h.active == p {
            h.end_turn()?;
        }
        h.begin_turn()?;
        quest_out(&mut h)?;
        h.end_turn()
    })();
    if h.ended {
        return if h.winner == Some(o) { WIN_LORE } else { -1 };
    }
    h.pl(o).lore
}

pub(crate) fn threat(g: &Game, p: u8) -> i32 {
    let n = opp_threat(g, p);
    if n < WIN_LORE - 4 {
        return n;
    }
    sim_threat(g, p)
}

fn removal(h: &Game, a: &Action) -> bool {
    match a {
        Action::Play(u) | Action::Sing(u, _) => h.c(*u).d.ctype == CardType::Action,
        _ => false,
    }
}

type Key = (Vec<(Uid, i32, bool)>, Vec<(Uid, bool)>, usize, i32);
type Score = (bool, i32, usize, i32);

struct Search<'a> {
    p: u8,
    allowed: &'a [Action],
    nodes: usize,
    best: Option<(Score, Action)>,
    seen: HashMap<Key, i32>,
}

const BUDGET: usize = 2000;

impl Search<'_> {
    fn key(&self, h: &Game) -> Key {
        let (p, o) = (self.p, 1 - self.p);
        let mut a: Vec<(Uid, i32, bool)> = h.pl(o).play.iter().map(|&u| (u, h.c(u).damage, h.c(u).exerted)).collect();
        a.sort();
        let mut b: Vec<(Uid, bool)> = h.pl(p).play.iter().map(|&u| (u, h.c(u).exerted)).collect();
        b.sort();
        (a, b, h.pl(p).hand.len(), h.ink_available(p))
    }

    fn dfs(&mut self, h: &Game, first: Option<&Action>, known: Option<i32>) {
        let (p, o) = (self.p, 1 - self.p);
        self.nodes += 1;
        let th = if !h.ended {
            known.unwrap_or_else(|| threat(h, p))
        } else if h.winner == Some(o) {
            WIN_LORE
        } else {
            -1
        };
        let mine: i32 = if !h.ended {
            h.chars(p).iter().filter(|&&u| !h.c(u).exerted).map(|&u| lore(h, u).max(0)).sum()
        } else {
            0
        };
        let sc: Score = (th < WIN_LORE, mine, h.pl(p).hand.len(), -th);
        if let Some(f) = first {
            if th < WIN_LORE && self.best.as_ref().is_none_or(|b| sc > b.0) {
                self.best = Some((sc, f.clone()));
            }
        }
        if self.nodes >= BUDGET || h.ended || th < WIN_LORE {
            return;
        }
        let k = self.key(h);
        if self.seen.get(&k).copied().unwrap_or(-1) >= 0 {
            return;
        }
        self.seen.insert(k, 0);
        let moves: Vec<Action> = if first.is_some() {
            h.legal_actions()
        } else {
            h.legal_actions().into_iter().filter(|a| self.allowed.contains(a)).collect()
        };
        for a in moves {
            if let Action::Challenge(_, t) = a {
                if lore(h, t) <= 0 && h.c(t).d.ctype != CardType::Location && !ab::has_bodyguard(h, t) {
                    continue;
                }
            } else if !removal(h, &a) {
                continue;
            }
            let mut x = trial_copy(h);
            let _ = (|| -> crate::Res {
                x.do_action(&a)?;
                x.state_check()
            })();
            if !matches!(a, Action::Challenge(..)) && !x.ended && opp_threat(&x, p) >= th {
                continue;
            }
            let f = first.cloned().unwrap_or_else(|| a.clone());
            self.dfs(&x, Some(&f), None);
            if self.nodes >= BUDGET {
                return;
            }
        }
    }
}

/// hardrules.lethal_defense (budget 2000, exact threat)
pub fn lethal_defense(g: &Game, p: u8, actions: &[Action]) -> Option<Action> {
    if !actions.iter().any(|a| matches!(a, Action::Challenge(..)) || removal(g, a)) {
        return None;
    }
    let th = threat(g, p);
    if th < WIN_LORE {
        return None;
    }
    let mut s = Search { p, allowed: actions, nodes: 0, best: None, seen: HashMap::new() };
    let root = trial_copy(g);
    // the root's threat is the one just computed (a copy plays the same next turn: sim_threat copies again)
    s.dfs(&root, None, Some(th));
    s.best.map(|b| b.1)
}

/// hardrules.hard_rule: lethal first, then lethal defense
pub fn hard_rule(g: &Game, p: u8, actions: &[Action]) -> Option<Action> {
    lethal_quest(g, p, actions).or_else(|| lethal_defense(g, p, actions))
}

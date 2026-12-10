//! The lore race and lethal calculator: how many turns each side needs to reach 20 lore, whether the player to
//! move can win this turn (with any line, not only questing), and whether the opponent wins next turn unless
//! stopped. Fast enough to run on every move; a layer any bot or the search can switch on.
//!
//! - `clock(g, p)`: the race. Each side's lore after its next questing turn with what is in play now (exact for
//!   the board: played out on a copy), its lore per turn from then on, the turns it needs, and who finishes
//!   first counting the turn order.
//! - `find_lethal(g, p, ..)`: a bounded search over this turn's moves (plays, songs, shifts, abilities, moves,
//!   challenges, one ink) that ends by questing with everything, looking for a line that reaches 20 now. It
//!   finds the wins that `hardrules::lethal_quest` (quests only) misses: lore from songs and actions, "when you
//!   play" lore, shifting onto a dry character, Support, location moves. A line is only trusted when it also wins
//!   on `checks` copies with our deck reshuffled and the opponent's hand redealt, so it never leans on a lucky
//!   draw or on cards we can't see.
//! - `race_bonus`: a move nudge for the bots (BotConfig::race): quest harder when we win the race, and hit their
//!   questers when we lose it.
//! - `leaf_override`: for the search's leaves (SearchConfig::race): a leaf where the player about to move
//!   quests to 20 with the board alone is scored as won or lost, instead of a model's guess.

use std::collections::HashSet;
use std::hash::{Hash, Hasher};

use super::hardrules::{self, trial_copy};
use crate::abilities as ab;
use crate::cards::CardType;
use crate::game::{Action, Game, WIN_LORE};
use crate::rng::PyRandom;

/// The race between p and the opponent, from p's side.
#[derive(Clone, Debug, PartialEq)]
pub struct Race {
    /// lore now
    pub lore: [i32; 2],
    /// lore after the side's next questing turn with what is in play now (the current turn for the side to move)
    pub next: [i32; 2],
    /// lore per turn after that, from the board (characters that can quest, locations)
    pub rate: [i32; 2],
    /// the side's own turns until it reaches 20 (1 = its next / current turn; 99 = never at this rate)
    pub turns: [u32; 2],
    /// half-turns from now until the side reaches 20 (0 = this turn, for the side to move)
    pub ply: [u32; 2],
}

impl Race {
    /// half-turns p is ahead in the race (> 0: p gets there first; < 0: the opponent does)
    pub fn margin(&self, p: u8) -> i32 {
        self.ply[1 - p as usize] as i32 - self.ply[p as usize] as i32
    }
}

const NEVER: u32 = 99;

/// Lore per turn q's board makes once everything is dry: characters that can quest, and locations.
pub fn rate(g: &Game, q: u8) -> i32 {
    let mut n = 0;
    for &u in g.pl(q).play.iter() {
        let c = g.c(u);
        match c.d.ctype {
            CardType::Location => n += ab::lore_value(g, u).max(0),
            CardType::Character => {
                if c.mods.iter().any(|m| m.key == "cant_quest" && m.until < 0) || ab::has_reckless(g, u) {
                    continue;
                }
                n += ab::lore_value(g, u).max(0);
            }
            _ => {}
        }
    }
    n
}

/// q's lore after questing with everything that can quest now (q is the side to move).
fn quest_now(g: &Game) -> (i32, bool) {
    let q = g.active;
    let mut h = hardrules::copy(g);
    let _ = quest_out(&mut h, &mut vec![]);
    if h.ended {
        return (if h.winner == Some(q) { WIN_LORE } else { -1 }, true);
    }
    (h.pl(q).lore, false)
}

/// The race for p.
pub fn clock(g: &Game, p: u8) -> Race {
    let a = g.active;
    let o = 1 - a;
    let mut next = [0; 2];
    next[a as usize] = quest_now(g).0;
    // the side not to move: its next turn played out on a copy (we pass, it readies and quests with everything)
    next[o as usize] = hardrules::sim_threat(g, a);
    let lore = [g.pl(0).lore, g.pl(1).lore];
    let rate = [rate(g, 0), rate(g, 1)];
    let mut turns = [NEVER; 2];
    let mut ply = [2 * NEVER; 2];
    for q in 0..2 {
        let t = if next[q] >= WIN_LORE {
            1
        } else if next[q] < 0 || rate[q] <= 0 {
            NEVER
        } else {
            1 + ((WIN_LORE - next[q]) as u32).div_ceil(rate[q] as u32)
        };
        turns[q] = t.min(NEVER);
        // the side to move finishes on plies 0, 2, 4..; the other on 1, 3, 5..
        ply[q] = if q as u8 == a { 2 * (turns[q] - 1) } else { 2 * turns[q] - 1 };
    }
    let _ = p;
    Race { lore, next, rate, turns, ply }
}

/// Quests, most lore first (stable).
fn quests(g: &Game, actions: &[Action]) -> Vec<Action> {
    let mut q: Vec<Action> = actions.iter().filter(|a| matches!(a, Action::Quest(_))).cloned().collect();
    q.sort_by_key(|a| if let Action::Quest(u) = a { -ab::lore_value(g, *u) } else { 0 });
    q
}

/// Quest with everything that can, most lore first; the quests made are appended to `line`.
fn quest_out(h: &mut Game, line: &mut Vec<Action>) -> crate::Res {
    for _ in 0..40 {
        let nxt = quests(h, &h.legal_actions());
        if nxt.is_empty() || h.ended {
            break;
        }
        line.push(nxt[0].clone());
        h.do_action(&nxt[0])?;
        h.state_check()?;
    }
    Ok(())
}

fn step(h: &mut Game, a: &Action) -> crate::Res {
    h.do_action(a)?;
    h.state_check()
}

/// What the lethal search may try before questing out: anything but ending the turn and questing (questing comes
/// last, all of it), at most one ink.
fn worth(h: &Game, a: &Action) -> bool {
    match a {
        Action::End | Action::Quest(_) => false,
        Action::Ink(_) => !h.pl(h.active).inked,
        _ => true,
    }
}

/// Two moves that do the same thing (the same card from hand, by its name) are tried once.
fn move_key(h: &Game, a: &Action) -> Option<(u8, u16, i64)> {
    match a {
        Action::Ink(u) => Some((0, h.c(*u).d.idx, 0)),
        Action::Play(u) => Some((1, h.c(*u).d.idx, 0)),
        Action::Sing(u, s) => Some((2, h.c(*u).d.idx, s.iter().map(|&x| h.c(x).d.idx as i64).sum::<i64>() * 1000 + s.len() as i64)),
        _ => None,
    }
}

fn state_hash(h: &Game) -> u64 {
    let mut s = std::collections::hash_map::DefaultHasher::new();
    let p = h.active;
    for q in [p, 1 - p] {
        let pl = h.pl(q);
        pl.lore.hash(&mut s);
        let mut hand: Vec<u16> = pl.hand.iter().map(|&u| h.c(u).d.idx).collect();
        hand.sort_unstable();
        hand.hash(&mut s);
        let mut play: Vec<(u16, bool, i32, i16)> = pl.play.iter().map(|&u| (h.c(u).d.idx, h.c(u).exerted, h.c(u).damage, h.c(u).at)).collect();
        play.sort_unstable();
        play.hash(&mut s);
    }
    h.ink_available(p).hash(&mut s);
    h.pl(p).inked.hash(&mut s);
    s.finish()
}

struct Lethal {
    p: u8,
    nodes: usize,
    budget: usize,
    depth: u32,
    seen: HashSet<u64>,
}

impl Lethal {
    /// A winning line from h (its moves so far in `line`), or None.
    fn dfs(&mut self, h: &Game, line: &mut Vec<Action>, d: u32) -> Option<Vec<Action>> {
        self.nodes += 1;
        if h.ended {
            return (h.winner == Some(self.p)).then(|| line.clone());
        }
        // quest out from here
        {
            let mut x = trial_copy(h);
            let mut l = line.clone();
            let _ = quest_out(&mut x, &mut l);
            if x.ended && x.winner == Some(self.p) {
                return Some(l);
            }
        }
        if d >= self.depth || self.nodes >= self.budget || !self.seen.insert(state_hash(h)) {
            return None;
        }
        let acts = h.legal_actions();
        let mut tried: HashSet<(u8, u16, i64)> = HashSet::new();
        // plays and songs first (they make lore), challenges last (they exert a quester)
        let mut order: Vec<&Action> = acts.iter().filter(|a| worth(h, a)).collect();
        order.sort_by_key(|a| match a {
            Action::Sing(..) | Action::Play(_) | Action::Shift(..) => 0,
            Action::Ability(..) | Action::GenAbility(..) | Action::Boost(_) | Action::Move(..) => 1,
            Action::Ink(_) => 2,
            _ => 3,
        });
        for a in order {
            if let Some(k) = move_key(h, a) {
                if !tried.insert(k) {
                    continue;
                }
            }
            let mut x = trial_copy(h);
            if step(&mut x, a).is_err() && !x.ended {
                continue;
            }
            line.push(a.clone());
            let r = self.dfs(&x, line, d + 1);
            line.pop();
            if r.is_some() {
                return r;
            }
            if self.nodes >= self.budget {
                return None;
            }
        }
        None
    }
}

/// Settings of the lethal search.
#[derive(Clone, Copy, Debug)]
pub struct LethalCfg {
    /// positions looked at, at most
    pub budget: usize,
    /// moves before questing out, at most
    pub depth: u32,
    /// redealt copies the line must also win on
    pub checks: u32,
    /// skip the search when even an optimistic count can't reach 20 (lore + every quest + this much per card in
    /// hand that we could pay for)
    pub per_card: i32,
}

impl Default for LethalCfg {
    fn default() -> Self {
        LethalCfg { budget: 400, depth: 4, checks: 2, per_card: 4 }
    }
}

/// A cheap upper bound on the lore p can reach this turn, to skip hopeless searches.
fn optimistic(g: &Game, p: u8, cfg: &LethalCfg) -> i32 {
    let acts = g.legal_actions();
    let qs: Vec<i32> = acts.iter().filter_map(|a| if let Action::Quest(u) = a { Some(ab::lore_value(g, *u).max(0)) } else { None }).collect();
    let ink = g.ink_available(p) + if g.pl(p).inked { 0 } else { 1 };
    let cards = g.pl(p).hand.iter().filter(|&&u| g.c(u).d.cost <= ink.max(0) + 2).count() as i32; // +2: shift, singing
    let abilities = acts.iter().filter(|a| matches!(a, Action::Ability(..) | Action::GenAbility(..) | Action::Move(..))).count() as i32;
    g.pl(p).lore + qs.iter().sum::<i32>() + 2 * qs.len() as i32 + cfg.per_card * (cards + abilities.min(3))
}

fn mix(mut x: u64) -> u64 {
    x = x.wrapping_add(0x9E3779B97F4A7C15);
    x = (x ^ (x >> 30)).wrapping_mul(0xBF58476D1CE4E5B9);
    x = (x ^ (x >> 27)).wrapping_mul(0x94D049BB133111EB);
    x ^ (x >> 31)
}

/// Does `line` win for p on a copy of g with the hidden cards redealt (seed s)?
fn wins_redealt(g: &Game, p: u8, line: &[Action], s: u64) -> bool {
    let mut h = trial_copy(g);
    let mut rng = PyRandom::new(mix(s) >> 11);
    super::search::determinize(&mut h, p, &mut rng);
    h.rng = PyRandom::new(mix(s ^ 0xABCD) >> 11);
    for a in line {
        if h.ended {
            break;
        }
        if !h.legal_actions().contains(a) {
            return false;
        }
        if step(&mut h, a).is_err() && !h.ended {
            return false;
        }
    }
    h.ended && h.winner == Some(p)
}

/// A line that wins for p this turn (p must be the side to move), checked on `cfg.checks` redealt copies; None
/// when there is none within the budget.
pub fn find_lethal(g: &Game, p: u8, cfg: &LethalCfg) -> Option<Vec<Action>> {
    if g.ended || g.active != p || optimistic(g, p, cfg) < WIN_LORE {
        return None;
    }
    let mut s = Lethal { p, nodes: 0, budget: cfg.budget, depth: cfg.depth, seen: HashSet::new() };
    let root = trial_copy(g);
    let line = s.dfs(&root, &mut vec![], 0)?;
    let seed = mix(g.turn as u64 ^ ((p as u64) << 40) ^ (g.pl(p).hand.len() as u64) << 20);
    for k in 0..cfg.checks {
        if !wins_redealt(g, p, &line, seed ^ mix(k as u64 + 1)) {
            return None;
        }
    }
    Some(line)
}

/// The first move of a winning line among `actions`, if there is one.
pub fn lethal_move(g: &Game, p: u8, actions: &[Action], cfg: &LethalCfg) -> Option<Action> {
    let line = find_lethal(g, p, cfg)?;
    let a = line.into_iter().next()?;
    actions.contains(&a).then_some(a)
}

/// The race nudge, in logits per move (BotConfig::race x this): when p finishes the race first and the opponent
/// can't win on their next turn, quests get +1 per lore and challenges that exert a quester -0.5 per lore it
/// would have quested; when p loses the race, challenges on their questers get +0.5 per lore of the target.
/// 0 for everything when the race is even.
///
/// Measured 2026-12-10 (MOOO on d1, seed 5001, 2,000 games per opponent vs CODY/MATT/MOOO): weight 1 cost 1.2
/// points on average, weight 2 cost 2.9, 0.5 cost 0.3; the "quest when ahead" half does the damage, the "hit
/// their questers when behind" half alone is neutral. The bots' move model already races about as well as this
/// rule, so the nudge is off by default ("-race" bots don't use it; "-race@W" turns it on).
pub fn race_bonus(g: &Game, p: u8, actions: &[Action], r: &Race) -> Vec<f64> {
    let o = 1 - p;
    let m = r.margin(p);
    let ahead = m > 0 && r.next[o as usize] < WIN_LORE;
    let behind = m < 0;
    actions
        .iter()
        .map(|a| match a {
            Action::Quest(u) if ahead => ab::lore_value(g, *u).max(0) as f64,
            Action::Challenge(att, t) => {
                if ahead {
                    -0.5 * ab::lore_value(g, *att).max(0) as f64
                } else if behind && g.c(*t).owner == o {
                    0.5 * ab::lore_value(g, *t).max(0) as f64
                } else {
                    0.0
                }
            }
            _ => 0.0,
        })
        .collect()
}

/// For the search's leaf h (p's view): Some(1.0 / 0.0) when the player about to move wins on that turn by
/// questing with the board alone, the other side not having won yet. None otherwise.
pub fn leaf_override(h: &Game, p: u8) -> Option<f64> {
    if h.ended {
        return None;
    }
    // the leaf sits between turns: h.active is about to begin its turn. sim_threat(h, other side) begins it on a
    // copy (ready, location lore, draw) and quests with everything.
    let q = h.active;
    let lore = hardrules::sim_threat(h, 1 - q);
    if lore >= WIN_LORE {
        return Some(if q == p { 1.0 } else { 0.0 });
    }
    None
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn clock_counts_turns() {
        let r = Race { lore: [10, 15], next: [14, 18], rate: [4, 2], turns: [3, 2], ply: [4, 3] };
        assert_eq!(r.margin(0), -1);
        assert_eq!(r.margin(1), 1);
    }
}

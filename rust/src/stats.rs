//! Per-card ability counters for fast bulk runs (bin/fastsim). Off by default: with it off every hook costs one
//! thread-local flag read and the games play exactly as before (no RNG use, no state change).
//!
//! When on, each ability hook records, for the card whose ability ran, that it fired and whether the game state
//! changed while it ran (a fingerprint of the trace dump plus temporary effects, cost discounts, known cards, locks and turn
//! effects). Hooks:
//! - generic abilities: every `generic::run` (triggered, play, action, event, start/end of turn ...) and every
//!   `generic::use_activated`
//! - hand-written cards: `abilities::on_play` (characters, items, actions), `on_quest`, `on_challenge` and
//!   `use_ability`. Their other hand-written triggers (another character quests, start/end of turn, banished) are not
//!   attributed to a card.
//! A policy that plays a game forward in its head (look-ahead, the turn planner) would add its imagined hooks too, so
//! fastsim pauses the counters while a policy is deciding (`Paused`).
use std::cell::{Cell, RefCell};
use std::collections::hash_map::DefaultHasher;
use std::hash::{Hash, Hasher};

use crate::game::Game;
use crate::state::{GameOver, Res};

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Hook {
    Play = 0,
    Quest = 1,
    Challenge = 2,
    Activated = 3,
    Trigger = 4,
}
pub const N_HOOKS: usize = 5;
pub const HOOK_NAMES: [&str; N_HOOKS] = ["play", "quest", "challenge", "activated", "trigger"];

#[derive(Clone, Copy, Debug, Default)]
pub struct CardCount {
    /// times the hook ran for this card
    pub fired: [u64; N_HOOKS],
    /// times the game state changed while it ran
    pub changed: [u64; N_HOOKS],
}

thread_local! {
    static ON: Cell<bool> = const { Cell::new(false) };
    static PAUSE: Cell<u32> = const { Cell::new(0) };
    static COUNTS: RefCell<Vec<CardCount>> = const { RefCell::new(Vec::new()) };
}

/// Turn the counters on or off for this thread.
pub fn enable(on: bool) {
    ON.with(|c| c.set(on));
}

#[inline]
fn active() -> bool {
    ON.with(|c| c.get()) && PAUSE.with(|c| c.get()) == 0
}

/// Take this thread's counts (indexed by card def idx) and reset them.
pub fn take() -> Vec<CardCount> {
    COUNTS.with(|c| std::mem::take(&mut *c.borrow_mut()))
}

/// Pauses the counters while alive (a policy deciding).
pub struct Paused;
impl Paused {
    pub fn new() -> Paused {
        PAUSE.with(|c| c.set(c.get() + 1));
        Paused
    }
}
impl Default for Paused {
    fn default() -> Self {
        Paused::new()
    }
}
impl Drop for Paused {
    fn drop(&mut self) {
        PAUSE.with(|c| c.set(c.get() - 1));
    }
}

fn fingerprint(g: &Game) -> u64 {
    let mut h = DefaultHasher::new();
    crate::trace::dump(g).hash(&mut h);
    for c in g.cards.iter() {
        c.tmp.0.hash(&mut h);
        c.used.0.hash(&mut h);
        c.mods.len().hash(&mut h);
    }
    for pl in g.players.iter() {
        pl.discounts.hash(&mut h);
        pl.class_discounts.hash(&mut h);
        pl.type_discounts.0.hash(&mut h);
        pl.no_actions_until.hash(&mut h);
        pl.no_challenges_until.hash(&mut h);
        pl.known_top.hash(&mut h);
        pl.known_bottom.hash(&mut h);
    }
    g.locks.hash(&mut h);
    g.turn_fx.hash(&mut h);
    g.ended.hash(&mut h);
    h.finish()
}

fn record(idx: u16, hook: Hook, changed: bool) {
    COUNTS.with(|c| {
        let mut v = c.borrow_mut();
        if v.len() <= idx as usize {
            v.resize(idx as usize + 1, CardCount::default());
        }
        let e = &mut v[idx as usize];
        e.fired[hook as usize] += 1;
        if changed {
            e.changed[hook as usize] += 1;
        }
    });
}

/// Run `f` (an ability of card def `idx`) and record it.
#[inline]
pub fn around(g: &mut Game, idx: u16, hook: Hook, f: impl FnOnce(&mut Game) -> Res) -> Res {
    if !active() {
        return f(g);
    }
    let before = fingerprint(g);
    let r = f(g);
    let changed = matches!(r, Err(GameOver)) || fingerprint(g) != before;
    record(idx, hook, changed);
    r
}

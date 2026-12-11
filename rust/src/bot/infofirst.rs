//! Information first (Hayden 2026-12-10): a move that draws or looks at cards (sanity::info_move: Judy Hopps -
//! Uncovering Clues' quest, a draw song, an on-play draw) should come before the rest of the turn, because what it
//! finds can change the rest. A layer around any roster bot (roster.rs: "+info" turns it on; off by default, because
//! the league showed no gain for CODY, MATT and MOOO and a loss for MOOO + search, results/info-first/README.md):
//!
//! when the bot is about to move and an information move is legal, it plays the rest of its turn on a copy with its
//! own instincts (the bot without search). If that turn makes an information move later anyway, and making it now
//! with the other moves in the same order ends the turn no worse (lore, ink, characters on both sides; nothing the
//! information itself turns up is used, so the check doesn't peek), the bot makes it now. Otherwise the move is not
//! looked at again this turn. The bot then decides the rest of the turn from what the card found, move by move.
//! Conditional triggers ("if you played another character this turn") are not information moves: moving them
//! could break the condition (Day Camp Judy).

use std::collections::HashSet;

use super::roster::{build_spec, BotSpec};
use super::sanity::info_move;
use crate::game::{Action, Game};
use crate::policy::{AskInfo, Choice, Policy};
use crate::state::Uid;

pub struct InfoFirst {
    pub inner: Box<dyn Policy>,
    /// the bot without search, for the copy's turn
    plain: BotSpec,
    seed: u64,
    /// (turn, move) already checked and not moved forward
    done: HashSet<(i32, String)>,
    pub moved: u64,
}

impl InfoFirst {
    pub fn new(inner: Box<dyn Policy>, plain: BotSpec, seed: u64) -> Self {
        InfoFirst { inner, plain, seed, done: HashSet::new(), moved: 0 }
    }

    fn outcome(h: &Game, p: u8) -> (i32, usize, usize, i64) {
        let o = Game::opp(p);
        (h.pl(p).lore, h.pl(p).inkwell.len(), h.chars(p).len(), -(h.chars(o).len() as i64))
    }

    /// The information move to make now instead of the bot's own, if any.
    fn check(&mut self, g: &Game, p: u8, actions: &[Action]) -> Option<usize> {
        let infos: Vec<usize> = (0..actions.len())
            .filter(|&i| info_move(g, &actions[i]) && !self.done.contains(&(g.turn, actions[i].fmt())))
            .collect();
        if infos.is_empty() {
            return None;
        }
        for &i in &infos {
            self.done.insert((g.turn, actions[i].fmt()));
        }
        // the rest of the turn as the bot's instincts would play it
        let pols: [Box<dyn Policy>; 2] = [build_spec(&self.plain, self.seed), build_spec(&self.plain, self.seed + 1)];
        let mut a_line = g.clone_with(pols);
        let mut moves: Vec<Action> = vec![];
        for _ in 0..40 {
            if a_line.ended || a_line.active != p {
                break;
            }
            let acts = a_line.legal_actions();
            let mut pol = a_line.policies[p as usize].take().unwrap();
            let j = pol.choose_action(&a_line, p, &acts);
            a_line.policies[p as usize] = Some(pol);
            let a = acts[j].clone();
            if a == Action::End || a_line.do_action(&a).is_err() {
                break;
            }
            moves.push(a);
        }
        if moves.is_empty() || a_line.ended || info_move(g, &moves[0]) {
            return None; // nothing to move forward (or the bot opens with one anyway)
        }
        let k = (1..moves.len()).find(|&k| infos.iter().any(|&i| actions[i] == moves[k]))?;
        // the same moves with that one first
        let pols: [Box<dyn Policy>; 2] = [build_spec(&self.plain, self.seed), build_spec(&self.plain, self.seed + 1)];
        let mut b_line = g.clone_with(pols);
        let order = std::iter::once(&moves[k]).chain(moves.iter().enumerate().filter(|(j, _)| *j != k).map(|(_, a)| a));
        for a in order {
            if b_line.ended || b_line.active != p || !b_line.legal_actions().contains(a) || b_line.do_action(a).is_err() {
                return None;
            }
        }
        if Self::outcome(&b_line, p) < Self::outcome(&a_line, p) {
            return None;
        }
        self.moved += 1;
        actions.iter().position(|a| *a == moves[k])
    }
}

impl Policy for InfoFirst {
    fn mulligan(&mut self, g: &Game, p: u8, hand: &[Uid]) -> Vec<Uid> {
        self.inner.mulligan(g, p, hand)
    }
    fn choose_action(&mut self, g: &Game, p: u8, actions: &[Action]) -> usize {
        if actions.len() > 1 {
            if let Some(i) = self.check(g, p, actions) {
                return i;
            }
        }
        self.inner.choose_action(g, p, actions)
    }
    fn choose(&mut self, g: &Game, p: u8, kind: &'static str, options: &[Choice], info: &AskInfo) -> Option<usize> {
        self.inner.choose(g, p, kind, options, info)
    }
    fn decide(&mut self, g: &Game, p: u8, kind: &'static str, default: bool, uid: Option<Uid>) -> bool {
        self.inner.decide(g, p, kind, default, uid)
    }
    fn last_ask(&self) -> Option<usize> {
        self.inner.last_ask()
    }
    fn options_shrunk(&mut self, asks: &[usize], len: usize) {
        self.inner.options_shrunk(asks, len)
    }
}

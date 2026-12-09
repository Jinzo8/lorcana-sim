//! The interface the engine uses to ask a player for decisions (Python: the policy objects in ai.py /
//! mcts.py), and simple policies. Lookahead (Optimus) and MCTS (Megatron) policies would implement the same
//! trait; they can clone the game with `Game::clone_with` and play it out with cheaper policies.

use std::cell::RefCell;
use std::rc::Rc;

use crate::game::{Action, Game, Uid};
use crate::rng::PyRandom;
use crate::trace;

/// One option of a choice (Python passes uids or True/False).
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Choice {
    Card(Uid),
    Bool(bool),
}

impl Choice {
    pub fn py(&self) -> String {
        match self {
            Choice::Card(u) => u.to_string(),
            Choice::Bool(true) => "True".into(),
            Choice::Bool(false) => "False".into(),
        }
    }
}

pub trait Policy {
    /// Cards to put back from the opening hand.
    fn mulligan(&mut self, g: &Game, p: u8, hand: &[Uid]) -> Vec<Uid>;
    /// Index into `actions` (always non-empty).
    fn choose_action(&mut self, g: &Game, p: u8, actions: &[Action]) -> usize;
    /// Index into `options`, or None to decline (only offered when `may` is true).
    fn choose(
        &mut self,
        g: &Game,
        p: u8,
        kind: &'static str,
        options: &[Choice],
        may: bool,
    ) -> Option<usize>;
}

pub type TraceBuf = Rc<RefCell<Vec<String>>>;

/// Uniformly random decisions from its own CPython-compatible RNG. Its Python twin is
/// parity/py_trace.py:ParityRandom; with a trace buffer both write the same trace line for line.
pub struct RandomPolicy {
    pub rng: PyRandom,
    pub trace: Option<TraceBuf>,
}

impl RandomPolicy {
    pub fn new(seed: u64, trace: Option<TraceBuf>) -> Self {
        RandomPolicy {
            rng: PyRandom::new(seed),
            trace,
        }
    }
}

impl Policy for RandomPolicy {
    fn mulligan(&mut self, _g: &Game, p: u8, hand: &[Uid]) -> Vec<Uid> {
        let back: Vec<Uid> = hand
            .iter()
            .copied()
            .filter(|_| self.rng.randbelow(2) == 1)
            .collect();
        if let Some(t) = &self.trace {
            t.borrow_mut()
                .push(format!("mulligan P{p} {}", trace::join(&back)));
        }
        back
    }

    fn choose_action(&mut self, g: &Game, _p: u8, actions: &[Action]) -> usize {
        let i = self.rng.randbelow(actions.len());
        if let Some(t) = &self.trace {
            let acts: Vec<String> = actions.iter().map(|a| a.fmt()).collect();
            let mut t = t.borrow_mut();
            t.push(trace::dump(g));
            t.push(format!(
                "  acts [{}] -> {}",
                acts.join("; "),
                actions[i].fmt()
            ));
        }
        i
    }

    fn choose(
        &mut self,
        _g: &Game,
        p: u8,
        kind: &'static str,
        options: &[Choice],
        may: bool,
    ) -> Option<usize> {
        let n = options.len() + may as usize;
        if n == 0 {
            return None;
        }
        let i = self.rng.randbelow(n);
        let pick = if i < options.len() { Some(i) } else { None };
        if let Some(t) = &self.trace {
            let opts: Vec<String> = options.iter().map(|o| o.py()).collect();
            let x = pick
                .map(|i| options[i].py())
                .unwrap_or_else(|| "None".into());
            t.borrow_mut()
                .push(format!("  ask P{p} {kind} [{}] -> {x}", opts.join(",")));
        }
        pick
    }
}

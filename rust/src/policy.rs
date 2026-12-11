//! The interface the engine uses to ask a player for decisions (Python: the policy objects in ai.py), and
//! simple policies. A look-ahead or MCTS policy implements the same trait; it can copy the game with
//! `Game::clone_with` and play it forward with cheaper policies.

use std::cell::RefCell;
use std::rc::Rc;

use crate::game::{Action, Game, Uid};
use crate::rng::PyRandom;
use crate::generic::Ctx;
use crate::trace;
use crate::val::Val;

/// One option of a choice (Python passes uids, True/False, or mode numbers).
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Choice {
    Card(Uid),
    Bool(bool),
    Int(i32),
}

impl Choice {
    /// Python str() of the option.
    pub fn py(&self) -> String {
        match self {
            Choice::Card(u) => u.to_string(),
            Choice::Bool(true) => "True".into(),
            Choice::Bool(false) => "False".into(),
            Choice::Int(i) => i.to_string(),
        }
    }
}

/// The keyword arguments of Python's g.ask(p, kind, options, **info) that policies read.
#[derive(Clone, Debug, Default)]
pub struct AskInfo<'a> {
    /// None is an acceptable answer ("you may")
    pub may: bool,
    /// Python allow_none=: Some(false) means an empty option list returns None without asking
    pub allow_none: Option<bool>,
    pub amount: Option<i32>,
    /// the card the choice is about
    pub uid: Option<Uid>,
    /// the card whose ability asks
    pub src: Option<Uid>,
    /// effects= : the effect list a "may" is about (generic abilities), for AIs that try it on a copy
    pub effects: Option<&'a Val>,
    /// ctx= : the trigger context those effects would run with
    pub ctx: Option<&'a Ctx>,
    /// modes= : what each option of a "choose_mode" does
    pub modes: Option<Modes<'a>>,
    /// pairs= (Retro Evolution Device's dino_banish): (banishable, the upgrade it could become)
    pub pairs: Option<&'a [(Uid, Uid)]>,
    /// cant= (a "can't quest / challenge / ready" debuff): what the target can't do
    pub cant: Option<&'a Val>,
    /// exert=True (the effect exerts the chosen character)
    pub exert: bool,
}

/// The modes of a "choose_mode" ask.
#[derive(Clone, Copy, Debug)]
pub enum Modes<'a> {
    /// generic.py ("choose", modes): one effect list per mode
    Generic(&'a Val),
    /// Do You Want to Build A Snowman? (custom_cards2._snowman): 0 = the asker's opponent gains 3 lore,
    /// 1 = `worst` goes to the bottom of its owner's deck
    Snowman { worst: Uid },
}

impl AskInfo<'_> {
    /// Python: info.get("may") or info.get("allow_none")
    pub fn noneable(&self) -> bool {
        self.may || self.allow_none == Some(true)
    }
}

pub trait Policy {
    /// Cards to put back from the opening hand.
    fn mulligan(&mut self, g: &Game, p: u8, hand: &[Uid]) -> Vec<Uid>;
    /// Index into `actions` (always non-empty).
    fn choose_action(&mut self, g: &Game, p: u8, actions: &[Action]) -> usize;
    /// Index into `options`, or None to decline.
    fn choose(
        &mut self,
        g: &Game,
        p: u8,
        kind: &'static str,
        options: &[Choice],
        info: &AskInfo,
    ) -> Option<usize>;
    /// A yes/no the sim answers with a fixed rule unless the policy overrides it (Python Game.decide).
    fn decide(
        &mut self,
        _g: &Game,
        _p: u8,
        _kind: &'static str,
        default: bool,
        _uid: Option<Uid>,
    ) -> bool {
        default
    }
    /// A pick the sim makes by a fixed rule (`default`, one of `options`) unless the policy overrides it
    /// (Python Game.prefer). Kinds: "luisa_from" (I CAN TAKE IT: whose damage to take), "twin_blades_own"
    /// (Wasabi with no opposing character to hit).
    fn prefer(&mut self, _g: &Game, _p: u8, _kind: &'static str, _options: &[Uid], default: Uid) -> Uid {
        default
    }
    /// For policies that log the questions they are asked (the replay check's scripted answers): the number of
    /// the last one.
    fn last_ask(&self) -> Option<usize> {
        None
    }
    /// generic.pick removes each pick from the option list it asked with, and Python's question log holds that
    /// same list, so the logged questions `asks` now show `len` options.
    fn options_shrunk(&mut self, _asks: &[usize], _len: usize) {}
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
        info: &AskInfo,
    ) -> Option<usize> {
        let n = options.len() + info.noneable() as usize;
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

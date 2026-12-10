//! The deep principles (bot/deep.rs): they read the opponent's unseen cards only as one pool, so redealing what the
//! player can't see leaves the position score and the hand-threat and safe-clock nudges unchanged; the bot names
//! resolve; deep bots finish games alone and under the search.
use std::cell::RefCell;
use std::rc::Rc;

use lorcana::bot::deep::{self, DeepCfg};
use lorcana::bot::roster;
use lorcana::bot::search::determinize;
use lorcana::cards::{by_id, deck};
use lorcana::game::{Action, Game};
use lorcana::policy::{AskInfo, Choice, Policy, RandomPolicy};
use lorcana::rng::PyRandom;
use lorcana::state::Uid;

fn dummies() -> [Box<dyn Policy>; 2] {
    [Box::new(RandomPolicy::new(1, None)), Box::new(RandomPolicy::new(2, None))]
}

struct Checker {
    inner: Box<dyn Policy>,
    rng: PyRandom,
    checked: Rc<RefCell<usize>>,
}

impl Policy for Checker {
    fn mulligan(&mut self, g: &Game, p: u8, hand: &[Uid]) -> Vec<Uid> {
        self.inner.mulligan(g, p, hand)
    }
    fn choose_action(&mut self, g: &Game, p: u8, actions: &[Action]) -> usize {
        let all = DeepCfg::all();
        // quests, challenges and the turn's end never touch the deck, so their nudges must match exactly
        let fixed: Vec<Action> =
            actions.iter().filter(|a| matches!(a, Action::Quest(_) | Action::Challenge(..) | Action::End)).cloned().collect();
        let base_pos = deep::position(g, p, &all);
        let base_l = deep::logits(g, p, &fixed, &all);
        for _ in 0..2 {
            let mut h = g.clone_with(dummies());
            determinize(&mut h, p, &mut self.rng);
            assert_eq!(base_pos, deep::position(&h, p, &all), "turn {}: position changed on a redeal", g.turn);
            assert_eq!(base_l, deep::logits(&h, p, &fixed, &all), "turn {}: nudges changed on a redeal", g.turn);
        }
        *self.checked.borrow_mut() += 1;
        self.inner.choose_action(g, p, actions)
    }
    fn choose(&mut self, g: &Game, p: u8, kind: &'static str, options: &[Choice], info: &AskInfo) -> Option<usize> {
        self.inner.choose(g, p, kind, options, info)
    }
}

#[test]
fn pieces_ignore_which_hidden_cards_are_in_hand() {
    let names = ["porfiry", "amber-steel-worlds", "circle-of-life-worlds", "emerald-ruby-worlds", "detectives-worlds", "princess-aggro-worlds"];
    let checked = Rc::new(RefCell::new(0usize));
    for s in 0..12u64 {
        let a = deck(names[(s as usize) % names.len()]).unwrap();
        let b = deck(names[(s as usize * 5 + 1) % names.len()]).unwrap();
        let mk = |k: u64| -> Box<dyn Policy> {
            Box::new(Checker { inner: roster::build("mooo-nodeep", s * 10 + k).unwrap(), rng: PyRandom::new(s * 99 + k), checked: checked.clone() })
        };
        let mut g = Game::new([&a, &b], [mk(1), mk(2)], s, Some((s % 2) as u8));
        g.play_game();
    }
    assert!(*checked.borrow() > 300, "only {} positions checked", checked.borrow());
}

#[test]
fn names_and_weights() {
    let s = roster::resolve("mooo-deep").unwrap();
    assert_eq!(s.cfg.deep, DeepCfg::all());
    let s = roster::resolve("mooo-deep@hand=2;par").unwrap();
    assert_eq!(s.cfg.deep, DeepCfg { hand: 2.0, par: 1.0, ..Default::default() });
    // on by default for the roster bots, off with "-nodeep" and for the Python-parity bots
    assert_eq!(roster::resolve("mooo").unwrap().cfg.deep, DeepCfg::all());
    assert!(!roster::resolve("mooo-nodeep").unwrap().cfg.deep.any());
    assert!(!roster::resolve("mooo-nodeep+search").unwrap().cfg.deep.any());
    assert!(!roster::resolve("mooo-v4").unwrap().cfg.deep.any());
    // under the search the pieces also score the leaves
    let s = roster::resolve("mooo-deep@safe+search").unwrap();
    let c = s.search.unwrap();
    assert!(c.leaf_deep > 0.0 && c.deep.safe == 1.0 && c.deep.hand == 0.0);
    assert!(roster::resolve("mooo-deep@nope").is_err());
}

#[test]
fn card_text_is_read() {
    // Strength of a Raging Fire: damage equal to our characters in play
    let d = by_id("9-201").unwrap();
    let a = &deep::info(d).answers;
    assert_eq!(a.len(), 1);
    assert_eq!((a[0].dmg, a[0].wipe), (-1, false));
    // Fire the Cannons!: 2 damage
    assert_eq!(deep::info(by_id("9-200").unwrap()).answers[0].dmg, 2);
    // an action is no engine
    assert_eq!(deep::engine(by_id("9-200").unwrap()), 0.0);
}

#[test]
fn deep_bots_finish_games() {
    let (a, b) = (deck("circle-of-life-worlds").unwrap(), deck("amber-steel-worlds").unwrap());
    for (i, name) in ["mooo-deep", "cody-deep@hand=4;engine=4", "mooo-deep+search:sims=12,depth=1"].iter().enumerate() {
        let me = roster::build(name, 7).unwrap();
        let them = roster::build("mooo", 8).unwrap();
        let mut g = Game::new([&a, &b], [me, them], 40 + i as u64, Some(0));
        g.play_game();
        assert!(g.ended, "{name} did not finish");
    }
}

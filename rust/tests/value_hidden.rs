//! The value model's inputs must not depend on anything the player can't see: redealing the opponent's unseen hand
//! and deck, giving those unseen cards other identities, and reshuffling the player's own deck leave them unchanged.
use std::cell::RefCell;
use std::rc::Rc;

use lorcana::bot::search::determinize;
use lorcana::cards::{card, deck};
use lorcana::game::{Action, Game};
use lorcana::policy::{AskInfo, Choice, Policy, RandomPolicy};
use lorcana::rng::PyRandom;
use lorcana::state::{Uid, Zone};
use lorcana::value::observe;

fn dummies() -> [Box<dyn Policy>; 2] {
    [Box::new(RandomPolicy::new(1, None)), Box::new(RandomPolicy::new(2, None))]
}

/// Give every card p can't see (opponent's unseen hand and deck) a random identity from `pool`.
fn rewrite_hidden(h: &mut Game, p: u8, rng: &mut PyRandom, pool: &[u16]) {
    let o = Game::opp(p);
    let op = h.pl(o);
    let unseen: Vec<Uid> = op.hand.iter().filter(|&&u| !op.known_hand.contains(u)).chain(op.deck.iter()).copied().collect();
    for u in unseen {
        h.cm(u).d = card(*rng.choice(pool));
    }
    h.refresh_auras();
}

struct Checker {
    inner: RandomPolicy,
    rng: PyRandom,
    pool: Vec<u16>,
    checked: Rc<RefCell<usize>>,
}

impl Policy for Checker {
    fn mulligan(&mut self, g: &Game, p: u8, hand: &[Uid]) -> Vec<Uid> {
        self.inner.mulligan(g, p, hand)
    }
    fn choose_action(&mut self, g: &Game, p: u8, actions: &[Action]) -> usize {
        for viewer in [p, Game::opp(p)] {
            let base = observe(g, viewer);
            for _ in 0..3 {
                let mut h = g.clone_with(dummies());
                rewrite_hidden(&mut h, viewer, &mut self.rng, &self.pool);
                determinize(&mut h, viewer, &mut self.rng);
                // the viewer's own deck: shuffled order and (for the opponent's sake) contents stay the viewer's
                let obs = observe(&h, viewer);
                assert_eq!(base, obs, "turn {} viewer {viewer}: features changed when hidden cards changed", g.turn);
            }
            *self.checked.borrow_mut() += 1;
        }
        self.inner.choose_action(g, p, actions)
    }
    fn choose(&mut self, g: &Game, p: u8, kind: &'static str, options: &[Choice], info: &AskInfo) -> Option<usize> {
        self.inner.choose(g, p, kind, options, info)
    }
}

#[test]
fn features_ignore_hidden_cards() {
    let names = ["porfiry", "amber-steel-worlds", "princess-aggro-worlds", "emerald-ruby-worlds", "detectives-worlds", "emerald-amethyst-red"];
    let mut pool: Vec<u16> = names.iter().flat_map(|n| deck(n).unwrap()).collect();
    pool.sort();
    pool.dedup();
    let checked = Rc::new(RefCell::new(0usize));
    for s in 0..24u64 {
        let a = deck(names[(s as usize) % names.len()]).unwrap();
        let b = deck(names[(s as usize * 5 + 1) % names.len()]).unwrap();
        let mk = |k: u64| -> Box<dyn Policy> {
            Box::new(Checker { inner: RandomPolicy::new(s * 10 + k, None), rng: PyRandom::new(s * 99 + k), pool: pool.clone(), checked: checked.clone() })
        };
        let mut g = Game::new([&a, &b], [mk(1), mk(2)], s, Some((s % 2) as u8));
        g.play_game();
    }
    assert!(*checked.borrow() > 1000, "only {} positions checked", checked.borrow());
    let _ = Zone::Hand;
}

//! The hand guesser (src/guess) sees only what the guessing player can: redealing the opponent's unseen hand and
//! deck leaves its inputs unchanged. Its redeal keeps every zone's size, keeps known hand cards in hand, and
//! "uniform" is exactly the search's original redeal.
use std::cell::RefCell;
use std::rc::Rc;

use lorcana::bot::search::determinize;
use lorcana::cards::deck;
use lorcana::game::{Action, Game};
use lorcana::guess::{observe, redeal, Guess, Obs};
use lorcana::policy::{AskInfo, Choice, Policy, RandomPolicy};
use lorcana::rng::PyRandom;
use lorcana::state::Uid;

fn dummies() -> [Box<dyn Policy>; 2] {
    [Box::new(RandomPolicy::new(1, None)), Box::new(RandomPolicy::new(2, None))]
}

/// The inputs without which copy is where: (card idx, copies, inputs) sorted.
fn key(o: &Obs) -> (usize, usize, Vec<(u16, usize, Vec<u32>)>) {
    let mut rows: Vec<(u16, usize, Vec<u32>)> =
        o.rows.iter().map(|r| (r.idx, r.uids.len(), r.x.iter().chain(r.c.iter()).map(|v| v.to_bits()).collect())).collect();
    rows.sort();
    (o.k, o.n, rows)
}

struct Checker {
    inner: RandomPolicy,
    rng: PyRandom,
    checked: Rc<RefCell<usize>>,
}

impl Policy for Checker {
    fn mulligan(&mut self, g: &Game, p: u8, hand: &[Uid]) -> Vec<Uid> {
        self.inner.mulligan(g, p, hand)
    }
    fn choose_action(&mut self, g: &Game, p: u8, actions: &[Action]) -> usize {
        for viewer in [p, Game::opp(p)] {
            let base = key(&observe(g, viewer));
            let o = Game::opp(viewer);
            for how in [Guess::Uniform, Guess::Model, Guess::Oracle] {
                let mut h = g.clone_with(dummies());
                redeal(&mut h, viewer, &mut self.rng, how);
                assert_eq!(base, key(&observe(&h, viewer)), "turn {}: inputs changed after a {how:?} redeal", g.turn);
                assert_eq!(h.pl(o).hand.len(), g.pl(o).hand.len());
                assert_eq!(h.pl(o).deck.len(), g.pl(o).deck.len());
                for &u in g.pl(o).hand.iter().filter(|&&u| g.pl(o).known_hand.contains(u)) {
                    assert!(h.pl(o).hand.contains(&u), "a known hand card left the hand");
                }
                for &u in h.pl(o).hand.iter() {
                    assert_eq!(h.c(u).zone, lorcana::state::Zone::Hand);
                }
                if how == Guess::Oracle {
                    assert_eq!(h.pl(o).hand, g.pl(o).hand);
                }
            }
            // uniform = determinize, draw for draw
            let (mut a, mut b) = (g.clone_with(dummies()), g.clone_with(dummies()));
            let s = self.rng.getrandbits(32);
            redeal(&mut a, viewer, &mut PyRandom::new(s), Guess::Uniform);
            determinize(&mut b, viewer, &mut PyRandom::new(s));
            assert_eq!(a.pl(o).hand, b.pl(o).hand);
            assert_eq!(a.pl(o).deck, b.pl(o).deck);
            *self.checked.borrow_mut() += 1;
        }
        self.inner.choose_action(g, p, actions)
    }
    fn choose(&mut self, g: &Game, p: u8, kind: &'static str, options: &[Choice], info: &AskInfo) -> Option<usize> {
        self.inner.choose(g, p, kind, options, info)
    }
}

#[test]
fn guesser_sees_only_public_information() {
    let names = ["porfiry", "amber-steel-worlds", "princess-aggro-worlds", "emerald-ruby-worlds", "detectives-worlds", "emerald-amethyst-red"];
    let checked = Rc::new(RefCell::new(0usize));
    for s in 0..16u64 {
        let a = deck(names[(s as usize) % names.len()]).unwrap();
        let b = deck(names[(s as usize * 5 + 1) % names.len()]).unwrap();
        let mk = |k: u64| -> Box<dyn Policy> {
            Box::new(Checker { inner: RandomPolicy::new(s * 10 + k, None), rng: PyRandom::new(s * 99 + k), checked: checked.clone() })
        };
        let mut g = Game::new([&a, &b], [mk(1), mk(2)], s, Some((s % 2) as u8));
        g.play_game();
    }
    assert!(*checked.borrow() > 500, "only {} positions checked", checked.borrow());
}

#[test]
fn hand_probs_add_up() {
    // the model's chances over the unseen cards come out near the unseen hand size
    let a = deck("porfiry").unwrap();
    let b = deck("emerald-ruby-worlds").unwrap();
    let mut g = Game::new([&a, &b], dummies(), 5, Some(0));
    g.setup().unwrap();
    for _ in 0..6 {
        g.take_turn().unwrap();
    }
    let probs = lorcana::guess::hand_probs(&g, 0);
    let k = g.pl(1).hand.len() as f64;
    let sum: f64 = probs.iter().map(|x| x.1).sum();
    assert!(probs.len() == g.pl(1).hand.len() + g.pl(1).deck.len());
    assert!((sum - k).abs() < 0.5 * k + 1.0, "sum {sum} vs hand {k}");
}

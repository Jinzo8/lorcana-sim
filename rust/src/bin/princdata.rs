//! Training rows for the principles head of the search leaf (tools/princ_head.py): bot games over many deck
//! pairs; at the start of every turn, from both players' sides: game id, p, value-model logit, the principles
//! features (bot/principles.rs), and later whether p won.
//!
//! princdata <games> <bot-a> <bot-b> <seed> <deck>... > rows.jsonl
use std::cell::RefCell;
use std::rc::Rc;

use lorcana::bot::principles::features;
use lorcana::bot::roster;
use lorcana::cards::deck;
use lorcana::game::Action;
use lorcana::policy::{AskInfo, Choice, Policy};
use lorcana::state::Uid;
use lorcana::Game;

type Rows = Rc<RefCell<Vec<(u8, f64, [f64; 10])>>>;

struct Rec {
    inner: Box<dyn Policy>,
    rows: Rows,
    last: Rc<RefCell<i32>>,
}

impl Policy for Rec {
    fn mulligan(&mut self, g: &Game, p: u8, hand: &[Uid]) -> Vec<Uid> {
        self.inner.mulligan(g, p, hand)
    }
    fn choose_action(&mut self, g: &Game, p: u8, actions: &[Action]) -> usize {
        if *self.last.borrow() != g.turn {
            *self.last.borrow_mut() = g.turn;
            for q in 0..2u8 {
                let v = lorcana::value::model().logit(g, q);
                self.rows.borrow_mut().push((q, v, features(g, q)));
            }
        }
        self.inner.choose_action(g, p, actions)
    }
    fn choose(&mut self, g: &Game, p: u8, k: &'static str, o: &[Choice], i: &AskInfo) -> Option<usize> {
        self.inner.choose(g, p, k, o, i)
    }
    fn decide(&mut self, g: &Game, p: u8, k: &'static str, d: bool, u: Option<Uid>) -> bool {
        self.inner.decide(g, p, k, d, u)
    }
}

fn main() {
    let a: Vec<String> = std::env::args().collect();
    let n: u64 = a[1].parse().unwrap();
    let (ba, bb) = (&a[2], &a[3]);
    let seed: u64 = a[4].parse().unwrap();
    let decks: Vec<Vec<u16>> = a[5..].iter().map(|d| deck(d).expect("deck")).collect();
    let mut rng = seed;
    let mut next = || {
        rng = rng.wrapping_mul(6364136223846793005).wrapping_add(1442695040888963407);
        rng >> 33
    };
    for gi in 0..n {
        let (i, j) = (next() as usize % decks.len(), next() as usize % decks.len());
        let rows: Rows = Rc::new(RefCell::new(vec![]));
        let last = Rc::new(RefCell::new(-1));
        let s = seed * 1_000_000 + gi;
        let p0 = Box::new(Rec { inner: roster::build(ba, s * 31 + 1).unwrap(), rows: rows.clone(), last: last.clone() });
        let p1 = Box::new(Rec { inner: roster::build(bb, s * 31 + 2).unwrap(), rows: rows.clone(), last: last.clone() });
        let mut g = Game::new([&decks[i], &decks[j]], [p0, p1], s, Some((gi % 2) as u8));
        let w = g.play_game();
        let Some(w) = w else { continue };
        for (q, v, f) in rows.borrow().iter() {
            println!("{{\"g\":{gi},\"p\":{q},\"win\":{},\"v\":{v},\"f\":{:?}}}", (*q == w) as u8, f);
        }
    }
}

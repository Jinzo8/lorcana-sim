//! The tree search (bot/mcts.rs): it plays whole games, is repeatable, and every walk goes through the hand
//! guesser hook (SearchPolicy::guess).
use std::sync::atomic::{AtomicUsize, Ordering};
use std::sync::Arc;

use lorcana::bot::human::{bot_config, HumanPolicy};
use lorcana::bot::roster::{self, resolve};
use lorcana::bot::search::{determinize, HandGuess, SearchPolicy};
use lorcana::cards::deck;
use lorcana::policy::Policy;
use lorcana::rng::PyRandom;
use lorcana::Game;

const NAME: &str = "mooo+search:algo=mcts,iters=24,depth=2";

fn play(seed: u64) -> (Option<u8>, i32) {
    let (a, b) = (deck("porfiry").unwrap(), deck("amber-steel-worlds").unwrap());
    let me = roster::build(NAME, seed).unwrap();
    let them = roster::build("mooo", seed + 1).unwrap();
    let mut g = Game::new([&a, &b], [me, them], seed, Some(0));
    let w = g.play_game();
    (w, g.turn)
}

#[test]
fn mcts_plays_repeatable_games() {
    assert_eq!(resolve(NAME).unwrap().search.unwrap().algo, "mcts");
    let x = play(11);
    assert!(x.1 > 2);
    assert_eq!(x, play(11));
}

struct Counting(Arc<AtomicUsize>);
impl HandGuess for Counting {
    fn redeal(&self, h: &mut Game, p: u8, rng: &mut PyRandom) {
        self.0.fetch_add(1, Ordering::Relaxed);
        determinize(h, p, rng)
    }
}

#[test]
fn every_walk_uses_the_hand_guesser() {
    let calls = Arc::new(AtomicUsize::new(0));
    let cfg = resolve(NAME).unwrap().search.unwrap();
    let mut sp = SearchPolicy::wrap(Box::new(HumanPolicy::new(bot_config("mooo").unwrap(), 5)), cfg, 5);
    sp.guess = Arc::new(Counting(calls.clone()));
    let stats = Arc::new(std::sync::Mutex::new(0u64));
    struct S(SearchPolicy, Arc<std::sync::Mutex<u64>>);
    impl Policy for S {
        fn mulligan(&mut self, g: &Game, p: u8, hand: &[lorcana::Uid]) -> Vec<lorcana::Uid> {
            self.0.mulligan(g, p, hand)
        }
        fn choose_action(&mut self, g: &Game, p: u8, a: &[lorcana::Action]) -> usize {
            let i = self.0.choose_action(g, p, a);
            *self.1.lock().unwrap() = self.0.stats.rollouts;
            i
        }
        fn choose(&mut self, g: &Game, p: u8, k: &'static str, o: &[lorcana::policy::Choice], info: &lorcana::policy::AskInfo) -> Option<usize> {
            self.0.choose(g, p, k, o, info)
        }
    }
    let (a, b) = (deck("porfiry").unwrap(), deck("amber-steel-worlds").unwrap());
    let mut g = Game::new([&a, &b], [Box::new(S(sp, stats.clone())), roster::build("mooo", 6).unwrap()], 3, Some(0));
    g.play_game();
    let walks = *stats.lock().unwrap() as usize;
    assert!(walks > 0);
    // one redeal per walk, plus the redealt copies the bot ranks and answers effects on
    assert!(calls.load(Ordering::Relaxed) >= walks);
}

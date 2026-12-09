//! Micro-benchmarks of the hot paths MCTS/lookahead use: legal_actions and clone (cf. Python Game.clone).
use std::hint::black_box;
use std::time::Instant;

use lorcana::cards::deck;
use lorcana::policy::{Policy, RandomPolicy};
use lorcana::Game;

fn pols(a: u64, b: u64) -> [Box<dyn Policy>; 2] {
    [
        Box::new(RandomPolicy::new(a, None)),
        Box::new(RandomPolicy::new(b, None)),
    ]
}

fn main() {
    let mut g = Game::new(
        [
            &deck("porfiry").unwrap(),
            &deck("amber-steel-worlds").unwrap(),
        ],
        pols(1, 2),
        5,
        Some(0),
    );
    g.setup().unwrap();
    for _ in 0..8 {
        g.take_turn().unwrap();
    }
    let n = 2_000_000;
    let t = Instant::now();
    for _ in 0..n {
        black_box(g.legal_actions());
    }
    println!(
        "rust legal_actions: {:.3} us",
        t.elapsed().as_secs_f64() * 1e6 / n as f64
    );
    let t = Instant::now();
    for _ in 0..n {
        let h = g.clone_with(pols(3, 4));
        black_box(h.legal_actions());
    }
    println!(
        "rust clone+legal_actions (2 new seeded policies): {:.3} us",
        t.elapsed().as_secs_f64() * 1e6 / n as f64
    );
    let t = Instant::now();
    for _ in 0..n {
        black_box(pols(3, 4));
    }
    println!(
        "  of which seeding 2 policy RNGs: {:.3} us",
        t.elapsed().as_secs_f64() * 1e6 / n as f64
    );
    let t = Instant::now();
    for _ in 0..n {
        black_box(g.cards.clone());
        black_box(g.players.clone());
    }
    println!(
        "  of which cards+players copy: {:.3} us",
        t.elapsed().as_secs_f64() * 1e6 / n as f64
    );
}

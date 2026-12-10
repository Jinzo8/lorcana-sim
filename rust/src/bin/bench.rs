//! Random-playout throughput (compare with parity/py_bench.py).
//! Usage: bench [deck-a] [deck-b] [n-games] [threads]
use std::time::Instant;

use lorcana::cards::deck;
use lorcana::policy::{Policy, RandomPolicy};
use lorcana::Game;

fn run(a: &[u16], b: &[u16], seeds: std::ops::Range<u64>) -> (u64, u64, [u64; 3]) {
    let (mut turns, mut decisions, mut wins) = (0u64, 0u64, [0u64; 3]);
    for s in seeds {
        let pols: [Box<dyn Policy>; 2] = [
            Box::new(RandomPolicy::new(s * 1000 + 1, None)),
            Box::new(RandomPolicy::new(s * 1000 + 2, None)),
        ];
        let mut g = Game::new([a, b], pols, s, Some((s % 2) as u8));
        let w = g.play_game();
        turns += g.turn as u64;
        decisions += g
            .players
            .iter()
            .map(|p| p.turn_stats.len() as u64)
            .sum::<u64>();
        wins[w.map(|x| x as usize).unwrap_or(2)] += 1;
    }
    (turns, decisions, wins)
}

fn main() {
    let args: Vec<String> = std::env::args().collect();
    let a = deck(args.get(1).map(|s| s.as_str()).unwrap_or("porfiry")).unwrap();
    let b = deck(
        args.get(2)
            .map(|s| s.as_str())
            .unwrap_or("amber-steel-worlds"),
    )
    .unwrap();
    let n: u64 = args.get(3).and_then(|s| s.parse().ok()).unwrap_or(20000);
    let threads: u64 = args.get(4).and_then(|s| s.parse().ok()).unwrap_or(1);
    let t0 = Instant::now();
    let per = n / threads;
    let handles: Vec<_> = (0..threads)
        .map(|i| {
            std::thread::spawn({
                let (a, b) = (a.clone(), b.clone());
                move || run(&a, &b, 1 + i * per..1 + (i + 1) * per)
            })
        })
        .collect();
    let (mut turns, mut wins) = (0u64, [0u64; 3]);
    for h in handles {
        let (t, _, w) = h.join().unwrap();
        turns += t;
        for k in 0..3 {
            wins[k] += w[k];
        }
    }
    let dt = t0.elapsed().as_secs_f64();
    let games = per * threads;
    println!(
        "rust: {games} random games on {threads} thread(s) in {dt:.2}s = {:.0} games/s ({:.1} us/game), avg {:.1} turns, wins {:?}",
        games as f64 / dt,
        dt * 1e6 / games as f64,
        turns as f64 / games as f64,
        wins
    );
}

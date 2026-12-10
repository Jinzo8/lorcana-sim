//! Writes the parity trace of N random games (compare with parity/py_trace.py).
//! Usage: trace <deck-a> <deck-b> <first-seed> <n-games>
use std::cell::RefCell;
use std::rc::Rc;

use lorcana::cards::deck;
use lorcana::policy::RandomPolicy;
use lorcana::{trace, Game};

fn main() {
    let args: Vec<String> = std::env::args().collect();
    let a = deck(&args[1]).expect("unknown deck");
    let b = deck(&args[2]).expect("unknown deck");
    let seed0: u64 = args[3].parse().unwrap();
    let n: u64 = args[4].parse().unwrap();
    let mut out = String::new();
    for s in seed0..seed0 + n {
        let buf = Rc::new(RefCell::new(Vec::new()));
        let pols: [Box<dyn lorcana::policy::Policy>; 2] = [
            Box::new(RandomPolicy::new(s * 1000 + 1, Some(buf.clone()))),
            Box::new(RandomPolicy::new(s * 1000 + 2, Some(buf.clone()))),
        ];
        let mut g = Game::new([&a, &b], pols, s, Some((s % 2) as u8));
        let w = g.play_game();
        out += &format!("GAME {s}\n");
        for line in buf.borrow().iter() {
            out += line;
            out.push('\n');
        }
        out += &format!(
            "{}\nRESULT {} T{}\n",
            trace::dump(&g),
            w.map(|x| x.to_string()).unwrap_or("None".into()),
            g.turn
        );
    }
    print!("{out}");
}

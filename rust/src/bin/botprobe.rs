//! Bot parity probe: random games (as the `trace` binary) that log the bots' position functions at every
//! decision, so they can be compared with parity/py_botprobe.py value by value.
//! Usage: botprobe <deck-a> <deck-b> <first-seed> <n-games>
use std::cell::RefCell;
use std::rc::Rc;

use lorcana::bot::probe;
use lorcana::cards::deck;
use lorcana::game::Action;
use lorcana::policy::{AskInfo, Choice, Policy, RandomPolicy, TraceBuf};
use lorcana::{Game, Uid};

struct Probe {
    inner: RandomPolicy,
    out: TraceBuf,
}

impl Policy for Probe {
    fn mulligan(&mut self, g: &Game, p: u8, hand: &[Uid]) -> Vec<Uid> {
        self.inner.mulligan(g, p, hand)
    }
    fn choose_action(&mut self, g: &Game, p: u8, actions: &[Action]) -> usize {
        self.out.borrow_mut().extend(probe::lines(g, p, actions));
        self.inner.choose_action(g, p, actions)
    }
    fn choose(&mut self, g: &Game, p: u8, kind: &'static str, options: &[Choice], info: &AskInfo) -> Option<usize> {
        self.inner.choose(g, p, kind, options, info)
    }
}

fn main() {
    let args: Vec<String> = std::env::args().collect();
    let a = deck(&args[1]).expect("unknown deck");
    let b = deck(&args[2]).expect("unknown deck");
    let seed0: u64 = args[3].parse().unwrap();
    let n: u64 = args[4].parse().unwrap();
    let mut out = String::new();
    for s in seed0..seed0 + n {
        let buf: TraceBuf = Rc::new(RefCell::new(Vec::new()));
        let pols: [Box<dyn Policy>; 2] = [
            Box::new(Probe { inner: RandomPolicy::new(s * 1000 + 1, None), out: buf.clone() }),
            Box::new(Probe { inner: RandomPolicy::new(s * 1000 + 2, None), out: buf.clone() }),
        ];
        let mut g = Game::new([&a, &b], pols, s, Some((s % 2) as u8));
        g.play_game();
        out += &format!("GAME {s}\n");
        for line in buf.borrow().iter() {
            out += line;
            out.push('\n');
        }
    }
    print!("{out}");
}

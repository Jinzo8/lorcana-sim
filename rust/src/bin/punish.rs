//! How often a bot takes a free kill on an exposed quester (results/quest-exposure).
//!
//!     punish <bot> <opponent bot> <games per deck pair> [seed]
//!
//! At the start of each of the bot's turns, an opposing character is "exposed" when it is exerted and one of the
//! bot's characters could challenge it, banish it and survive (bot/expose.rs `killers`). The tool counts how many of
//! those the bot then challenges that turn. Humans in the spectated games (results/spectate-2026-12-10) challenged
//! 38% of them by the same count with printed stats.
use std::cell::RefCell;
use std::rc::Rc;

use lorcana::bot::expose::killers;
use lorcana::bot::roster;
use lorcana::cards::deck;
use lorcana::policy::{AskInfo, Choice, Policy};
use lorcana::{Action, Game, Uid};

const DECKS: [&str; 9] = [
    "amber-steel-worlds",
    "circle-of-life-worlds",
    "detectives-worlds",
    "princess-aggro-worlds",
    "emerald-amethyst-red",
    "amethyst-steel-ccq",
    "amethyst-ruby-glasgow",
    "emerald-steel-mexico",
    "amber-amethyst-glasgow",
];

#[derive(Default)]
struct Count {
    turns: u64,
    exposed: u64,
    taken: u64,
}

struct Watch {
    pol: Box<dyn Policy>,
    count: Option<Rc<RefCell<Count>>>,
    turn: i32,
    open: Vec<Uid>,
}

impl Policy for Watch {
    fn typed_decisions(&self) -> bool {
        self.pol.typed_decisions()
    }
    fn tracks_calls(&self) -> bool {
        self.pol.tracks_calls()
    }
    fn has_decide(&self) -> bool {
        self.pol.has_decide()
    }
    fn has_prefer(&self) -> bool {
        self.pol.has_prefer()
    }
    fn mulligan(&mut self, g: &Game, p: u8, hand: &[Uid]) -> Vec<Uid> {
        self.pol.mulligan(g, p, hand)
    }
    fn choose_action(&mut self, g: &Game, p: u8, actions: &[Action]) -> usize {
        if let Some(c) = &self.count {
            if g.turn != self.turn {
                self.turn = g.turn;
                let o = Game::opp(p);
                self.open = g
                    .pl(o)
                    .play
                    .iter()
                    .copied()
                    .filter(|&u| g.c(u).d.is_char() && g.c(u).exerted && !killers(g, u).is_empty())
                    .collect();
                let mut c = c.borrow_mut();
                if !self.open.is_empty() {
                    c.turns += 1;
                    c.exposed += self.open.len() as u64;
                }
            }
        }
        let i = self.pol.choose_action(g, p, actions);
        if let (Some(c), Action::Challenge(_, t)) = (&self.count, &actions[i]) {
            if let Some(k) = self.open.iter().position(|u| u == t) {
                self.open.remove(k);
                c.borrow_mut().taken += 1;
            }
        }
        i
    }
    fn choose(&mut self, g: &Game, p: u8, kind: &'static str, options: &[Choice], info: &AskInfo) -> Option<usize> {
        self.pol.choose(g, p, kind, options, info)
    }
}

fn main() {
    let args: Vec<String> = std::env::args().collect();
    let (bot, opp) = (&args[1], &args[2]);
    let n: u64 = args[3].parse().unwrap();
    let seed0: u64 = args.get(4).map(|s| s.parse().unwrap()).unwrap_or(1);
    let count = Rc::new(RefCell::new(Count::default()));
    let mut s = seed0;
    for da in DECKS {
        for db in DECKS {
            for _ in 0..n {
                s += 1;
                let (a, b) = (deck(da).unwrap(), deck(db).unwrap());
                let pols: [Box<dyn Policy>; 2] = [
                    Box::new(Watch { pol: roster::build(bot, s * 1000 + 1).unwrap(), count: Some(count.clone()), turn: -1, open: vec![] }),
                    Box::new(Watch { pol: roster::build(opp, s * 1000 + 2).unwrap(), count: None, turn: -1, open: vec![] }),
                ];
                let mut g = Game::new([&a, &b], pols, s, Some((s % 2) as u8));
                g.play_game();
            }
        }
    }
    let c = count.borrow();
    println!(
        "{bot} vs {opp}: {} turns with an exposed opposing character, {} exposed, challenged {} ({:.0}%)",
        c.turns,
        c.exposed,
        c.taken,
        100.0 * c.taken as f64 / c.exposed.max(1) as f64
    );
}

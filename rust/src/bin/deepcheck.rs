//! Do the deep principles' position terms (bot/deep.rs `position`) know something the value model doesn't?
//!
//!   deepcheck [--games 2000] [--seed 1] [--bots mooo,cody,matt] > rows.csv
//!
//! Plays bot games over the league's deck pairings and, at a sample of the decisions, writes one row for the player
//! to move: game, turn, the value model's win logit, the hand, safe and par position terms (each at weight 1, in
//! lore), and whether that player won. tools/deep_check.py fits win ~ value logit + terms on held-out games.
use std::cell::RefCell;
use std::rc::Rc;

use lorcana::bot::deep::{self, DeepCfg};
use lorcana::bot::roster;
use lorcana::cards::deck;
use lorcana::game::{Action, Game};
use lorcana::policy::{AskInfo, Choice, Policy};
use lorcana::rng::PyRandom;
use lorcana::state::Uid;

const DECKS: [&str; 8] = [
    "porfiry", "porfiry-v1", "amber-steel-worlds", "circle-of-life-worlds", "detectives-worlds", "princess-aggro-worlds",
    "emerald-ruby-worlds", "emerald-amethyst-red",
];

type Rows = Rc<RefCell<Vec<(u8, i32, f64, [f64; 3])>>>;

struct Rec {
    inner: Box<dyn Policy>,
    rng: PyRandom,
    rows: Rows,
}

impl Policy for Rec {
    fn typed_decisions(&self) -> bool {
        self.inner.typed_decisions()
    }
    fn tracks_calls(&self) -> bool {
        self.inner.tracks_calls()
    }
    fn has_decide(&self) -> bool {
        self.inner.has_decide()
    }
    fn has_prefer(&self) -> bool {
        self.inner.has_prefer()
    }
    fn mulligan(&mut self, g: &Game, p: u8, hand: &[Uid]) -> Vec<Uid> {
        self.inner.mulligan(g, p, hand)
    }
    fn choose_action(&mut self, g: &Game, p: u8, actions: &[Action]) -> usize {
        if self.rng.random() < 0.15 {
            let v = lorcana::value::win_prob(g, p).clamp(1e-6, 1.0 - 1e-6);
            let one = |c: DeepCfg| deep::position(g, p, &c);
            let terms = [
                one(DeepCfg { hand: 1.0, ..Default::default() }),
                one(DeepCfg { safe: 1.0, ..Default::default() }),
                one(DeepCfg { par: 1.0, ..Default::default() }),
            ];
            self.rows.borrow_mut().push((p, g.turn, (v / (1.0 - v)).ln(), terms));
        }
        self.inner.choose_action(g, p, actions)
    }
    fn choose(&mut self, g: &Game, p: u8, kind: &'static str, options: &[Choice], info: &AskInfo) -> Option<usize> {
        self.inner.choose(g, p, kind, options, info)
    }
}

fn arg<'a>(args: &'a [String], name: &str) -> Option<&'a str> {
    args.iter().position(|a| a == name).and_then(|i| args.get(i + 1)).map(|s| s.as_str())
}

fn main() {
    let args: Vec<String> = std::env::args().collect();
    let games: u64 = arg(&args, "--games").map_or(2000, |x| x.parse().unwrap());
    let seed0: u64 = arg(&args, "--seed").map_or(1, |x| x.parse().unwrap());
    let bots: Vec<&str> = arg(&args, "--bots").unwrap_or("mooo,cody,matt").split(',').collect();
    println!("game,deck,opp_deck,turn,value_logit,hand,safe,par,won");
    for i in 0..games {
        let s = seed0 + i;
        let (da, db) = (DECKS[(i % 8) as usize], DECKS[((i / 8) % 8) as usize]);
        let rows: Rows = Rc::new(RefCell::new(vec![]));
        let mk = |k: u64| -> Box<dyn Policy> {
            let bot = bots[((i / 64 + k) % bots.len() as u64) as usize];
            Box::new(Rec { inner: roster::build(bot, s * 13 + k).unwrap(), rng: PyRandom::new(s * 7 + k), rows: rows.clone() })
        };
        let mut g = Game::new([&deck(da).unwrap(), &deck(db).unwrap()], [mk(1), mk(2)], s, Some((i % 2) as u8));
        let Some(w) = g.play_game() else { continue };
        for (p, turn, v, t) in rows.borrow().iter() {
            let (d, od) = if *p == 0 { (da, db) } else { (db, da) };
            println!("{i},{d},{od},{turn},{v:.4},{:.4},{:.4},{:.4},{}", t[0], t[1], t[2], (*p == w) as u8);
        }
    }
}

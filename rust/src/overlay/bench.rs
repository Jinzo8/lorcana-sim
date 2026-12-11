//! The overlay as a player, for rust/src/bin/overlay_bench.rs and tools/overlay_bench.py: every move is what the
//! overlay would suggest (`line::search_line_ex`, the plan's first move), asked afresh on a redealt copy of the game,
//! so it never sees hidden cards and keeps nothing between calls, as the real overlay. Mulligans and effect choices
//! come from the roster bot (in live play the person makes those, with the overlay's mulligan advice).

use std::cell::Cell;
use std::rc::Rc;

use super::line;
use crate::bot::roster;
use crate::game::{Action, Game};
use crate::policy::{AskInfo, Choice, Policy};
use crate::state::Uid;

pub struct OverlayPolicy {
    bot: String,
    seed: u64,
    n: u64,
    steps: usize,
    base: Box<dyn Policy>,
    /// counters, shared with whoever made the policy: [calls, calls that planned the turn (an ink or an information
    /// move was legal), calls where the plan's order changed the search's own move]
    pub stats: Rc<Cell<[u64; 3]>>,
}

impl OverlayPolicy {
    pub fn new(bot: &str, seed: u64) -> Result<Self, String> {
        line::searcher(bot, seed)?;
        Ok(OverlayPolicy { bot: bot.to_string(), seed, n: 0, steps: 12, base: roster::build(bot, seed)?, stats: Default::default() })
    }
}

fn mix(mut x: u64) -> u64 {
    x = x.wrapping_add(0x9E37_79B9_7F4A_7C15);
    x = (x ^ (x >> 30)).wrapping_mul(0xBF58_476D_1CE4_E5B9);
    x = (x ^ (x >> 27)).wrapping_mul(0x94D0_49BB_1331_11EB);
    x ^ (x >> 31)
}

impl Policy for OverlayPolicy {
    fn mulligan(&mut self, g: &Game, p: u8, hand: &[Uid]) -> Vec<Uid> {
        self.base.mulligan(g, p, hand)
    }
    fn choose_action(&mut self, g: &Game, p: u8, actions: &[Action]) -> usize {
        if actions.len() == 1 {
            return 0;
        }
        self.n += 1;
        let s = mix(self.seed ^ mix(self.n)) % (1 << 40);
        // the position as the player knows it: their own deck order and the opponent's hand redealt
        let [a0, a1] = line::policies(&self.bot, s, p).expect("overlay bot");
        let mut h = g.clone_with([a0, a1]);
        let mut rng = crate::rng::PyRandom::new(mix(s ^ 0x0E21) >> 11);
        crate::bot::search::determinize(&mut h, p, &mut rng);
        h.rng = crate::rng::PyRandom::new(mix(s ^ 0xABCD) >> 11);
        // the plan's order can only change the first move when an ink or an information move is legal now (it only
        // moves a move to the front where it is legal there); otherwise the search's own move is the suggestion
        let planned = actions.iter().any(|a| matches!(a, Action::Ink(_)) || crate::bot::sanity::info_move(g, a));
        let mut pol = line::searcher(&self.bot, s).expect("overlay bot");
        let acts = line::known_only(&h, h.legal_actions());
        let own = acts[pol.choose_action(&h, p, &acts)].clone();
        let a = if planned {
            line::search_line_ex(&h, &self.bot, s, p, self.steps, &[]).expect("overlay line").plan[0].clone()
        } else {
            own.clone()
        };
        let mut c = self.stats.get();
        c[0] += 1;
        c[1] += planned as u64;
        c[2] += (a != own) as u64;
        self.stats.set(c);
        actions.iter().position(|b| *b == a).expect("the overlay picked an illegal move")
    }
    fn choose(&mut self, g: &Game, p: u8, kind: &'static str, options: &[Choice], info: &AskInfo) -> Option<usize> {
        self.base.choose(g, p, kind, options, info)
    }
    fn typed_decisions(&self) -> bool {
        self.base.typed_decisions()
    }
}

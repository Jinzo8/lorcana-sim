//! A look-ahead search written natively for the Rust engine (the Python LookaheadPolicy, "Optimus", was the design
//! reference; it is not a port and has no parity check).
//!
//! The search is not tied to one bot: `Searching<B>` wraps any bot `B` that implements `Searchable`. The bot keeps
//! its own mulligans and effect choices and proposes its moves; the search plays its best few moves out and picks
//! one. Which bots may use it, and with what settings, is decided per bot in bot/roster.rs.
//!
//! At each move with a real choice:
//!   1. Candidates: the bot's own pick plus the `top_k` best non-ink moves by the bot's move scores
//!      (`Searchable::move_scores`), after the rules-only pruning every bot uses. The hard rules (lethal quest,
//!      lethal defense) are applied first.
//!   2. Hidden information is handled by determinization: each of `samples` worlds deals the opponent a new hand
//!      from the cards we have not seen (their hand and deck pooled and shuffled; cards known to be in their hand,
//!      such as a bounced character, stay there), shuffles our own deck, and gives the copy its own RNG. The real
//!      opponent hand, the real deck orders and the real RNG are never read: candidates, priors and hard rules are
//!      all computed on a sampled world.
//!   3. Every candidate is played on the same worlds with the same rollout seeds (common random numbers): the move,
//!      the rest of our turn, then `turns` more whole turns (1 = the opponent's reply), both sides played by the
//!      rollout bot. The leaf is scored as a chance to win: 1 / 0 for a finished game, else win_prob(evaluate).
//!   4. Pick the best mean, plus a small tie-break toward the bot's favourite move.
//!
//! Assumption: the opponent's decklist is known (the pool of unseen cards is their real remaining cards), as in
//! Python's determinize() default. Face-down inkwell cards are left as they are.
//! Mulligans and effect choices ("choose ...") are the wrapped bot's (effect choices see a sampled world).

use super::eval::evaluate;
use super::hardrules;
use super::greedy::Greedy;
use super::human::{bot_config, BotConfig, HumanPolicy};
use super::sanity;
use crate::game::{Action, Game};
use crate::policy::{AskInfo, Choice, Policy};
use crate::rng::PyRandom;
use crate::state::{Res, Uid, Zone};

#[derive(Clone, Debug)]
pub struct SearchConfig {
    /// non-ink candidates taken from the bot's ranking (its own pick is always a candidate too)
    pub top_k: usize,
    /// determinized worlds per decision
    pub samples: usize,
    /// whole turns played after the rest of our turn (1 = the opponent's reply)
    pub turns: u32,
    /// bot that plays both sides in the rollouts
    pub rollout: BotConfig,
    /// tie-break: chance-to-win added per unit of the bot's move score (capped at `prior_cap` units below the top)
    pub prior_w: f64,
    pub prior_cap: f64,
    /// overrule the bot's own pick only when another candidate's mean chance to win is higher by this much
    pub margin: f64,
    /// leaf score: false = win_prob(evaluate), true = sigmoid(learned win model)
    pub learned_leaf: bool,
}

impl Default for SearchConfig {
    fn default() -> Self {
        SearchConfig {
            top_k: 5,
            samples: 6,
            turns: 1,
            rollout: bot_config("matt").unwrap(),
            prior_w: 0.004,
            prior_cap: 5.0,
            margin: 0.0,
            learned_leaf: false,
        }
    }
}

#[derive(Clone, Debug, Default)]
pub struct SearchStats {
    /// decisions searched, decisions answered without search, rollouts played
    pub searched: u64,
    pub trivial: u64,
    pub rollouts: u64,
    /// searched decisions where the search overruled the bot's own pick
    pub overruled: u64,
}

/// What a bot gives the search. Both methods have defaults, so any bot can be wrapped.
pub trait Searchable: Policy {
    /// The move the bot would make on its own (index into `actions`). It is always a candidate.
    fn own_pick(&mut self, g: &Game, p: u8, actions: &[Action]) -> usize {
        self.choose_action(g, p, actions)
    }
    /// How much the bot likes each move, higher is better (any scale; the tie-break prior is in these units).
    /// Default: the greedy one-step evaluation of the position after the move.
    fn move_scores(&mut self, g: &Game, p: u8, actions: &[Action]) -> Vec<f64> {
        let gr = Greedy::default();
        actions.iter().map(|a| gr.score_single(g, p, a) / 3.0).collect()
    }
}

impl Searchable for HumanPolicy {
    fn own_pick(&mut self, g: &Game, p: u8, actions: &[Action]) -> usize {
        let a = self.choose_action_py(g, p, actions);
        actions.iter().position(|b| *b == a).expect("bot picked an illegal action")
    }
    /// log P_human + the bot's lean, one-step gain and trade terms (what HumanPolicy samples from)
    fn move_scores(&mut self, g: &Game, p: u8, actions: &[Action]) -> Vec<f64> {
        self.scores(g, p, actions).0
    }
}

/// A bot with the look-ahead search on top.
pub struct Searching<B: Searchable> {
    pub cfg: SearchConfig,
    pub bot: B,
    pub rng: PyRandom,
    pub stats: SearchStats,
}

/// ai.win_prob: evaluation -> chance to win (fitted on 7,000 self-play positions in Python)
pub fn win_prob(e: f64) -> f64 {
    if e >= 1e5 {
        return 1.0;
    }
    if e <= -1e5 {
        return 0.0;
    }
    1.0 / (1.0 + (-(e / 25.0 + 0.6).clamp(-50.0, 50.0)).exp())
}

fn leaf_value(h: &Game, p: u8, learned: bool) -> f64 {
    if h.ended {
        return match h.winner {
            Some(w) if w == p => 1.0,
            None => 0.5,
            _ => 0.0,
        };
    }
    if learned {
        1.0 / (1.0 + (-super::eval::win_logit(h, p).clamp(-50.0, 50.0)).exp())
    } else {
        win_prob(evaluate(h, p))
    }
}

/// A copy of `g` as player `p` could know it: the opponent's unknown hand cards are redealt from the cards `p` has
/// not seen, `p`'s own deck is shuffled, and the copy gets a fresh RNG.
pub fn determinize(g: &Game, p: u8, rng: &mut PyRandom, policies: [Box<dyn Policy>; 2]) -> Game {
    let mut h = g.clone_with(policies);
    let o = 1 - p as usize;
    let op = &h.players[o];
    let known: Vec<Uid> = op.hand.iter().copied().filter(|&u| op.known_hand.contains(u)).collect();
    let mut pool: Vec<Uid> =
        op.hand.iter().chain(op.deck.iter()).copied().filter(|&u| !op.known_hand.contains(u) || !op.hand.contains(&u)).collect();
    let k = op.hand.len() - known.len();
    rng.shuffle(&mut pool);
    let mut hand = known;
    hand.extend_from_slice(&pool[..k]);
    let deck = pool[k..].to_vec();
    for &u in &hand {
        h.cards[u as usize].zone = Zone::Hand;
    }
    for &u in &deck {
        h.cards[u as usize].zone = Zone::Deck;
    }
    h.players[o].hand = hand;
    h.players[o].deck = deck;
    let mut mine = std::mem::take(&mut h.players[p as usize].deck);
    rng.shuffle(&mut mine);
    h.players[p as usize].deck = mine;
    h.rng = PyRandom::new(rng.getrandbits(32));
    h
}

/// The rest of the active player's turn, played by the copy's own policy, then the end of the turn.
pub fn finish_turn(h: &mut Game) -> Res {
    let p = h.active;
    for _ in 0..300 {
        let actions = h.legal_actions();
        let mut pol = h.policies[p as usize].take().unwrap();
        let i = pol.choose_action(h, p, &actions);
        h.policies[p as usize] = Some(pol);
        if actions[i] == Action::End {
            break;
        }
        h.do_action(&actions[i])?;
    }
    h.end_turn()
}

impl<B: Searchable> Searching<B> {
    /// `seed` drives the sampled worlds and rollouts (the bot keeps its own RNG)
    pub fn new(bot: B, cfg: SearchConfig, seed: u64) -> Self {
        Searching { cfg, bot, rng: PyRandom::new(seed), stats: SearchStats::default() }
    }

    fn rollout_pols(&self, seed: u64) -> [Box<dyn Policy>; 2] {
        [
            Box::new(HumanPolicy::new(self.cfg.rollout.clone(), seed * 2 + 1)),
            Box::new(HumanPolicy::new(self.cfg.rollout.clone(), seed * 2 + 2)),
        ]
    }

    /// One playout: candidate `a` on world `w`, scored for `p`.
    fn playout(&self, w: &Game, p: u8, a: &Action, seed: u64) -> f64 {
        let mut h = w.clone_with(self.rollout_pols(seed));
        let _ = (|| -> Res {
            if *a != Action::End {
                h.do_action(a)?;
                finish_turn(&mut h)?;
            } else {
                h.end_turn()?;
            }
            for _ in 0..self.cfg.turns {
                if h.ended {
                    break;
                }
                h.take_turn()?;
            }
            Ok(())
        })();
        leaf_value(&h, p, self.cfg.learned_leaf)
    }

    fn search(&mut self, g: &Game, p: u8, actions: &[Action]) -> Action {
        // world 0 doubles as the position the candidates are ranked on, so nothing below reads hidden cards
        let seeds: Vec<u64> = (0..self.cfg.samples.max(1)).map(|_| self.rng.getrandbits(48)).collect();
        let worlds: Vec<Game> = seeds
            .iter()
            .map(|&s| {
                let pols = self.rollout_pols(s);
                determinize(g, p, &mut self.rng, pols)
            })
            .collect();
        let w0 = &worlds[0];
        if let Some(a) = hardrules::hard_rule(w0, p, actions) {
            self.stats.trivial += 1;
            return a;
        }
        let pruned = sanity::prune(w0, p, actions, true);
        let pruned = if pruned.is_empty() { actions.to_vec() } else { pruned };
        let base_pick = actions[self.bot.own_pick(w0, p, actions)].clone();
        let lp = self.bot.move_scores(w0, p, &pruned);
        let mut order: Vec<usize> = (0..pruned.len()).filter(|&i| !matches!(pruned[i], Action::Ink(_))).collect();
        order.sort_by(|&a, &b| lp[b].partial_cmp(&lp[a]).unwrap_or(std::cmp::Ordering::Equal));
        let mut cands: Vec<(Action, f64)> = Vec::new();
        let lp_of = |a: &Action| pruned.iter().position(|b| b == a).map(|i| lp[i]);
        let top_lp = order.first().map(|&i| lp[i]).unwrap_or(0.0).max(lp_of(&base_pick).unwrap_or(f64::NEG_INFINITY));
        cands.push((base_pick.clone(), lp_of(&base_pick).unwrap_or(top_lp)));
        for &i in order.iter() {
            if cands.len() > self.cfg.top_k {
                break;
            }
            if !cands.iter().any(|c| c.0 == pruned[i]) {
                cands.push((pruned[i].clone(), lp[i]));
            }
        }
        if cands.len() == 1 {
            self.stats.trivial += 1;
            return base_pick;
        }
        self.stats.searched += 1;
        let mut best = (f64::NEG_INFINITY, 0usize);
        let mut own = 0.0;
        for (ci, (a, l)) in cands.iter().enumerate() {
            let mut sum = 0.0;
            for (w, &s) in worlds.iter().zip(seeds.iter()) {
                sum += self.playout(w, p, a, s);
                self.stats.rollouts += 1;
            }
            let mean = sum / worlds.len() as f64;
            let prior = self.cfg.prior_w * (l - top_lp).max(-self.cfg.prior_cap);
            let v = mean + prior;
            if ci == 0 {
                own = v;
            }
            if v > best.0 {
                best = (v, ci);
            }
        }
        if best.1 != 0 && best.0 - own < self.cfg.margin {
            best.1 = 0;
        }
        if best.1 != 0 {
            self.stats.overruled += 1;
        }
        cands[best.1].0.clone()
    }
}

impl<B: Searchable> Policy for Searching<B> {
    fn mulligan(&mut self, g: &Game, p: u8, hand: &[Uid]) -> Vec<Uid> {
        self.bot.mulligan(g, p, hand)
    }
    fn choose_action(&mut self, g: &Game, p: u8, actions: &[Action]) -> usize {
        if actions.len() == 1 {
            self.stats.trivial += 1;
            return 0;
        }
        let a = self.search(g, p, actions);
        actions.iter().position(|b| *b == a).expect("search picked an illegal action")
    }
    fn choose(&mut self, g: &Game, p: u8, kind: &'static str, options: &[Choice], info: &AskInfo) -> Option<usize> {
        // effect choices read a sampled world too, unless an option is a card in the opponent's hand (then that
        // hand has been revealed to us by the effect, and redealing it would remove the very cards on offer)
        let o = 1 - p as usize;
        let shown = options.iter().any(|c| matches!(c, Choice::Card(u) if g.players[o].hand.contains(u)));
        if shown {
            return self.bot.choose(g, p, kind, options, info);
        }
        let pols = self.rollout_pols(0);
        let w = determinize(g, p, &mut self.rng, pols);
        self.bot.choose(&w, p, kind, options, info)
    }
}

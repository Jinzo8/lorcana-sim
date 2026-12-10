//! Look-ahead search bots built natively on the Rust engine (ZACH's new search).
//!
//! At each move with a real choice the bot:
//!   1. lets its instincts (a named human-style bot, `base`) decide inking, effect choices and the mulligan, and
//!      the hard rules (lethal quest, lethal defense) override everything, as for the other bots;
//!   2. ranks the remaining legal moves by those instincts and keeps the top `cands`;
//!   3. for each candidate plays `sims` determinized rollouts in total, split by sequential halving (every round
//!      gives the surviving candidates equal rollouts, then drops the worse half), with common random numbers:
//!      rollout j of every candidate uses the same reshuffle of everything we can't see (the opponent's hand and
//!      deck, our own deck order) and the same rollout seeds;
//!   4. a rollout applies the candidate, finishes our turn and plays `depth` more turns with fast human-style
//!      policies on both sides (`roll`), then scores the position as a chance to win (ai.win_prob of ai.evaluate;
//!      a finished game scores 1 / 0.5 / 0); depth >= 99 plays every rollout to the end of the game;
//!   5. picks the candidate with the best mean + `prior` x (its instinct logit - the top logit), so the human move
//!      wins whenever the search sees no real edge.

use serde::{Deserialize, Serialize};

use super::eval::evaluate;
use super::hardrules;
use super::human::{bot_config, HumanPolicy};
use super::sanity;
use crate::game::{Action, Game};
use crate::policy::{AskInfo, Choice, Policy};
use crate::rng::PyRandom;
use crate::state::{Uid, Zone};

#[derive(Clone, Debug, Serialize, Deserialize)]
#[serde(default)]
pub struct SearchConfig {
    /// bot whose instincts rank the moves and make the ink, effect and mulligan choices
    pub base: String,
    /// bot that plays both sides in the rollouts
    pub roll: String,
    /// rollout bot's move temperature (None: its own)
    pub roll_temp: Option<f64>,
    /// candidates kept after the instinct ranking
    pub cands: usize,
    /// rollouts per decision (over all candidates)
    pub sims: usize,
    /// turns played after ours before judging (1 = the opponent's reply; >= 99 = to the end of the game)
    pub depth: u32,
    /// weight of the instinct logit gap, in win chance per nat
    pub prior: f64,
    /// temperature of ai.win_prob
    pub wp_t: f64,
    /// don't use the opponent's real 60 cards: refill their unseen cards from a known list with their revealed
    /// colours that fits every card seen so far (as a player guesses the list), or keep the real ones if none fits
    pub infer: bool,
    /// skip the search when the instinct's top move leads the runner-up by more than this many nats (0 = never)
    pub sure: f64,
    /// how a rollout's last position is judged: "eval" (win_prob of the hand-written evaluate, temperature wp_t) or
    /// "value" (the learned value model, src/value: only what the searching player can see)
    pub leaf: String,
}

impl Default for SearchConfig {
    fn default() -> Self {
        SearchConfig {
            base: "mooo".into(),
            roll: "mooo".into(),
            roll_temp: Some(0.5),
            cands: 6,
            sims: 96,
            depth: 1,
            prior: 0.02,
            wp_t: 25.0,
            sure: 0.0,
            infer: false,
            leaf: "eval".into(),
        }
    }
}

#[derive(Default, Clone, Debug)]
pub struct SearchStats {
    pub decisions: u64,
    pub searched: u64,
    pub changed: u64,
    pub rollouts: u64,
}

pub struct SearchPolicy {
    pub cfg: SearchConfig,
    pub base: HumanPolicy,
    seed: u64,
    n: u64,
    pub stats: SearchStats,
}

fn mix(mut x: u64) -> u64 {
    // splitmix64
    x = x.wrapping_add(0x9E3779B97F4A7C15);
    x = (x ^ (x >> 30)).wrapping_mul(0xBF58476D1CE4E5B9);
    x = (x ^ (x >> 27)).wrapping_mul(0x94D049BB133111EB);
    x ^ (x >> 31)
}

/// ai.win_prob
pub fn win_prob(e: f64, t: f64, b: f64) -> f64 {
    if e >= 1e5 {
        return 1.0;
    }
    if e <= -1e5 {
        return 0.0;
    }
    1.0 / (1.0 + (-(e / t + b).clamp(-50.0, 50.0)).exp())
}

/// The search's judgement of a position for p, as a chance to win (SearchConfig::leaf).
pub fn leaf_value(g: &Game, p: u8, cfg: &SearchConfig) -> f64 {
    match cfg.leaf.as_str() {
        "value" => crate::value::win_prob(g, p),
        _ => win_prob(evaluate(g, p), cfg.wp_t, 0.0),
    }
}

/// Hide what p can't know in a copy of the game: the opponent's hand (except cards p has seen go there) is
/// reshuffled with their deck, and p's own deck is reshuffled.
pub fn determinize(h: &mut Game, p: u8, rng: &mut PyRandom) {
    let o = Game::opp(p);
    let op = h.pl(o);
    let known: Vec<Uid> = op.hand.iter().copied().filter(|&u| op.known_hand.contains(u)).collect();
    let mut pool: Vec<Uid> = op.hand.iter().chain(op.deck.iter()).copied().filter(|&u| !op.known_hand.contains(u)).collect();
    let k = op.hand.len() - known.len();
    rng.shuffle(&mut pool);
    let mut hand = known;
    hand.extend_from_slice(&pool[..k]);
    let deck = pool[k..].to_vec();
    for &u in &hand {
        h.cm(u).zone = Zone::Hand;
    }
    for &u in &deck {
        h.cm(u).zone = Zone::Deck;
    }
    let opm = h.plm(o);
    opm.hand = hand;
    opm.deck = deck;
    let mut mine = std::mem::take(&mut h.plm(p).deck);
    rng.shuffle(&mut mine);
    h.plm(p).deck = mine;
}

/// The known lists (matchup.META_DECKS) the opponent of p could be playing: their colours match the revealed ones
/// (or the colours of the cards seen, without a reveal) and they hold every card seen so far.
/// Returns each fitting list's unseen remainder (card indexes).
fn fitting_lists(g: &Game, p: u8) -> Vec<Vec<u16>> {
    use super::matchup::{deck_colors, opp_colors, META_DECKS};
    let o = Game::opp(p);
    let op = g.pl(o);
    let seen: Vec<u16> = (0..g.cards.len() as Uid)
        .filter(|&u| g.c(u).owner == o && !matches!(g.c(u).zone, Zone::Deck | Zone::Hand) || op.known_hand.contains(u) && g.c(u).owner == o)
        .map(|u| g.c(u).d.idx)
        .collect();
    let cols = opp_colors(g, p);
    let mut out = vec![];
    for name in META_DECKS {
        let Some(mut list) = crate::cards::deck(name) else { continue };
        if list.len() != g.cards.iter().filter(|c| c.owner == o).count() {
            continue;
        }
        let dc = deck_colors(&list);
        if let Some(c) = cols {
            if dc != c {
                continue;
            }
        }
        let mut ok = true;
        for &i in &seen {
            match list.iter().position(|&x| x == i) {
                Some(k) => {
                    list.swap_remove(k);
                }
                None => {
                    ok = false;
                    break;
                }
            }
        }
        if ok {
            out.push(list);
        }
    }
    out
}

/// Rewrite the opponent's unseen cards (hand except known cards, and deck) from a guessed list.
fn infer_hidden(h: &mut Game, p: u8, rng: &mut PyRandom, lists: &[Vec<u16>]) {
    if lists.is_empty() {
        return;
    }
    let o = Game::opp(p);
    let mut rest = lists[rng.randbelow(lists.len())].clone();
    let op = h.pl(o);
    let unseen: Vec<Uid> = op.hand.iter().filter(|&&u| !op.known_hand.contains(u)).chain(op.deck.iter()).copied().collect();
    if unseen.len() != rest.len() {
        return;
    }
    rng.shuffle(&mut rest);
    for (u, i) in unseen.into_iter().zip(rest) {
        h.cm(u).d = crate::cards::card(i);
    }
    h.refresh_auras();
}

impl SearchPolicy {
    pub fn new(cfg: SearchConfig, seed: u64) -> Self {
        let base = HumanPolicy::new(bot_config(&cfg.base).expect("unknown base bot"), seed);
        SearchPolicy { cfg, base, seed, n: 0, stats: SearchStats::default() }
    }

    fn roll_pols(&self, s: u64) -> [Box<dyn Policy>; 2] {
        let mk = |k: u64| -> Box<dyn Policy> {
            let mut c = bot_config(&self.cfg.roll).expect("unknown rollout bot");
            if let Some(t) = self.cfg.roll_temp {
                c.temp = t;
            }
            let mut pol = HumanPolicy::new(c, mix(s ^ k) >> 11);
            pol.gr.simulating = true;
            Box::new(pol)
        };
        [mk(1), mk(2)]
    }

    /// One rollout of move `a` with sample number j: the value for p (chance to win).
    fn rollout(&self, g: &Game, p: u8, a: &Action, s: u64, lists: &[Vec<u16>]) -> f64 {
        let mut h = g.clone_with(self.roll_pols(s));
        let mut rng = PyRandom::new(mix(s) >> 11);
        if self.cfg.infer {
            infer_hidden(&mut h, p, &mut rng, lists);
        }
        determinize(&mut h, p, &mut rng);
        h.rng = PyRandom::new(mix(s ^ 0xABCD) >> 11);
        let _ = (|| -> crate::state::Res {
            if *a != Action::End {
                h.do_action(a)?;
                loop {
                    let acts = h.legal_actions();
                    let q = h.active;
                    let mut pol = h.policies[q as usize].take().unwrap();
                    let i = pol.choose_action(&h, q, &acts);
                    h.policies[q as usize] = Some(pol);
                    if acts[i] == Action::End {
                        break;
                    }
                    h.do_action(&acts[i])?;
                }
            }
            h.end_turn()?;
            let mut t = 0;
            while !h.ended && t < self.cfg.depth {
                h.take_turn()?;
                t += 1;
            }
            Ok(())
        })();
        if h.ended {
            return match h.winner {
                Some(w) if w == p => 1.0,
                None => 0.5,
                _ => 0.0,
            };
        }
        leaf_value(&h, p, &self.cfg)
    }

    /// The search over the instinct's top candidates.
    fn search(&mut self, g: &Game, p: u8, acts: &[Action]) -> usize {
        let (lp, _) = self.base.instinct(g, p, acts);
        let mut order: Vec<usize> = (0..acts.len()).collect();
        order.sort_by(|&i, &j| lp[j].partial_cmp(&lp[i]).unwrap().then(i.cmp(&j)));
        let top = order[0];
        if self.cfg.sims == 0 || (self.cfg.sure > 0.0 && order.len() > 1 && lp[top] - lp[order[1]] > self.cfg.sure) {
            return top;
        }
        order.truncate(self.cfg.cands.max(1));
        if order.len() == 1 {
            return top;
        }
        self.stats.searched += 1;
        self.n += 1;
        let dseed = mix(self.seed ^ mix(self.n ^ ((g.turn as u64) << 32)));
        let lmax = lp[top];
        let score = |sum: f64, n: usize, i: usize| sum / n.max(1) as f64 + self.cfg.prior * (lp[i] - lmax);
        let mut sum = vec![0.0f64; acts.len()];
        let mut cnt = vec![0usize; acts.len()];
        let lists = if self.cfg.infer { fitting_lists(g, p) } else { vec![] };
        let mut alive = order.clone();
        let rounds = (usize::BITS - (alive.len() - 1).leading_zeros()).max(1) as usize; // ceil(log2 n)
        for r in 0..rounds {
            let per = (self.cfg.sims / (alive.len() * rounds)).max(1);
            for &i in &alive {
                for _ in 0..per {
                    let j = cnt[i] as u64;
                    sum[i] += self.rollout(g, p, &acts[i], dseed ^ mix(j + 1), &lists);
                    cnt[i] += 1;
                    self.stats.rollouts += 1;
                }
            }
            if r + 1 < rounds {
                alive.sort_by(|&a, &b| score(sum[b], cnt[b], b).partial_cmp(&score(sum[a], cnt[a], a)).unwrap());
                alive.truncate((alive.len() + 1) / 2);
            }
        }
        let best = *alive
            .iter()
            .max_by(|&&a, &&b| score(sum[a], cnt[a], a).partial_cmp(&score(sum[b], cnt[b], b)).unwrap().then(b.cmp(&a)))
            .unwrap();
        if best != top {
            self.stats.changed += 1;
        }
        best
    }

    fn pick(&mut self, g: &Game, p: u8, actions: &[Action]) -> Action {
        let mut acts: Vec<Action> = actions.to_vec();
        let inks: Vec<Action> = acts.iter().filter(|a| matches!(a, Action::Ink(_))).cloned().collect();
        if !inks.is_empty() {
            match self.base.ink_step(g, p, inks, &acts) {
                Ok(a) => return a,
                Err(rest) => acts = rest,
            }
        }
        if acts.len() > 1 {
            acts = sanity::prune(g, p, &acts, true);
        }
        if acts.len() == 1 {
            return acts[0].clone();
        }
        if let Some(a) = hardrules::hard_rule(g, p, &acts) {
            return a;
        }
        let i = self.search(g, p, &acts);
        let mut a = acts[i].clone();
        if let Some(b) = self.base.gr.follow_support_plan(g, p, &acts) {
            a = b;
        }
        if let Some(b) = sanity::challenge_first(g, p, &a, &acts) {
            a = b;
        }
        a
    }
}

impl Policy for SearchPolicy {
    fn mulligan(&mut self, g: &Game, p: u8, hand: &[Uid]) -> Vec<Uid> {
        self.base.mulligan(g, p, hand)
    }
    fn choose_action(&mut self, g: &Game, p: u8, actions: &[Action]) -> usize {
        self.stats.decisions += 1;
        if actions.len() == 1 {
            return 0;
        }
        let a = self.pick(g, p, actions);
        actions.iter().position(|b| *b == a).expect("search picked an illegal action")
    }
    fn choose(&mut self, g: &Game, p: u8, kind: &'static str, options: &[Choice], info: &AskInfo) -> Option<usize> {
        self.base.choose(g, p, kind, options, info)
    }
}

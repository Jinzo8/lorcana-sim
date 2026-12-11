//! The look-ahead search, built natively on the Rust engine. It is a layer, not a bot: `SearchPolicy` wraps any
//! bot that implements `Searchable` (both of its methods have defaults), and bot/roster.rs decides per bot
//! whether it may use the search and with which settings ("mooo+search", "mooo-search", ZACH = MOOO + search).
//!
//! At each move with a real choice the search:
//!   1. lets the wrapped bot (its "instincts") decide inking, effect choices and the mulligan, and the hard rules
//!      (lethal quest, lethal defense) override everything, as for the other bots;
//!   2. ranks the remaining legal moves by the bot's move scores and keeps the top `cands`;
//!   3. for each candidate plays `sims` determinized rollouts in total, split by sequential halving (every round
//!      gives the surviving candidates equal rollouts, then drops the worse half), with common random numbers:
//!      rollout j of every candidate uses the same reshuffle of everything we can't see (the opponent's hand and
//!      deck, our own deck order) and the same rollout seeds;
//!   4. a rollout applies the candidate, finishes our turn and plays `depth` more turns with fast human-style
//!      policies on both sides (`roll`), then scores the position as a chance to win (`leaf_value`: ai.win_prob of
//!      ai.evaluate, or the learned win model; a finished game scores 1 / 0.5 / 0); depth >= 99 plays every
//!      rollout to the end of the game;
//!   5. picks the candidate with the best mean + `prior` x (its instinct score - the top score), so the bot's own
//!      move wins whenever the search sees no real edge; with `margin`, only an edge of at least that much
//!      chance to win overrules it.
//!
//! Hidden information: every rollout redeals what we can't see (the opponent's hand, except cards we saw go
//! there, and their deck; our own deck order) and gets its own RNG. With `hide` (default) the bot's ranking,
//! inking, effect choices and the hard rules also see a redealt copy, so nothing reads the opponent's real hand
//! or the real deck orders. The redeal uses the opponent's real remaining cards (their decklist is taken as
//! known) unless `infer` guesses the list from their colours and the cards seen. Every redeal goes through
//! `SearchPolicy::guess` (`HandGuess`), where a model of the opponent's likely hand plugs in.
//!
//! `lines: true` (opt-in, bot/lines.rs) adds turn lines to step 2: multi-move lines (a set-up move, then its payoff)
//! found by a short walk of this turn's plays, each one more candidate whose rollouts play the whole line before the
//! rollout bot finishes the turn. The cards of the best line available now or within `hold` more ink are kept out
//! of the inkwell, and an ink that brings a line online is made even when the bot would stop inking.
//!
//! `algo: "mcts"` replaces steps 3 and 4 with a tree over both players' moves (bot/mcts.rs, results/rust/mcts.md):
//! the root still shares out its walks by sequential halving, but each walk descends a PUCT tree (the instincts
//! as priors) before the rollout bot plays the leaf out and `leaf_value` judges it.

use serde::{Deserialize, Serialize};

use super::eval::{evaluate, win_logit};
use super::greedy::Greedy;
use super::hardrules;
use super::human::{bot_config, HumanPolicy};
use super::plan::{self, Goal};
use super::sanity;
use crate::game::{Action, Game};
use crate::policy::{AskInfo, Choice, Policy};
use crate::rng::PyRandom;
use crate::state::{Uid, Zone, HIDDEN};

#[derive(Clone, Debug, Serialize, Deserialize)]
#[serde(default)]
pub struct SearchConfig {
    /// bot whose instincts rank the moves and make the ink, effect and mulligan choices (used by
    /// `SearchPolicy::new`; `SearchPolicy::wrap` takes the bot itself)
    pub base: String,
    /// bot that plays both sides in the rollouts
    pub roll: String,
    /// rollout bot's move temperature (None: its own)
    pub roll_temp: Option<f64>,
    /// rollout bot's one-step gain weight (None: its own; 0 makes rollouts much faster on big boards)
    pub roll_gain: Option<f64>,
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
    /// keep the bot's own move unless another candidate's score beats it by at least this much (chance to win)
    pub margin: f64,
    /// always search a quest: when a quest is legal and none made the `cands` cut, the bot's best-ranked quest is
    /// added as one more candidate (de16-1 replays: the instinct ranked quests out of the top 6, so the search
    /// never tried them and STARSCREEN-F1 ended turns with a ready quester); false = off
    pub quest_cand: bool,
    /// flat search tie-break: add this x the candidate's mean leaf win logit (clamped to +-9.2) to its score, so
    /// candidates still differ when every rollout ends near 0% or 100% (de16-1 replays: 37% of STARSCREEN-F1's
    /// searched decisions had every candidate within 1%, leaving the pick to the instinct prior); 0 = off
    pub leaf_tie: f64,
    /// leaf score: "value" (default: the value model, src/value, judged only from what the searching player can
    /// see), "value_noctl" (the candidate value model trained without bot control-deck games), "value@<path>" (the
    /// value model in that file, so two bots in one league can run different models), "eval" (win_prob of
    /// ai.evaluate) or "learned" (the learned win model, learned.win_logit)
    pub leaf: String,
    /// add this x the fundamentals position score (bot/fundamentals.rs, in lore) to the leaf's win logit; 0 = off
    /// (STARSCREEN)
    pub leaf_fund: f64,
    /// add this x the Emerald/Ruby setup score (bot/leviathan.rs `setup`: combo potential + discard fuel, faded on a
    /// short clock) to the leaf's win logit; 0 = off
    pub leaf_combo: f64,
    /// add this x the deep principles' position score (bot/deep.rs `position`, in lore, pieces and weights from
    /// `deep`) to the leaf's win logit; 0 = off
    pub leaf_deep: f64,
    /// add this x the free kills waiting in the leaf (bot/expose.rs `leaf_term`, in lore: + for the ones we can take,
    /// - for the ones the opponent can take on our exerted characters) to the leaf's win logit; 0 = off
    #[serde(default)]
    pub leaf_expose: f64,
    /// add this x (our cards in hand - theirs, clamped to +-4) to the leaf's win logit; 0 = off. Human games say
    /// the value model underrates card advantage (results/human-principles: 2+ cards down costs another 11-13 pts)
    #[serde(default)]
    pub leaf_cards: f64,
    pub deep: super::deep::DeepCfg,
    /// rank moves, ink, answer effect choices and test the hard rules on a redealt copy, never the real game
    pub hide: bool,
    /// when the bot's instinct skips inking (it has "enough" ink), still search its ink card against the other
    /// moves, so the rollouts decide whether to ink (LookaheadPolicy.search_ink). The overlay turns it on.
    pub ink_search: bool,
    /// information first (bot/infofirst.rs, for search bots): every legal move that draws or looks at cards is a
    /// candidate, and one whose score is within this much (chance to win) of the best move is made first; 0 = off
    /// (0.01 lost 46.5% to 53.5% against plain MOOO + search over 1,000 games, results/info-first/README.md)
    pub info_tie: f64,
    /// information first, checked by rollouts (2026-12-11; 0 = off): when the move chosen is not an information move
    /// and another character's move would draw or look at cards right now (sanity::info_now, which plays the move on
    /// a copy, so a conditional draw like Mushu - Stealthy Dragon's counts when its condition holds), the line
    /// "information move, then the chosen move" gets the chosen move's rollouts (same deals). If it scores within
    /// this much (chance to win) the information move is made first and the chosen move is offered again after it.
    /// Before an ink, an information quest is compared with the bot playing the turn itself, the same way.
    pub info_first: f64,
    /// punishing replies (2026-12-11; 0 = off): a rollout's opponent is one bot playing its own line, so a move that
    /// exerts a character (a quest, a challenge) is never tested against the reply that hurts most. With this, each
    /// finalist of the search that leaves its character exerted and banishable by an opposing character (a trade
    /// counts) is rolled out again with the opponent's turn opening on that challenge; when that is worse for us,
    /// the move's score drops by this x the difference (1 = the opponent always finds it, 0.5 = half the time).
    pub punish: f64,
    /// how a redeal fills the opponent's hidden hand (src/guess): "uniform" (every unseen card alike), "model"
    /// (the hand guesser's weights) or "oracle" (their real hand: cheating, an upper bound for any guesser)
    pub guess: String,
    /// plan-level search (bot/plan.rs): the goals to choose from at the start of each of our turns, separated by
    /// "/" ("race/stabilize/develop"; "," in JSON); "none" (the bot as it is) is always a choice. Empty = off.
    pub plan: String,
    /// rollouts per goal when choosing the goal
    pub plan_sims: usize,
    /// goal nudge weight (nats per goal logit unit), on our side of the rollouts and on the move ranking
    pub plan_w: f64,
    /// the goal chosen must beat "none" by at least this much chance to win
    pub plan_margin: f64,
    /// the lore race layer (bot/race.rs): look for a winning line with any moves at the root before the hard
    /// rules, and score a leaf as won / lost when the player about to move quests to 20 with the board alone
    pub race: bool,
    /// "flat" (default: rollouts per root candidate, as described above) or "mcts" (bot/mcts.rs: a PUCT tree over
    /// both players' moves, the bot's instincts as priors, `leaf` judging the positions)
    pub algo: String,
    /// mcts: tree walks per decision
    pub iters: usize,
    /// mcts: how the root shares out the walks: "halving" (default: sequential halving over the root candidates, as
    /// the flat search, with common deals; the move is the best mean + `prior` bonus) or "puct" (as every other
    /// node; the move is the most visited; about 5 points weaker in the test, results/rust/mcts.md)
    pub root: String,
    /// mcts: exploration constant of PUCT
    pub cpuct: f64,
    /// mcts: temperature applied to the instinct logits to make the priors
    pub ptemp: f64,
    /// mcts: candidates kept per node below the root (the root keeps `cands`)
    pub tree_cands: usize,
    /// mcts: one-step gain weight of the bot that gives the priors below the root (None: the rollout bot's own)
    pub tree_gain: Option<f64>,
    /// mcts: a new leaf in the middle of a turn has that turn finished by the rollout bot before it is judged
    pub leaf_finish: bool,
    /// mcts: turns the rollout bot plays from a new leaf before it is judged
    pub leaf_turns: u32,
    /// mcts: an unvisited move starts at its node's mean value minus this
    pub fpu: f64,
    /// turn lines (bot/lines.rs): add the planner's multi-move lines (a set-up move, then its payoff) as extra
    /// candidates, played out whole in their rollouts. Flat search only.
    pub lines: bool,
    /// focus fire (bot/focus.rs, on by default; `-nofocus` or `focus=false` turns it off): offer two challenges on
    /// one target that neither banishes alone as a two-move line
    #[serde(default = "focus_on")]
    pub focus: bool,
    /// questing into a free kill (bot/expose.rs; on by default at 0.01, `-noexpose` or `expose=0` turns it off): a quest's score loses this x the lore it stands to lose
    /// (the character's worth, less the lore gained) when an opposing character could banish it next turn and survive
    #[serde(default = "expose_on")]
    pub expose: f64,
    /// with `lines`: keep the cards of the best line available now or with this many more ink out of the inkwell
    /// while another card can be inked (0 = only this turn's line)
    pub hold: i32,
    /// keep a character out of the inkwell when another card played this turn (with the ink about to be added)
    /// makes it cheaper and affordable, e.g. Grandmother Willow's "next character costs 1 less" making a 1-cost
    /// character free (unchanged if that would leave no ink move). The overlay turns it on.
    pub discount_hold: bool,
}

fn focus_on() -> bool {
    true
}

fn expose_on() -> f64 {
    0.01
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
            roll_gain: None,
            margin: 0.0,
            quest_cand: false,
            leaf_tie: 0.0,
            leaf: "value".into(),
            leaf_fund: 0.0,
            leaf_combo: 0.0,
            leaf_deep: 0.0,
            leaf_expose: 0.0,
            leaf_cards: 0.0,
            deep: super::deep::DeepCfg::default(),
            hide: true,
            ink_search: false,
            info_tie: 0.0,
            info_first: 0.0,
            punish: 0.0,
            guess: "uniform".into(),
            plan: String::new(),
            plan_sims: 16,
            plan_w: 1.5,
            plan_margin: 0.0,
            race: false,
            algo: "flat".into(),
            iters: 100,
            root: "halving".into(),
            cpuct: 1.5,
            ptemp: 1.0,
            tree_cands: 4,
            tree_gain: None,
            leaf_finish: true,
            leaf_turns: 2,
            fpu: 0.05,
            lines: false,
            focus: true,
            expose: expose_on(),
            hold: 2,
            discount_hold: false,
        }
    }
}

#[derive(Default, Clone, Debug)]
pub struct SearchStats {
    pub decisions: u64,
    pub searched: u64,
    pub changed: u64,
    pub rollouts: u64,
    /// searched decisions where the planner offered a line, and where the line was the move played
    pub lines_offered: u64,
    pub lines_played: u64,
    /// with `expose`: searched decisions where a quest on offer risked a free kill
    pub exposed: u64,
    /// with `info_first`: information moves made ahead of the chosen move; with `punish`: finalists tested against a
    /// punishing reply, and decisions that test changed
    pub info_moved: u64,
    pub punish_tested: u64,
    pub punish_changed: u64,
    /// ink decisions where the planner kept a card out of the inkwell
    pub held: u64,
    /// turns planned, per goal (Goal::ALL order)
    pub goals: [u64; 6],
}

/// What a bot gives the search. Every method has a default, so any bot can be wrapped.
pub trait Searchable: Policy {
    /// How much the bot likes each move, higher is better, in "nats" (the prior and `sure` use this scale).
    /// Default: the greedy one-step evaluation of the position after the move, a third of it.
    fn move_scores(&mut self, g: &Game, p: u8, actions: &[Action]) -> Vec<f64> {
        let gr = Greedy::default();
        actions.iter().map(|a| gr.score_single(g, p, a) / 3.0).collect()
    }
    /// The bot's inking decision when ink moves are legal: Ok(the ink move to make now) or Err(the moves to
    /// search instead). Default: ink when the bot's own move is an ink.
    fn ink_move(&mut self, g: &Game, p: u8, inks: Vec<Action>, actions: &[Action]) -> Result<Action, Vec<Action>> {
        let _ = inks;
        let i = self.choose_action(g, p, actions);
        match &actions[i] {
            a @ Action::Ink(_) => Ok(a.clone()),
            _ => Err(actions.iter().filter(|a| !matches!(a, Action::Ink(_))).cloned().collect()),
        }
    }
    /// The card the bot would ink if it had to (its ink choice without the "stop inking" checks), for
    /// `ink_search`. Default: none.
    fn ink_forced(&mut self, g: &Game, p: u8, inks: Vec<Action>, actions: &[Action]) -> Option<Action> {
        let _ = (g, p, inks, actions);
        None
    }
    /// A last look at the searched move (e.g. a committed plan). Default: keep it.
    fn finish_move(&mut self, g: &Game, p: u8, a: Action, actions: &[Action]) -> Action {
        let _ = (g, p, actions);
        a
    }
    /// A move the bot's own plan insists on (e.g. a combo line found by its own search), checked before the search.
    /// Default: none.
    fn plan_move(&mut self, g: &Game, p: u8, actions: &[Action]) -> Option<Action> {
        let _ = (g, p, actions);
        None
    }
    /// The bot's own cut of this decision's moves, after the move filters and before the hard rules (e.g. a deck
    /// plan that holds a card back, or leaves only the next step of a combo). Default: all of them.
    fn keep_moves(&mut self, g: &Game, p: u8, actions: Vec<Action>) -> Vec<Action> {
        let _ = (g, p);
        actions
    }
    /// Told the move that is played (for bots that track the turn so far). Default: nothing.
    fn note_move(&mut self, g: &Game, p: u8, a: &Action) {
        let _ = (g, p, a);
    }
    /// The human move model's part of `move_scores` (log P over `actions`), for recording what the search
    /// teaches (learn::distill): move_scores minus this is what the bot adds to the model. Default: none.
    fn model_logp(&mut self, g: &Game, p: u8, actions: &[Action]) -> Option<Vec<f64>> {
        let _ = (g, p, actions);
        None
    }
}

impl Searchable for HumanPolicy {
    /// log P_human + lean + one-step gain + trade + fundamentals (what HumanPolicy samples from)
    fn move_scores(&mut self, g: &Game, p: u8, actions: &[Action]) -> Vec<f64> {
        self.instinct(g, p, actions).0
    }
    fn ink_move(&mut self, g: &Game, p: u8, inks: Vec<Action>, actions: &[Action]) -> Result<Action, Vec<Action>> {
        self.ink_step(g, p, inks, actions)
    }
    fn ink_forced(&mut self, g: &Game, p: u8, inks: Vec<Action>, actions: &[Action]) -> Option<Action> {
        self.ink_step_forced(g, p, inks, actions).ok()
    }
    /// GreedyPolicy's Support plan and challenge-first, as the bot itself plays them
    fn finish_move(&mut self, g: &Game, p: u8, mut a: Action, actions: &[Action]) -> Action {
        if let Some(b) = self.gr.follow_support_plan(g, p, actions) {
            a = b;
        }
        if let Some(b) = sanity::challenge_first(g, p, &a, actions) {
            a = b;
        }
        if self.cfg.move_first {
            if let Some(b) = sanity::move_first(g, p, &a, actions) {
                a = b;
            }
        }
        a
    }
    /// the Leviathan plan's combo turn (bot/leviathan.rs), for "-er" bots
    fn plan_move(&mut self, g: &Game, p: u8, actions: &[Action]) -> Option<Action> {
        self.er_combo(g, p, actions)
    }
    /// the Emerald/Ruby combo line ("-erl" bots, bot/erline.rs); a hard rule (lethal, lethal defense) comes first
    fn keep_moves(&mut self, g: &Game, p: u8, actions: Vec<Action>) -> Vec<Action> {
        if self.cfg.er_line == 0.0 || hardrules::hard_rule(g, p, &actions).is_some() {
            return actions;
        }
        super::erline::keep_moves(g, p, actions)
    }
    /// the v5 model's turn context (previous move this turn)
    fn note_move(&mut self, g: &Game, _p: u8, a: &Action) {
        HumanPolicy::note_move(self, g, a)
    }
    fn model_logp(&mut self, g: &Game, p: u8, actions: &[Action]) -> Option<Vec<f64>> {
        Some(self.logp(g, p, actions, None))
    }
}

/// How the search fills in what the searching player can't see. Every rollout, tree walk and redealt copy goes
/// through `redeal`, so a model of the opponent's likely hand (a hand guesser) plugs in here
/// (`SearchPolicy::guess`). It gets a copy of the real game and must leave every card p can see where it is.
pub trait HandGuess: Send + Sync {
    fn redeal(&self, h: &mut Game, p: u8, rng: &mut PyRandom);
}

/// The default: the opponent's unseen cards are equally likely to be anywhere in their hand and deck.
pub struct Uniform;
impl HandGuess for Uniform {
    fn redeal(&self, h: &mut Game, p: u8, rng: &mut PyRandom) {
        determinize(h, p, rng)
    }
}

pub struct SearchPolicy {
    pub cfg: SearchConfig,
    /// the wrapped bot
    pub base: Box<dyn Searchable>,
    pub(crate) seed: u64,
    pub(crate) n: u64,
    /// redealt copies made (its own counter, so `hide: false` replays the rollout seeds of before)
    hn: u64,
    pub stats: SearchStats,
    /// the goal for this turn (plan-level search) and the (turn, player) it was chosen for
    pub goal: Goal,
    goal_at: (i32, u8),
    /// when set, every searched decision is recorded here as a training position for the no-search bots
    /// (learn::distill): what the bot saw, its own scores and the move the search chose
    pub rec: Option<Vec<crate::learn::distill::Rec>>,
    /// the turn context of this player's moves (for `rec`, and the tree's priors)
    pub(crate) ctx: crate::learn::policy::CtxTracker,
    /// fills in the hidden cards (from cfg.guess: `Uniform` by default, or src/guess's model or oracle)
    pub guess: std::sync::Arc<dyn HandGuess>,
    /// the last decision, for the overlay's advise binary: how it was made ("ink", "only", "hard_rule", "sure",
    /// "search") and each searched candidate's mean rollout (or tree walk) win chance and count
    pub last_how: &'static str,
    pub last_scores: Vec<(Action, f64, usize)>,
    /// the rest of the line the last move started (the turn it belongs to, the moves still to play)
    pub line: Option<(i32, Vec<Action>)>,
}

/// The rollout leaf, scored for p as a chance to win. The one place a leaf is judged.
pub fn leaf_value(h: &Game, p: u8, cfg: &SearchConfig) -> f64 {
    if h.ended {
        return match h.winner {
            Some(w) if w == p => 1.0,
            None => 0.5,
            _ => 0.0,
        };
    }
    if cfg.race {
        if let Some(v) = super::race::leaf_override(h, p) {
            return v;
        }
    }
    let v = match cfg.leaf.as_str() {
        "learned" => 1.0 / (1.0 + (-win_logit(h, p).clamp(-50.0, 50.0)).exp()),
        "value" => crate::value::win_prob(h, p),
        "value_noctl" => crate::value::model_noctl().win_prob(h, p),
        l if l.starts_with("value@") => crate::value::model_at(&l["value@".len()..]).win_prob(h, p),
        _ => win_prob(evaluate(h, p), cfg.wp_t, 0.0),
    };
    if cfg.leaf_fund == 0.0 && cfg.leaf_combo == 0.0 && cfg.leaf_deep == 0.0 && cfg.leaf_expose == 0.0 && cfg.leaf_cards == 0.0 {
        return v;
    }
    let v = v.clamp(1e-6, 1.0 - 1e-6);
    let mut z = (v / (1.0 - v)).ln();
    if cfg.leaf_fund != 0.0 {
        z += cfg.leaf_fund * super::fundamentals::position(h, p, Some(h.active));
    }
    if cfg.leaf_combo != 0.0 {
        z += cfg.leaf_combo * super::leviathan::setup(h, p);
    }
    if cfg.leaf_deep != 0.0 {
        z += cfg.leaf_deep * super::deep::position(h, p, &cfg.deep);
    }
    if cfg.leaf_expose != 0.0 {
        z += cfg.leaf_expose * super::expose::leaf_term(h, p);
    }
    if cfg.leaf_cards != 0.0 {
        let d = h.pl(p).hand.len() as f64 - h.pl(Game::opp(p)).hand.len() as f64;
        z += cfg.leaf_cards * d.clamp(-4.0, 4.0);
    }
    1.0 / (1.0 + (-z.clamp(-50.0, 50.0)).exp())
}

pub(crate) fn mix(mut x: u64) -> u64 {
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
    pin_bottom(h, p, rng);
}

/// After a redeal: the cards both players saw go to the bottom of a deck (`PlayerState::known_bottom`: tucked by
/// Hades or Above the Crowd, put back from the discard) or to its top (`known_top`) are still there, in order. One that the redeal put in the
/// opponent's hand trades places with a random hidden card of their deck. Uses the RNG only when there is such a card.
pub fn pin_bottom(h: &mut Game, p: u8, rng: &mut PyRandom) {
    for q in [Game::opp(p), p] {
        if h.pl(q).known_bottom.is_empty() && h.pl(q).known_top.is_empty() {
            continue;
        }
        let mut kb = h.pl(q).known_bottom.clone();
        kb.extend(h.pl(q).known_top.iter().copied());
        if q != p {
            for &u in &kb {
                if u == HIDDEN || h.c(u).zone != Zone::Hand {
                    continue;
                }
                let hidden: Vec<Uid> = h.pl(q).deck.iter().copied().filter(|x| !kb.contains(x)).collect();
                if hidden.is_empty() {
                    continue;
                }
                let x = hidden[rng.randbelow(hidden.len())];
                let pl = h.plm(q);
                let (i, j) = (pl.hand.iter().position(|&y| y == u).unwrap(), pl.deck.iter().position(|&y| y == x).unwrap());
                pl.hand[i] = x;
                pl.deck[j] = u;
                h.cm(x).zone = Zone::Hand;
                h.cm(u).zone = Zone::Deck;
            }
        }
        let pl = h.plm(q);
        let (n, k) = (pl.deck.len(), pl.known_bottom.len());
        let kb = pl.known_bottom.clone();
        pl.deck.retain(|x| !kb.contains(x));
        for (i, &u) in kb.iter().enumerate() {
            if u != HIDDEN && !pl.hand.contains(&u) {
                let at = (n + i).saturating_sub(k).min(pl.deck.len());
                pl.deck.insert(at, u);
            }
        }
        for &u in pl.known_top.clone().iter().rev() {
            if !pl.hand.contains(&u) {
                pl.deck.retain(|&x| x != u);
                pl.deck.insert(0, u);
            }
        }
    }
}

/// The known lists (matchup.META_DECKS) the opponent of p could be playing: their colours match the revealed ones
/// (or the colours of the cards seen, without a reveal) and they hold every card seen so far.
/// Returns each fitting list's unseen remainder (card indexes).
pub(crate) fn fitting_lists(g: &Game, p: u8) -> Vec<Vec<u16>> {
    use super::matchup::{deck_colors, opp_colors, META_DECKS};
    let o = Game::opp(p);
    let op = g.pl(o);
    let seen: Vec<u16> = (0..g.cards.len() as Uid)
        .filter(|&u| {
            g.c(u).owner == o
                && (!matches!(g.c(u).zone, Zone::Deck | Zone::Hand) || op.known_hand.contains(u) || op.known_bottom.contains(&u) || op.known_top.contains(&u))
        })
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
pub(crate) fn infer_hidden(h: &mut Game, p: u8, rng: &mut PyRandom, lists: &[Vec<u16>]) {
    if lists.is_empty() {
        return;
    }
    let o = Game::opp(p);
    let mut rest = lists[rng.randbelow(lists.len())].clone();
    let op = h.pl(o);
    let unseen: Vec<Uid> = op
        .hand
        .iter()
        .filter(|&&u| !op.known_hand.contains(u))
        .chain(op.deck.iter().filter(|u| !op.known_bottom.contains(u) && !op.known_top.contains(u)))
        .copied()
        .collect();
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
    /// The search on the human-style bot named `cfg.base` (seeded with `seed`, like the plain bot).
    pub fn new(cfg: SearchConfig, seed: u64) -> Self {
        let base = HumanPolicy::new(bot_config(&cfg.base).expect("unknown base bot"), seed);
        Self::wrap(Box::new(base), cfg, seed)
    }

    /// The search on top of any bot.
    pub fn wrap(base: Box<dyn Searchable>, cfg: SearchConfig, seed: u64) -> Self {
        let cfg_guess = cfg.guess.clone();
        SearchPolicy {
            cfg,
            base,
            seed,
            n: 0,
            hn: 0,
            stats: SearchStats::default(),
            rec: None,
            ctx: Default::default(),
            guess: crate::guess::from_config(&cfg_guess),
            last_how: "",
            last_scores: Vec::new(),
            line: None,
            goal: Goal::None,
            goal_at: (-1, 0),
        }
    }

    /// A redealt copy of g as p could know it (for the bot's own ranking and choices under `hide`).
    fn hidden_copy(&mut self, g: &Game, p: u8) -> Game {
        self.hn += 1;
        let s = mix(self.seed ^ mix(self.hn ^ 0x41DE_0000_0000));
        let mut h = g.clone_with(self.roll_pols(s));
        let mut rng = PyRandom::new(mix(s) >> 11);
        self.guess.redeal(&mut h, p, &mut rng);
        h.rng = PyRandom::new(mix(s ^ 0xABCD) >> 11);
        // the effect being resolved, so the bot's "search_targets" can replay it on this copy (DEVEN)
        h.cur_call = g.cur_call.clone();
        h
    }

    pub(crate) fn roll_pols(&self, s: u64) -> [Box<dyn Policy>; 2] {
        self.roll_pols_goal(s, None)
    }

    /// The rollout bots; with `goal` = Some((p, goal)), p's side follows the goal.
    fn roll_pols_goal(&self, s: u64, goal: Option<(u8, Goal)>) -> [Box<dyn Policy>; 2] {
        let mk = |k: u64| -> Box<dyn Policy> {
            // the rollout bot's name may carry "+cfg:key=value,.." (roster::resolve adds "+cfg:ink_reach=false" for
            // "-noreach"), which roster::spec doesn't read
            let (roll, opts) = self.cfg.roll.split_once("+cfg:").unwrap_or((self.cfg.roll.as_str(), ""));
            let mut c = super::roster::spec(roll).map(|x| x.cfg).or_else(|| bot_config(roll)).expect("unknown rollout bot");
            // playouts stay on the bot's own model (d1): the human blend (human_mix) is for the real move choice only
            c.human_mix = 0.0;
            for kv in opts.split(',').filter(|kv| !kv.is_empty()) {
                let (k, v) = kv.split_once('=').expect("rollout bot setting: expected key=value");
                c.set(k.trim(), v.trim()).expect("rollout bot setting");
            }
            // rollouts stay light: the deep principles only when the rollout bot's name asks for them
            if !self.cfg.roll.contains("-deep") {
                c.deep = super::deep::DeepCfg::default();
            }
            if let Some(t) = self.cfg.roll_temp {
                c.temp = t;
            }
            if let Some(x) = self.cfg.roll_gain {
                c.gain = x;
            }
            if let Some((p, gl)) = goal {
                if k == p as u64 + 1 {
                    c.goal = gl;
                    c.goal_w = self.cfg.plan_w;
                }
            }
            let mut pol = HumanPolicy::new(c, mix(s ^ k) >> 11);
            pol.gr.simulating = true;
            Box::new(pol)
        };
        [mk(1), mk(2)]
    }

    /// One rollout of move `a` with sample number j: the value for p (chance to win).
    /// `a` = None: no forced move, our side plays the rest of the turn itself (to judge a goal).
    /// `line`: moves to play right after `a` while they are legal (a turn line, bot/lines.rs), before the rollout
    /// bot finishes the turn.
    fn rollout(&self, g: &Game, p: u8, a: Option<&Action>, line: &[Action], s: u64, lists: &[Vec<u16>], goal: Goal) -> f64 {
        self.rollout_reply(g, p, a, line, s, lists, goal, None).0
    }

    /// `rollout`, with the opponent's first turn opening on `reply` when it is legal then (`punish`). Returns the
    /// value and whether the reply was made.
    #[allow(clippy::too_many_arguments)]
    fn rollout_reply(&self, g: &Game, p: u8, a: Option<&Action>, line: &[Action], s: u64, lists: &[Vec<u16>], goal: Goal,
                     reply: Option<&Action>) -> (f64, bool) {
        let mut made = false;
        let gl = if goal == Goal::None { None } else { Some((p, goal)) };
        let mut h = g.clone_with(self.roll_pols_goal(s, gl));
        let mut rng = PyRandom::new(mix(s) >> 11);
        if self.cfg.infer {
            infer_hidden(&mut h, p, &mut rng, lists);
        }
        self.guess.redeal(&mut h, p, &mut rng);
        h.rng = PyRandom::new(mix(s ^ 0xABCD) >> 11);
        let _ = (|| -> crate::state::Res {
            if a != Some(&Action::End) {
                if let Some(a) = a {
                    h.do_action(a)?;
                    for b in line {
                        if *b == Action::End || !h.legal_actions().contains(b) {
                            break;
                        }
                        h.do_action(b)?;
                    }
                }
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
            if let Some(r) = reply {
                if !h.ended && self.cfg.depth > 0 {
                    h.begin_turn()?;
                    let q = h.active;
                    if !h.ended && h.legal_actions().contains(r) {
                        h.do_action(r)?;
                        made = true;
                    }
                    while !h.ended && h.active == q {
                        let acts = h.legal_actions();
                        let mut pol = h.policies[q as usize].take().unwrap();
                        let i = pol.choose_action(&h, q, &acts);
                        h.policies[q as usize] = Some(pol);
                        if acts[i] == Action::End {
                            break;
                        }
                        h.do_action(&acts[i])?;
                    }
                    if !h.ended {
                        h.end_turn()?;
                    }
                    t = 1;
                }
            }
            while !h.ended && t < self.cfg.depth {
                h.take_turn()?;
                t += 1;
            }
            Ok(())
        })();
        (leaf_value(&h, p, &self.cfg), made)
    }

    /// Plan-level search: the goal for this turn and the next. Every goal (and "none") plays `plan_sims` rollouts
    /// from here, our side following the goal for the rest of this turn and our later turns in the rollout, with
    /// the same redeals and seeds for every goal; the best mean wins, if it beats "none" by `plan_margin`.
    fn choose_goal(&mut self, g: &Game, p: u8) -> Goal {
        let mut goals = vec![Goal::None];
        for x in self.cfg.plan.split([',', '/', '|']).filter_map(Goal::parse) {
            if !goals.contains(&x) {
                goals.push(x);
            }
        }
        if goals.len() == 1 || self.cfg.plan_sims == 0 {
            return Goal::None;
        }
        self.n += 1;
        let dseed = mix(self.seed ^ mix(self.n ^ ((g.turn as u64) << 32) ^ 0x9A4E_0000));
        let lists = if self.cfg.infer { fitting_lists(g, p) } else { vec![] };
        let mut best = (Goal::None, f64::NEG_INFINITY);
        let mut none = 0.0;
        let mut means = vec![];
        for &gl in &goals {
            let mut sum = 0.0;
            for j in 0..self.cfg.plan_sims as u64 {
                sum += self.rollout(g, p, None, &[], dseed ^ mix(j + 1), &lists, gl);
                self.stats.rollouts += 1;
            }
            let m = sum / self.cfg.plan_sims as f64;
            means.push(m);
            if gl == Goal::None {
                none = m;
            }
            if m > best.1 {
                best = (gl, m);
            }
        }
        if best.0 != Goal::None && best.1 - none < self.cfg.plan_margin {
            best.0 = Goal::None;
        }
        if std::env::var_os("LORCANA_PLAN_LOG").is_some() {
            let ms: Vec<String> = goals.iter().zip(&means).map(|(x, m)| format!("{}={m:.3}", x.name())).collect();
            eprintln!("PLAN p{p} t{} lore {}-{} -> {} [{}]", g.turn, g.pl(p).lore, g.pl(Game::opp(p)).lore, best.0.name(), ms.join(" "));
        }
        best.0
    }

    /// The search over the instinct's top candidates.
    /// `seen` is what the bot ranks on (a redealt copy under `hide`); the rollouts redeal from `g` themselves.
    /// `neutral_last`: the last move (a searched ink, see `ink_search`) gets the top instinct score, not its own.
    fn search(&mut self, g: &Game, seen: &Game, p: u8, acts: &[Action], plan: Option<usize>, neutral_last: bool) -> usize {
        // the instinct scores of the real moves (a searched ink is not one of them: it gets the top score below)
        let real = if neutral_last { &acts[..acts.len() - 1] } else { acts };
        let mut lp = self.base.move_scores(seen, p, real);
        if self.goal != Goal::None {
            for (x, y) in lp.iter_mut().zip(plan::logits(seen, p, real, self.goal, self.cfg.plan_w)) {
                *x += y;
            }
        }
        if neutral_last {
            let m = lp.iter().cloned().fold(f64::MIN, f64::max);
            lp.push(m);
        }
        let plan = if neutral_last { Some(acts.len() - 1) } else { plan };
        let mut order: Vec<usize> = (0..acts.len()).collect();
        order.sort_by(|&i, &j| lp[j].partial_cmp(&lp[i]).unwrap().then(i.cmp(&j)));
        let top = order[0];
        let risk = if self.cfg.expose > 0.0 { super::expose::quest_risks(seen, acts) } else { vec![0.0; acts.len()] };
        if self.cfg.sims == 0
            || (plan.is_none()
                && self.cfg.sure > 0.0
                && order.len() > 1
                && lp[top] - lp[order[1]] > self.cfg.sure
                && risk[top] == 0.0)
        {
            self.last_how = "sure";
            return top;
        }
        order.truncate(self.cfg.cands.max(1));
        if self.cfg.quest_cand && !order.iter().any(|&i| matches!(acts[i], Action::Quest(_))) {
            // the quest the instinct ranks highest
            if let Some(k) = (0..acts.len())
                .filter(|&i| matches!(acts[i], Action::Quest(_)))
                .max_by(|&i, &j| lp[i].partial_cmp(&lp[j]).unwrap().then(j.cmp(&i)))
            {
                order.push(k);
            }
        }
        if self.cfg.info_tie > 0.0 {
            for k in 0..acts.len() {
                if !order.contains(&k) && sanity::info_move(seen, &acts[k]) {
                    order.push(k);
                }
            }
        }
        if let Some(k) = plan {
            if !order.contains(&k) {
                order.push(k);
            }
        }
        // turn lines: (first move, the moves after it)
        let mut lines: Vec<(usize, Vec<Action>)> = vec![];
        if (self.cfg.lines || self.cfg.focus) && self.cfg.algo != "mcts" {
            // the line the last move started comes first, then what the planner finds from here
            if let Some((t, rest)) = self.line.take() {
                if t == g.turn {
                    if let Some(k) = acts.iter().position(|a| *a == rest[0]) {
                        lines.push((k, rest[1..].to_vec()));
                    }
                }
            }
            if self.cfg.focus {
                for (a, b) in super::focus::gangs(seen, p, acts, 2) {
                    if let Some(k) = acts.iter().position(|x| *x == a) {
                        if !lines.iter().any(|x| x.0 == k && x.1 == [b.clone()]) {
                            lines.push((k, vec![b]));
                        }
                    }
                }
                // three on one, for a target no pair banishes (focus::triples)
                for l in super::focus::triples(seen, p, acts, 1) {
                    if let Some(k) = acts.iter().position(|x| *x == l[0]) {
                        lines.push((k, l[1..].to_vec()));
                    }
                }
            }
            let planned = if self.cfg.lines { super::lines::plan(seen, p, &super::lines::Plan::default()) } else { vec![] };
            for l in planned {
                if let Some(k) = acts.iter().position(|a| *a == l.steps[0]) {
                    let rest = l.steps[1..].to_vec();
                    if !lines.iter().any(|x| x.0 == k && x.1 == rest) {
                        lines.push((k, rest));
                    }
                }
            }
            lines.truncate(3);
            if !lines.is_empty() {
                self.stats.lines_offered += 1;
            }
        }
        if order.len() == 1 && lines.is_empty() {
            self.last_how = "only";
            return top;
        }
        self.last_how = "search";
        if self.cfg.algo == "mcts" {
            return self.mcts(g, seen, p, acts, &lp, &order);
        }
        self.stats.searched += 1;
        self.n += 1;
        let dseed = mix(self.seed ^ mix(self.n ^ ((g.turn as u64) << 32)));
        let lmax = lp[top];
        // candidate slots: slot i < acts.len() is move i played on its own; the slots after are turn lines (their
        // first move, then the rest of the line in the rollout)
        let n = acts.len();
        let act_of: Vec<usize> = (0..n).chain(lines.iter().map(|l| l.0)).collect();
        for k in 0..lines.len() {
            order.push(n + k);
        }
        if risk.iter().any(|&r| r > 0.0) {
            self.stats.exposed += 1;
        }
        let pen = |i: usize| self.cfg.expose * risk[act_of[i]];
        let mut zsum = vec![0.0f64; act_of.len()];
        let tie = self.cfg.leaf_tie;
        let score0 = |sum: f64, cnt: usize, i: usize, zs: &[f64]| {
            sum / cnt.max(1) as f64 + tie * zs[i] / cnt.max(1) as f64 + self.cfg.prior * (lp[act_of[i]] - lmax) - pen(i)
        };
        let score = score0;
        let mut sum = vec![0.0f64; act_of.len()];
        let mut cnt = vec![0usize; act_of.len()];
        let lists = if self.cfg.infer { fitting_lists(g, p) } else { vec![] };
        let mut alive = order.clone();
        let rounds = (usize::BITS - (alive.len() - 1).leading_zeros()).max(1) as usize; // ceil(log2 n)
        // lines are searched on top of the budget, so the single moves keep their rollouts
        let sims = self.cfg.sims * order.len() / (order.len() - lines.len()).max(1);
        for r in 0..rounds {
            let per = (sims / (alive.len() * rounds)).max(1);
            for &i in &alive {
                let rest: &[Action] = if i >= n { &lines[i - n].1 } else { &[] };
                for _ in 0..per {
                    let j = cnt[i] as u64;
                    let v = self.rollout(g, p, Some(&acts[act_of[i]]), rest, dseed ^ mix(j + 1), &lists, self.goal);
                    sum[i] += v;
                    if tie != 0.0 {
                        let c = v.clamp(1e-4, 1.0 - 1e-4);
                        zsum[i] += (c / (1.0 - c)).ln();
                    }
                    cnt[i] += 1;
                    self.stats.rollouts += 1;
                }
            }
            if r + 1 < rounds {
                alive.sort_by(|&a, &b| score(sum[b], cnt[b], b, &zsum).partial_cmp(&score(sum[a], cnt[a], a, &zsum)).unwrap());
                alive.truncate((alive.len() + 1) / 2);
            }
        }
        // punishing replies: each finalist that leaves its character exerted and banishable is rolled out again with
        // the opponent's turn opening on that challenge (same deals); a worse result pulls its score down
        let mut adj = vec![0.0f64; act_of.len()];
        if self.cfg.punish > 0.0 && self.cfg.depth > 0 {
            let before = *alive
                .iter()
                .max_by(|&&a, &&b| score0(sum[a], cnt[a], a, &zsum).partial_cmp(&score0(sum[b], cnt[b], b, &zsum)).unwrap().then(b.cmp(&a)))
                .unwrap();
            for &i in &alive {
                let u = match acts[act_of[i]] {
                    Action::Quest(u) => u,
                    Action::Challenge(u, _) => u,
                    _ => continue,
                };
                let replies = super::expose::punishers(seen, u);
                if replies.is_empty() || cnt[i] == 0 {
                    continue;
                }
                self.stats.punish_tested += 1;
                let rest: &[Action] = if i >= n { &lines[i - n].1 } else { &[] };
                let norm = sum[i] / cnt[i] as f64;
                let mut worst = norm;
                for &k in replies.iter().take(2) {
                    let reply = Action::Challenge(k, u);
                    let (mut ps, mut made) = (0.0, 0usize);
                    for j in 0..cnt[i] as u64 {
                        let (v, m) = self.rollout_reply(g, p, Some(&acts[act_of[i]]), rest, dseed ^ mix(j + 1), &lists, self.goal, Some(&reply));
                        ps += v;
                        made += m as usize;
                        self.stats.rollouts += 1;
                    }
                    if made > 0 {
                        worst = worst.min(ps / cnt[i] as f64);
                    }
                }
                if std::env::var_os("LORCANA_SEARCH_LOG").is_some() {
                    eprintln!("PUNISH {} by {:?}: {norm:.3} -> {worst:.3}", acts[act_of[i]].fmt(), replies);
                }
                adj[i] = -self.cfg.punish * (norm - worst);
            }
            let score = |sum: f64, cnt: usize, i: usize, zs: &[f64]| score0(sum, cnt, i, zs) + adj[i];
            let after = *alive
                .iter()
                .max_by(|&&a, &&b| score(sum[a], cnt[a], a, &zsum).partial_cmp(&score(sum[b], cnt[b], b, &zsum)).unwrap().then(b.cmp(&a)))
                .unwrap();
            if after != before {
                self.stats.punish_changed += 1;
            }
        }
        let score = |sum: f64, cnt: usize, i: usize, zs: &[f64]| score0(sum, cnt, i, zs) + adj[i];
        let mut best = *alive
            .iter()
            .max_by(|&&a, &&b| score(sum[a], cnt[a], a, &zsum).partial_cmp(&score(sum[b], cnt[b], b, &zsum)).unwrap().then(b.cmp(&a)))
            .unwrap();
        // a searched ink (`ink_search`) is its own decision, as in LookaheadPolicy.search_ink: no margin
        let ink_pick = neutral_last && act_of[best] == acts.len() - 1;
        // the bot's own move stands unless another move beats it by `margin` (a line that starts with the bot's
        // own move is that move)
        if self.cfg.margin > 0.0
            && !ink_pick
            && act_of[best] != top
            // (not when the bot's own move just failed the punishing-reply test: that is a paired result, not noise)
            && adj[top] == 0.0
            && score(sum[best], cnt[best], best, &zsum) - score(sum[top], cnt[top], top, &zsum) < self.cfg.margin
        {
            best = top;
        }
        if self.cfg.info_tie > 0.0 && !ink_pick && !sanity::info_move(seen, &acts[act_of[best]]) {
            // information first: the best-scored information move that is close enough
            let b = score(sum[best], cnt[best], best, &zsum);
            if let Some(&k) = order
                .iter()
                .filter(|&&k| {
                    cnt[k] > 0 && sanity::info_move(seen, &acts[act_of[k]]) && score(sum[k], cnt[k], k, &zsum) >= b - self.cfg.info_tie
                })
                .max_by(|&&a, &&c| score(sum[a], cnt[a], a, &zsum).partial_cmp(&score(sum[c], cnt[c], c, &zsum)).unwrap())
            {
                best = k;
            }
        }
        if act_of[best] != top {
            self.stats.changed += 1;
        }
        self.line = None;
        if best >= n {
            self.stats.lines_played += 1;
            let rest = lines[best - n].1.clone();
            if !rest.is_empty() {
                self.line = Some((g.turn, rest));
            }
        }
        // information first: "information move, then the chosen move (and its line)" against the chosen move alone
        let mut info_pick = None;
        if self.cfg.info_first > 0.0 && !ink_pick && acts[act_of[best]] != Action::End && cnt[best] > 0 && !sanity::info_now(seen, &acts[act_of[best]]) {
            let actor = |a: &Action| match a {
                Action::Quest(u) | Action::Challenge(u, _) | Action::Play(u) | Action::Shift(u, ..) | Action::Sing(u, _)
                | Action::Boost(u) | Action::Ability(u, ..) | Action::GenAbility(u, _) | Action::Move(u, _) => Some(*u),
                _ => None,
            };
            let chosen = acts[act_of[best]].clone();
            let mut follow = vec![chosen.clone()];
            if best >= n {
                follow.extend(lines[best - n].1.iter().cloned());
            }
            let used: Vec<Uid> = follow.iter().filter_map(actor).collect();
            let singers: Vec<Uid> = follow.iter().flat_map(|a| if let Action::Sing(_, s) = a { s.clone() } else { vec![] }).collect();
            let base = sum[best] / cnt[best] as f64;
            let infos: Vec<usize> = (0..n)
                .filter(|&k| {
                    k != act_of[best]
                        && !matches!(acts[k], Action::Ink(_))
                        && actor(&acts[k]).is_some_and(|u| !used.contains(&u) && !singers.contains(&u))
                        && sanity::info_now(seen, &acts[k])
                })
                .take(2)
                .collect();
            for k in infos {
                let mut ps = 0.0;
                for j in 0..cnt[best] as u64 {
                    ps += self.rollout(g, p, Some(&acts[k]), &follow, dseed ^ mix(j + 1), &lists, self.goal);
                    self.stats.rollouts += 1;
                }
                if ps / cnt[best] as f64 >= base - self.cfg.info_first {
                    self.stats.info_moved += 1;
                    self.line = Some((g.turn, follow.clone()));
                    info_pick = Some(k);
                    break;
                }
            }
        }
        let best = info_pick.unwrap_or(act_of[best]);
        // a move's reported score is the better of the move alone and the line it starts
        let mean = |i: usize| -> Option<(f64, usize)> {
            (0..act_of.len())
                .filter(|&s| act_of[s] == i && cnt[s] > 0)
                .map(|s| (sum[s] / cnt[s] as f64, cnt[s]))
                .max_by(|a, b| a.0.partial_cmp(&b.0).unwrap())
        };
        let mut shown: Vec<usize> = vec![];
        for &s in &order {
            if !shown.contains(&act_of[s]) {
                shown.push(act_of[s]);
            }
        }
        self.last_scores = shown.iter().filter_map(|&i| mean(i).map(|(m, c)| (acts[i].clone(), m, c))).collect();
        let q: Vec<Option<f32>> = (0..n).map(|i| mean(i).map(|x| x.0 as f32)).collect();
        self.record(g, seen, p, acts, &lp, best, top, q);
        best
    }

    /// For `rec`: the searched decision as a training position for the no-search bots.
    #[allow(clippy::too_many_arguments)]
    pub(crate) fn record(&mut self, g: &Game, seen: &Game, p: u8, acts: &[Action], lp: &[f64], best: usize, top: usize, q: Vec<Option<f32>>) {
        if self.rec.is_some() {
            if let Some(lm) = self.base.model_logp(seen, p, acts) {
                let ctx = self.ctx.get(g);
                let r = crate::learn::distill::Rec::new(seen, p, acts, &ctx, lp, &lm, best, top, q);
                self.rec.as_mut().unwrap().push(r);
            }
        }
    }

    /// With `lines`: the ink moves left after keeping the cards of the best turn line (this turn's, with the ink
    /// about to be added, or the one `hold` more ink brings) out of the inkwell (unchanged if that would leave
    /// none), and whether this turn's ink is what brings a line online.
    fn hold_pieces(&mut self, seen: &Game, p: u8, inks: Vec<Action>) -> (Vec<Action>, bool) {
        if !self.cfg.lines {
            return (inks, false);
        }
        let cfg = super::lines::Plan::default();
        let now = super::lines::best(seen, p, 0, &cfg);
        let inked = super::lines::best(seen, p, 1, &cfg);
        let unlock = match (&now, &inked) {
            (None, Some(_)) => true,
            (Some(a), Some(b)) => b.0 > a.0 + cfg.edge,
            _ => false,
        };
        let mut keep: Vec<Uid> = inked.map(|x| x.1).unwrap_or_default();
        if self.cfg.hold > 0 {
            for u in super::lines::pieces(seen, p, 1 + self.cfg.hold, &cfg) {
                if !keep.contains(&u) {
                    keep.push(u);
                }
            }
        }
        if keep.is_empty() {
            return (inks, false);
        }
        let other: Vec<Action> = inks.iter().filter(|a| !matches!(a, Action::Ink(u) if keep.contains(u))).cloned().collect();
        if other.is_empty() {
            // every inkable card is part of the line: inking one can't bring it online
            return (inks, false);
        }
        if other.len() < inks.len() {
            self.stats.held += 1;
        }
        (other, unlock)
    }

    fn pick(&mut self, g: &Game, p: u8, actions: &[Action]) -> Action {
        self.last_scores.clear();
        self.last_how = "";
        let copy = if self.cfg.hide { Some(self.hidden_copy(g, p)) } else { None };
        let seen: &Game = copy.as_ref().unwrap_or(g);
        let mut acts: Vec<Action> = actions.to_vec();
        let inks: Vec<Action> = acts.iter().filter(|a| matches!(a, Action::Ink(_))).cloned().collect();
        let mut ink_cand = None;
        if !inks.is_empty() && self.cfg.info_first > 0.0 && self.cfg.sims > 0 {
            // an information quest before the ink (the ink choice then sees the card): the quest first against the
            // bot playing the turn itself, on the same deals
            let rest: Vec<Action> = acts.iter().filter(|a| !matches!(a, Action::Ink(_))).cloned().collect();
            let quests: Vec<Action> =
                rest.iter().filter(|a| matches!(a, Action::Quest(_)) && sanity::info_now(seen, a)).take(2).cloned().collect();
            if !quests.is_empty() && hardrules::hard_rule(seen, p, &rest).is_none() {
                self.n += 1;
                let dseed = mix(self.seed ^ mix(self.n ^ ((g.turn as u64) << 32) ^ 0x1F0_0000));
                let lists = if self.cfg.infer { fitting_lists(g, p) } else { vec![] };
                let k = (self.cfg.sims / 4).max(4) as u64;
                let mean = |me: &Self, a: Option<&Action>| (0..k).map(|j| me.rollout(g, p, a, &[], dseed ^ mix(j + 1), &lists, me.goal)).sum::<f64>() / k as f64;
                let own = mean(self, None);
                self.stats.rollouts += k;
                for q in &quests {
                    let v = mean(self, Some(q));
                    self.stats.rollouts += k;
                    if v >= own - self.cfg.info_first {
                        self.stats.info_moved += 1;
                        self.last_how = "info";
                        return q.clone();
                    }
                }
            }
        }
        if !inks.is_empty() {
            let (mut inks, unlock) = self.hold_pieces(seen, p, inks);
            if self.cfg.discount_hold {
                inks = hold_discounted(seen, p, inks);
            }
            match self.base.ink_move(seen, p, inks.clone(), &acts) {
                Ok(a) => {
                    self.last_how = "ink";
                    return a;
                }
                // the bot would not ink, but this ink brings a turn line online: ink its least useful card
                Err(_) if unlock => {
                    self.last_how = "ink";
                    return inks[Greedy::default().ink_pick(seen, p, &inks)].clone();
                }
                Err(rest) => {
                    if self.cfg.ink_search {
                        ink_cand = self.base.ink_forced(seen, p, inks, &acts);
                    }
                    acts = rest
                }
            }
        }
        if acts.len() > 1 {
            acts = sanity::prune(seen, p, &acts, true);
            acts = self.base.keep_moves(seen, p, acts);
        }
        let neutral_last = ink_cand.is_some();
        if let Some(a) = ink_cand {
            acts.push(a);
        }
        if acts.len() == 1 {
            self.last_how = "only";
            return acts[0].clone();
        }
        if self.cfg.race {
            if let Some(a) = super::race::lethal_move(seen, p, &acts, &super::race::LethalCfg::default()) {
                self.last_how = "lethal";
                return a;
            }
        }
        if let Some(a) = hardrules::hard_rule(seen, p, &acts) {
            self.last_how = "hard_rule";
            return a;
        }
        if !self.cfg.plan.is_empty() && self.goal_at != (g.turn, p) {
            self.goal_at = (g.turn, p);
            self.goal = self.choose_goal(g, p);
            self.stats.goals[Goal::ALL.iter().position(|&x| x == self.goal).unwrap()] += 1;
        }
        // the bot's own plan (e.g. the Leviathan combo turn) is one more candidate for the search, not an override
        let plan = self.base.plan_move(seen, p, &acts).and_then(|a| acts.iter().position(|b| *b == a));
        let i = self.search(g, seen, p, &acts, plan, neutral_last);
        let a = acts[i].clone();
        self.base.finish_move(seen, p, a, &acts)
    }
}

/// Characters in p's hand that another play this turn makes cheaper and affordable, after inking one of `inks`
/// (Grandmother Willow then a free 1-cost character, Akood et Emuti then a character 2 cheaper).
pub fn discount_unlocked(g: &Game, p: u8, inks: &[Action]) -> Vec<Uid> {
    let pols = || [super::greedy::quick(), super::greedy::quick()];
    let cost = |h: &Game, y: Uid| h.char_cost(p, y, h.c(y).d.cost);
    let mut out: Vec<Uid> = vec![];
    for x in inks {
        let mut h = g.clone_with(pols());
        if h.do_action(x).is_err() {
            continue;
        }
        let plays: Vec<Uid> = h.legal_actions().iter().filter_map(|a| match a {
            Action::Play(r) => Some(*r),
            _ => None,
        }).collect();
        for r in plays {
            let before: Vec<(Uid, i32)> =
                h.pl(p).hand.iter().filter(|&&y| y != r && h.c(y).d.is_char()).map(|&y| (y, cost(&h, y))).collect();
            let mut h2 = h.clone_with(pols());
            if h2.do_action(&Action::Play(r)).is_err() || h2.active != p {
                continue;
            }
            let ink = h2.ink_available(p);
            for (y, c0) in before {
                if h2.pl(p).hand.contains(&y) && cost(&h2, y) < c0 && cost(&h2, y) <= ink && !out.contains(&y) {
                    out.push(y);
                }
            }
        }
    }
    out
}

/// The ink moves left after keeping `discount_unlocked` characters out of the inkwell (unchanged if none is left).
pub fn hold_discounted(g: &Game, p: u8, inks: Vec<Action>) -> Vec<Action> {
    let keep = discount_unlocked(g, p, &inks);
    if keep.is_empty() {
        return inks;
    }
    let other: Vec<Action> = inks.iter().filter(|a| !matches!(a, Action::Ink(u) if keep.contains(u))).cloned().collect();
    if other.is_empty() {
        inks
    } else {
        other
    }
}

impl Policy for SearchPolicy {
    fn typed_decisions(&self) -> bool {
        self.base.typed_decisions()
    }
    fn tracks_calls(&self) -> bool {
        self.base.tracks_calls()
    }
    fn has_decide(&self) -> bool {
        self.base.has_decide()
    }
    fn has_prefer(&self) -> bool {
        self.base.has_prefer()
    }
    fn mulligan(&mut self, g: &Game, p: u8, hand: &[Uid]) -> Vec<Uid> {
        self.base.mulligan(g, p, hand)
    }
    fn choose_action(&mut self, g: &Game, p: u8, actions: &[Action]) -> usize {
        self.stats.decisions += 1;
        if actions.len() == 1 {
            self.base.note_move(g, p, &actions[0]);
            self.ctx.record(g, &actions[0]);
            return 0;
        }
        let a = self.pick(g, p, actions);
        if std::env::var_os("LORCANA_SEARCH_LOG").is_some() {
            let sc: Vec<String> = self.last_scores.iter().map(|(x, m, c)| format!("{}={m:.3}/{c}", x.fmt())).collect();
            eprintln!("SEARCH p{p} t{} lore {}-{} {} -> {} [{}]", g.turn, g.pl(p).lore, g.pl(Game::opp(p)).lore, self.last_how, a.fmt(), sc.join(" "));
        }
        self.base.note_move(g, p, &a);
        self.ctx.record(g, &a);
        actions.iter().position(|b| *b == a).expect("search picked an illegal action")
    }
    fn choose(&mut self, g: &Game, p: u8, kind: &'static str, options: &[Choice], info: &AskInfo) -> Option<usize> {
        // under `hide` the bot answers on a redealt copy, unless an option is a card in the opponent's hand (the
        // effect has shown us that hand, and redealing it would remove the very cards on offer)
        let o = Game::opp(p);
        let shown = options.iter().any(|c| matches!(c, Choice::Card(u) if g.pl(o).hand.contains(u)));
        if !self.cfg.hide || shown {
            return self.base.choose(g, p, kind, options, info);
        }
        let h = self.hidden_copy(g, p);
        self.base.choose(&h, p, kind, options, info)
    }
}

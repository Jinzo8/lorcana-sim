//! The turn planner: finds a good order for the rest of this turn's plays before any look-ahead past the turn.
//! Like the search it is a layer, not a bot: `TurnPlanPolicy` wraps any bot that implements `Searchable`, and the
//! roster switches it on by name (on by default for the bots without search; "mooo-turnplan" turns it off, "mooo+turnplan:beam=16" changes
//! settings, "mooo+turnplan+search" keeps it on under the search). Not to be confused with bot/plan.rs, the plan-level
//! search's goals.
//!
//! At each of our moves with a real choice (after the bot's own ink decision, the move filters and the hard rules,
//! exactly as the search does) the planner:
//!   1. takes a copy of the game as we can see it (the opponent's hand and deck and our deck order redealt, with
//!      `hide`, the default);
//!   2. runs a beam search over sequences of our own moves this turn (no inking: the bot decides that), where every
//!      node is scored by what the turn is worth if we end it there: the position right after our end of turn,
//!      judged by the search's leaf (`search::leaf_value`, the value model by default). A line that wins the game
//!      scores 1. Positions reached by different orders are merged (a fingerprint of everything we can see);
//!   3. credits each first move with the best line that starts with it, and plays the best first move, unless it
//!      beats the bot's own first move by less than `margin`, in which case the bot's move stands. "End now" is a
//!      candidate only when it is the bot's own move (`no_end`): the value model over-rates keeping cards in hand,
//!      and letting it end turns early cost MOOO 4 points of win rate;
//!   4. plans again at the next decision (cheap: ~5 ms). With `commit` it instead follows the line while the
//!      position is the one the plan expected (a draw, a different effect choice or an ink makes it plan again);
//!      that is ~35% faster and 1 point weaker.
//!
//! The planner judges whole turns, so it fixes sequencing (challenge before questing, ready effects before
//! questing, playing the discount before the expensive card, singing with the right character, holding a quest for
//! lethal) without looking at what the opponent does next. It is cheap next to the search and composes with it:
//! with "+turnplan+search", the planner's move becomes the bot's instinct (its top-scored move), which the search then
//! checks with rollouts.

use std::collections::hash_map::DefaultHasher;
use std::collections::HashSet;
use std::hash::{Hash, Hasher};

use serde::{Deserialize, Serialize};

use super::hardrules;
use super::human::{bot_config, HumanPolicy};
use super::sanity;
use super::search::{determinize, leaf_value, SearchConfig, Searchable};
use crate::game::{Action, Game};
use crate::policy::{AskInfo, Choice, Policy};
use crate::rng::PyRandom;
use crate::state::{Uid, Zone};

#[derive(Clone, Debug, Serialize, Deserialize, PartialEq)]
#[serde(default)]
pub struct TurnPlanConfig {
    /// lines kept after each move of the beam search
    pub beam: usize,
    /// most moves in a planned line
    pub steps: usize,
    /// most positions scored per plan (the beam stops early when it runs out)
    pub budget: usize,
    /// play a first move other than the bot's own only when its best line is worth at least this much more
    /// (chance to win)
    pub margin: f64,
    /// bot that answers effect choices inside the plan (both seats)
    pub roll: String,
    /// leaf score, as SearchConfig::leaf ("value", "eval", "learned")
    pub leaf: String,
    /// plan on a redealt copy, never the real hidden cards
    pub hide: bool,
    /// keep following the planned line while the position is the expected one
    pub commit: bool,
    /// with the search: how far (nats) above the bot's best score the planned move is put
    pub boost: f64,
    /// never end the turn earlier than the bot would: "end now" is a candidate only when it is the bot's own move
    pub no_end: bool,
    /// the leaf's free-kill term (SearchConfig::leaf_expose): how much the free kills left open at the end of the
    /// planned turn count; 0 = off
    pub expose: f64,
}

impl Default for TurnPlanConfig {
    fn default() -> Self {
        TurnPlanConfig {
            beam: 8,
            steps: 12,
            budget: 1500,
            margin: 0.03,
            roll: "mooo".into(),
            leaf: "value".into(),
            hide: true,
            commit: false,
            boost: 1.0,
            no_end: true,
            expose: 0.0,
        }
    }
}

#[derive(Default, Clone, Debug)]
pub struct TurnPlanStats {
    /// decisions with more than one move
    pub decisions: u64,
    /// plans made
    pub plans: u64,
    /// moves played from a committed line without planning again
    pub followed: u64,
    /// planned moves that differed from the bot's own top move
    pub changed: u64,
    /// positions scored
    pub nodes: u64,
}

/// The result of one plan.
#[derive(Clone, Debug)]
pub struct Plan {
    /// the line to play (first move first)
    pub line: Vec<Action>,
    /// the fingerprint expected after each move of `line`
    pub fps: Vec<u64>,
    /// the line's score (chance to win at the end of the turn)
    pub value: f64,
    /// the bot's own first move's best score
    pub bot_value: f64,
    /// positions scored
    pub nodes: u64,
}

/// A hash of everything player p can see: every card that isn't in a hidden zone (with its state), p's hand, the
/// hidden zones' sizes, lore, ink and the turn. Equal on the real game and on any redealt copy of it.
pub fn fingerprint(g: &Game, p: u8) -> u64 {
    let mut h = DefaultHasher::new();
    let o = Game::opp(p);
    g.turn.hash(&mut h);
    g.active.hash(&mut h);
    g.ended.hash(&mut h);
    for q in [p, o] {
        let pl = g.pl(q);
        pl.lore.hash(&mut h);
        pl.inkwell.len().hash(&mut h);
        g.ink_available(q).hash(&mut h);
        pl.inked.hash(&mut h);
        pl.deck.len().hash(&mut h);
        pl.hand.len().hash(&mut h);
        pl.discard.len().hash(&mut h);
        pl.chars_played.hash(&mut h);
    }
    for (u, c) in g.cards.iter().enumerate() {
        let hidden = matches!(c.zone, Zone::Deck) || (c.zone == Zone::Hand && c.owner == o);
        if hidden {
            continue;
        }
        (u as Uid).hash(&mut h);
        c.d.idx.hash(&mut h);
        (c.zone as u8).hash(&mut h);
        if c.zone == Zone::Play {
            c.exerted.hash(&mut h);
            c.damage.hash(&mut h);
            c.at.hash(&mut h);
            c.under.len().hash(&mut h);
            c.entered_turn.hash(&mut h);
            c.mods.len().hash(&mut h);
            c.used.0.len().hash(&mut h);
            c.tmp.0.len().hash(&mut h);
        }
    }
    h.finish()
}

fn mix(mut x: u64) -> u64 {
    x = x.wrapping_add(0x9E3779B97F4A7C15);
    x = (x ^ (x >> 30)).wrapping_mul(0xBF58476D1CE4E5B9);
    x = (x ^ (x >> 27)).wrapping_mul(0x94D049BB133111EB);
    x ^ (x >> 31)
}

struct Node {
    g: Game,
    /// index of the first move (into the root's moves)
    first: usize,
    line: Vec<Action>,
    fps: Vec<u64>,
    /// what ending the turn here is worth
    val: f64,
}

/// The planner itself, usable on its own (e.g. by the overlay or another layer).
pub struct Planner {
    pub cfg: TurnPlanConfig,
    leaf: SearchConfig,
    seed: u64,
    n: u64,
}

impl Planner {
    pub fn new(cfg: TurnPlanConfig, seed: u64) -> Self {
        let leaf = SearchConfig { leaf: cfg.leaf.clone(), leaf_expose: cfg.expose, ..SearchConfig::default() };
        Planner { cfg, leaf, seed, n: 0 }
    }

    fn pols(&self, s: u64) -> [Box<dyn Policy>; 2] {
        let mk = |k: u64| -> Box<dyn Policy> {
            let mut c = super::roster::spec(&self.cfg.roll).map(|x| x.cfg).or_else(|| bot_config(&self.cfg.roll)).expect("unknown plan bot");
            // playouts stay on the bot's own model (d1): the human blend (human_mix) is for the real move choice only
            c.human_mix = 0.0;
            c.temp = 0.0;
            let mut pol = HumanPolicy::new(c, mix(s ^ k) >> 11);
            pol.gr.simulating = true;
            Box::new(pol)
        };
        [mk(1), mk(2)]
    }

    /// What ending the turn in `g` is worth to p.
    fn end_value(&self, g: &Game, p: u8, s: u64) -> f64 {
        if g.ended {
            return leaf_value(g, p, &self.leaf);
        }
        let mut h = g.clone_with(self.pols(s));
        let _ = h.end_turn();
        leaf_value(&h, p, &self.leaf)
    }

    /// The moves the plan tries in `g`: legal, not inks, through the bots' move filters.
    fn moves(g: &Game, p: u8) -> Vec<Action> {
        let acts: Vec<Action> = g.legal_actions().into_iter().filter(|a| !matches!(a, Action::Ink(_))).collect();
        if acts.len() > 1 {
            sanity::prune(g, p, &acts, true)
        } else {
            acts
        }
    }

    /// Plan p's turn from `g` (already a copy p may look at) over the first moves `acts`; `top` is the bot's own
    /// first move (an index into `acts`). The returned line starts with a move of `acts`.
    pub fn plan(&mut self, g: &Game, p: u8, acts: &[Action], top: usize) -> Plan {
        self.n += 1;
        let base = mix(self.seed ^ mix(self.n ^ ((g.turn as u64) << 40)));
        let mut sn = 0u64;
        let mut next_seed = || {
            sn += 1;
            mix(base ^ sn)
        };
        let mut nodes = 0u64;
        // best[i]: the best line starting with acts[i]
        let mut best: Vec<Option<(f64, Vec<Action>, Vec<u64>)>> = vec![None; acts.len()];
        let mut seen: HashSet<(usize, u64)> = HashSet::new();
        let root_val = self.end_value(g, p, next_seed());
        nodes += 1;
        let mut beam: Vec<Node> = Vec::new();
        for (i, a) in acts.iter().enumerate() {
            if *a == Action::End {
                if self.cfg.no_end && i != top {
                    continue;
                }
                best[i] = Some((root_val, vec![Action::End], vec![fingerprint(g, p)]));
                continue;
            }
            let mut h = g.clone_with(self.pols(next_seed()));
            let _ = h.do_action(a);
            let fp = fingerprint(&h, p);
            let val = self.end_value(&h, p, next_seed());
            nodes += 1;
            seen.insert((i, fp));
            beam.push(Node { g: h, first: i, line: vec![a.clone()], fps: vec![fp], val });
        }
        let note = |best: &mut Vec<Option<(f64, Vec<Action>, Vec<u64>)>>, n: &Node| {
            if best[n.first].as_ref().map_or(true, |b| n.val > b.0) {
                best[n.first] = Some((n.val, n.line.clone(), n.fps.clone()));
            }
        };
        for n in &beam {
            note(&mut best, n);
        }
        let keep = |mut v: Vec<Node>, w: usize| -> Vec<Node> {
            // the best w lines, plus the best line of the bot's own first move (so it is judged as deeply as the rest)
            v.sort_by(|a, b| b.val.partial_cmp(&a.val).unwrap());
            let mut out: Vec<Node> = Vec::new();
            let mut rest: Vec<Node> = Vec::new();
            for n in v {
                if out.len() < w {
                    out.push(n);
                } else {
                    rest.push(n);
                }
            }
            if !out.iter().any(|n| n.first == top) {
                if let Some(k) = rest.iter().position(|n| n.first == top) {
                    out.push(rest.swap_remove(k));
                }
            }
            out
        };
        beam = keep(beam, self.cfg.beam);
        let mut step = 1;
        while !beam.is_empty() && step < self.cfg.steps && (nodes as usize) < self.cfg.budget {
            let mut kids: Vec<Node> = Vec::new();
            'outer: for n in &beam {
                if n.g.ended || n.g.active != p {
                    continue;
                }
                for a in Self::moves(&n.g, p) {
                    if a == Action::End {
                        continue;
                    }
                    if nodes as usize >= self.cfg.budget {
                        break 'outer;
                    }
                    let mut h = n.g.clone_with(self.pols(next_seed()));
                    let _ = h.do_action(&a);
                    let fp = fingerprint(&h, p);
                    if !seen.insert((n.first, fp)) {
                        continue;
                    }
                    let val = self.end_value(&h, p, next_seed());
                    nodes += 1;
                    let mut line = n.line.clone();
                    line.push(a);
                    let mut fps = n.fps.clone();
                    fps.push(fp);
                    let k = Node { g: h, first: n.first, line, fps, val };
                    note(&mut best, &k);
                    kids.push(k);
                }
            }
            beam = keep(kids, self.cfg.beam);
            step += 1;
        }
        let (mut bi, mut bv) = (top, f64::NEG_INFINITY);
        for (i, b) in best.iter().enumerate() {
            if let Some(b) = b {
                if b.0 > bv {
                    bi = i;
                    bv = b.0;
                }
            }
        }
        let bot_value = best[top].as_ref().map_or(f64::NEG_INFINITY, |b| b.0);
        if bi != top && best[top].is_some() && bv - bot_value < self.cfg.margin {
            bi = top;
        }
        let (value, line, fps) = best[bi].clone().unwrap_or((root_val, vec![acts[top].clone()], vec![0]));
        Plan { line, fps, value, bot_value, nodes }
    }
}

/// A bot with the turn planner.
pub struct TurnPlanPolicy {
    pub planner: Planner,
    pub base: Box<dyn Searchable>,
    seed: u64,
    hn: u64,
    pub stats: TurnPlanStats,
    /// the committed line: moves still to play and the fingerprint expected before each
    line: Vec<(Action, u64)>,
}

impl TurnPlanPolicy {
    pub fn wrap(base: Box<dyn Searchable>, cfg: TurnPlanConfig, seed: u64) -> Self {
        TurnPlanPolicy { planner: Planner::new(cfg, seed ^ 0x9_1A4), base, seed, hn: 0, stats: TurnPlanStats::default(), line: Vec::new() }
    }

    fn hidden_copy(&mut self, g: &Game, p: u8) -> Game {
        self.hn += 1;
        let s = mix(self.seed ^ mix(self.hn ^ 0x91A4_0000_0000));
        let mut h = g.clone_with(self.planner.pols(s));
        if self.planner.cfg.hide {
            let mut rng = PyRandom::new(mix(s) >> 11);
            determinize(&mut h, p, &mut rng);
            h.rng = PyRandom::new(mix(s ^ 0xABCD) >> 11);
        }
        h
    }

    /// The planned move among `acts` (the moves left after inking, the filters and the hard rules), on `seen`.
    /// Uses the committed line when the position is the one expected.
    fn planned(&mut self, g: &Game, p: u8, acts: &[Action]) -> Action {
        let fp = fingerprint(g, p);
        if self.planner.cfg.commit {
            if let Some((a, want)) = self.line.first().cloned() {
                if want == fp && acts.contains(&a) {
                    self.line.remove(0);
                    self.stats.followed += 1;
                    return a;
                }
            }
        }
        self.line.clear();
        let seen = self.hidden_copy(g, p);
        let lp = self.base.move_scores(&seen, p, acts);
        let top = super::human::argmax(&lp);
        let plan = self.planner.plan(&seen, p, acts, top);
        self.stats.plans += 1;
        self.stats.nodes += plan.nodes;
        let a = plan.line[0].clone();
        if a != acts[top] {
            self.stats.changed += 1;
            if std::env::var("PLAN_LOG").is_ok() {
                let kind = |a: &Action| a.fmt().split(' ').next().unwrap_or("").to_string();
                eprintln!("CHANGE {} -> {} gain {:.3} line {}", kind(&acts[top]), kind(&a), plan.value - plan.bot_value,
                    plan.line.iter().map(|x| kind(x)).collect::<Vec<_>>().join(","));
            }
        }
        // the fingerprint before move k+1 is the one after move k
        for k in 1..plan.line.len() {
            self.line.push((plan.line[k].clone(), plan.fps[k - 1]));
        }
        a
    }

    fn pick(&mut self, g: &Game, p: u8, actions: &[Action]) -> Action {
        let mut acts: Vec<Action> = actions.to_vec();
        let inks: Vec<Action> = acts.iter().filter(|a| matches!(a, Action::Ink(_))).cloned().collect();
        if !inks.is_empty() {
            match self.base.ink_move(g, p, inks, &acts) {
                Ok(a) => {
                    self.line.clear();
                    return a;
                }
                Err(rest) => acts = rest,
            }
        }
        if acts.len() > 1 {
            acts = sanity::prune(g, p, &acts, true);
            acts = self.base.keep_moves(g, p, acts);
        }
        if acts.len() == 1 {
            return acts[0].clone();
        }
        if let Some(a) = hardrules::hard_rule(g, p, &acts) {
            self.line.clear();
            return a;
        }
        // the bot's own plan (e.g. the Leviathan combo turn of the "-er" bots) comes first, as in the bot itself
        if let Some(a) = self.base.plan_move(g, p, &acts) {
            if acts.contains(&a) {
                self.line.clear();
                return a;
            }
        }
        self.planned(g, p, &acts)
    }
}

impl Policy for TurnPlanPolicy {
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
        let a = if actions.len() == 1 {
            actions[0].clone()
        } else {
            self.stats.decisions += 1;
            self.pick(g, p, actions)
        };
        if a == Action::End {
            self.line.clear();
        }
        self.base.note_move(g, p, &a);
        actions.iter().position(|b| *b == a).expect("plan picked an illegal action")
    }
    fn choose(&mut self, g: &Game, p: u8, kind: &'static str, options: &[Choice], info: &AskInfo) -> Option<usize> {
        self.base.choose(g, p, kind, options, info)
    }
}

/// Under the search: the planned move becomes the bot's top-scored move, so the search's rollouts check it.
impl Searchable for TurnPlanPolicy {
    fn move_scores(&mut self, g: &Game, p: u8, actions: &[Action]) -> Vec<f64> {
        let mut s = self.base.move_scores(g, p, actions);
        if actions.len() < 2 {
            return s;
        }
        self.stats.decisions += 1;
        let a = self.planned(g, p, actions);
        if let Some(i) = actions.iter().position(|b| *b == a) {
            let mx = s.iter().cloned().fold(f64::NEG_INFINITY, f64::max);
            s[i] = mx + self.planner.cfg.boost;
        }
        s
    }
    fn ink_move(&mut self, g: &Game, p: u8, inks: Vec<Action>, actions: &[Action]) -> Result<Action, Vec<Action>> {
        self.base.ink_move(g, p, inks, actions)
    }
    fn ink_forced(&mut self, g: &Game, p: u8, inks: Vec<Action>, actions: &[Action]) -> Option<Action> {
        self.base.ink_forced(g, p, inks, actions)
    }
    fn finish_move(&mut self, g: &Game, p: u8, a: Action, actions: &[Action]) -> Action {
        // the planner already ordered the turn; the bot's own fix-ups apply only to a move the planner didn't pick
        if self.line.is_empty() {
            return self.base.finish_move(g, p, a, actions);
        }
        a
    }
    fn plan_move(&mut self, g: &Game, p: u8, actions: &[Action]) -> Option<Action> {
        self.base.plan_move(g, p, actions)
    }
    fn keep_moves(&mut self, g: &Game, p: u8, actions: Vec<Action>) -> Vec<Action> {
        self.base.keep_moves(g, p, actions)
    }
    fn note_move(&mut self, g: &Game, p: u8, a: &Action) {
        if *a == Action::End {
            self.line.clear();
        }
        self.base.note_move(g, p, a)
    }
    fn model_logp(&mut self, g: &Game, p: u8, actions: &[Action]) -> Option<Vec<f64>> {
        self.base.model_logp(g, p, actions)
    }
}

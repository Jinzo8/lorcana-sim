//! ai.HumanPolicy and the named bots of lorcana/bots.py: the human move model (log P_human over the legal moves)
//! with a play-style lean, a nudge toward the move's one-step gain, a "count the damage" challenge term and the
//! hard rules, sampled at the bot's temperature. Inking and effect choices are GreedyPolicy's.

use super::eval::evaluate;
use super::greedy::Greedy;
use super::{hardrules, mulligan, nets, sanity};
use crate::abilities as ab;
use crate::game::{Action, Game};
use crate::policy::{AskInfo, Choice, Policy};
use crate::learn::policy::{self as v5, CtxTracker};
use crate::rng::PyRandom;
use crate::state::Uid;
use std::cell::RefCell;

/// Which human move model a bot reads.
#[derive(Clone, Copy, Debug, PartialEq, Default)]
pub enum Net {
    /// v4 (lorcana/humannet.py, human_policy4.json): the Python bots' model; CODY, MATT and MOOO match Python
    #[default]
    V4,
    /// v5 (learn::policy, rust/data/policy_v5.json): trained in Rust on every replay, turn context included
    V5,
    /// v5 without the greedy-gain inputs (policy_v5_fast.json): no one-step simulation per move, for move ordering
    V5Fast,
    /// v5 distilled from the search (learn::distill, policy_d1.json): the bot's scores pick what MOOO+search picks
    D1,
    /// round two (policy_d2.json): d1 retrained on what MOOO+search picks when it plays on d1
    D2,
}

#[derive(Clone, Debug)]
pub struct BotConfig {
    pub name: &'static str,
    pub temp: f64,
    pub guard: bool,
    pub gain: f64,
    pub trade: f64,
    pub floor: f64,
    /// (move kind, logit)
    pub bias: Vec<(&'static str, f64)>,
    /// bots.MULL_HUMAN: mulligan like duels.ink players at this temperature (None: GreedyPolicy's checklist)
    pub mull_human: Option<f64>,
    /// bots.MULL_STYLE: how the bot reacts to the opponent's colours when a runner shows them (lorcana/matchup.py)
    pub mull_style: Option<&'static str>,
    /// weight of the six fundamentals (lorcana/fundamentals.py), MOOO only
    pub fund: f64,
    /// the human move model
    pub net: Net,
    /// Circle of Life combo plan (Malicious, Mean, and Scary then To Wither a Flower the same turn): logit weight,
    /// 0 = off. Also keeps both cards out of the inkwell and the discard. Rust only (bot "mooo-mmsw").
    pub combo: f64,
    /// gate the combo plan: only from own turn 5, and only against fast colours (matchup profile fast >= 0.5) or
    /// when the sweep would banish 3+ characters; pieces are protected from ink and discard only against fast colours
    pub combo_gate: bool,
    /// apply the deck notes (bot/notes.rs) when the bot's own deck matches one. Off here so bot_config stays the
    /// Python bots move for move; the roster (bot/roster.rs) turns it on for every bot ("-notes" turns it off).
    pub notes: bool,
}

/// bots.BOTS (without ZACH, which needs the look-ahead search), their v5 variants and MIMIC.
///
/// - `cody`, `matt`, `mooo`: the bots on the d1 model (v5 distilled from MOOO+search, Hayden's default since
///   2026-12-10, results/distill; `-d1` names the same);
/// - `cody-v5`, `matt-v5`, `mooo-v5`: the bots on the v5 human move model (the default before d1);
/// - `cody-v4`, `matt-v4`, `mooo-v4`: the bots as in Python, on the v4 model, move for move the same as the Python
///   bots (lorcana/bots.py); the parity check (rust/parity/py_bots.py vs bottrace) uses these;
/// - `-v5fast`: v5 without the gain inputs;
/// - `-d1`: on v5 distilled from MOOO+search's choices (learn::distill): `mooo-d1` plays, without searching, the
///   move MOOO's search would pick far more often than `mooo` does;
/// - `mimic`: plays like the people in the replays, nothing added: samples its move straight from v5 (temperature
///   1, no style lean, no gain nudge, no trade term), with the hard rules on and the human mulligan model.
pub fn bot_config(name: &str) -> Option<BotConfig> {
    let lower = name.to_ascii_lowercase();
    for (suffix, net) in [("-v5fast", Net::V5Fast), ("-v5", Net::V5), ("-v4", Net::V4), ("-d1", Net::D1), ("-d2", Net::D2)] {
        if let Some(base) = lower.strip_suffix(suffix) {
            let mut c = bot_config_v4(base)?;
            c.name = crate::state::intern(&lower);
            c.net = net;
            return Some(c);
        }
    }
    if lower == "mimic" || lower == "mimic-fast" {
        let mut c = bot_config_v4("cody")?;
        c.name = if lower == "mimic" { "mimic" } else { "mimic-fast" };
        c.temp = 1.0;
        c.gain = 0.0;
        c.trade = 0.0;
        c.bias = vec![];
        c.fund = 0.0;
        c.mull_style = None;
        c.net = if lower == "mimic" { Net::V5 } else { Net::V5Fast };
        return Some(c);
    }
    let mut c = bot_config_v4(&lower)?;
    c.net = Net::D1;
    Some(c)
}

fn bot_config_v4(name: &str) -> Option<BotConfig> {
    let base = |name, temp, bias: Vec<(&'static str, f64)>, mull, style, fund| BotConfig {
        name,
        temp,
        guard: true,
        gain: 0.3,
        trade: 2.0,
        floor: 0.0,
        bias,
        mull_human: Some(mull),
        mull_style: Some(style),
        fund,
        net: Net::V4,
        combo: 0.0,
        combo_gate: false,
        notes: false,
    };
    match name.to_ascii_lowercase().as_str() {
        "cody" => Some(base("cody", 1.0, vec![("challenge", 2.0)], 1.0, "casual", 0.0)),
        "mooo" => Some(base("mooo", 0.0, vec![("challenge", 1.0)], 0.0, "steady", 2.0)),
        "mooo-mmsw" => Some(BotConfig { name: "mooo-mmsw", combo: 4.0, ..base("mooo", 0.0, vec![("challenge", 1.0)], 0.0, "steady", 2.0) }),
        "mooo-mmsw2" => Some(BotConfig { name: "mooo-mmsw2", combo: 4.0, combo_gate: true, ..base("mooo", 0.0, vec![("challenge", 1.0)], 0.0, "steady", 2.0) }),
        "matt" => Some(base("matt", 0.5, vec![("quest", 0.25), ("play", 0.15), ("challenge", 0.5)], 0.5, "racer", 0.0)),
        _ => None,
    }
}

pub struct HumanPolicy {
    pub cfg: BotConfig,
    pub rng: PyRandom,
    pub gr: Greedy,
    /// [moves that were the human model's top pick, moves chosen among 2+ options]
    pub agree: [u64; 2],
    /// what this player has done so far this turn (the v5 model reads it)
    pub ctx: RefCell<CtxTracker>,
    /// the deck note for this bot's deck, once looked up
    note: std::cell::OnceCell<Option<&'static super::notes::DeckNote>>,
}

impl HumanPolicy {
    /// Python: HumanPolicy(seed) with random.Random(seed) for an int seed
    pub fn new(cfg: BotConfig, seed: u64) -> Self {
        HumanPolicy { cfg, rng: PyRandom::new(seed), gr: Greedy::default(), agree: [0, 0], ctx: RefCell::new(CtxTracker::default()), note: Default::default() }
    }

    /// Records a move this player made (for the v5 model's turn context). `choose_action` does this itself;
    /// a policy that only borrows this one's instincts (the search) should call it with the move it played.
    pub fn note_move(&self, g: &Game, a: &Action) {
        self.ctx.borrow_mut().record(g, a);
    }

    /// log P_human over `acts` under the bot's model.
    pub fn logp(&self, g: &Game, p: u8, acts: &[Action], gains: Option<&[f64]>) -> Vec<f64> {
        match self.cfg.net {
            Net::V4 => human_logp(&self.gr, g, p, acts, gains),
            Net::V5 | Net::V5Fast | Net::D1 | Net::D2 => {
                let ctx = self.ctx.borrow_mut().get(g);
                let net = match self.cfg.net {
                    Net::V5 => v5::policy_net(),
                    Net::D1 => v5::policy_net_d1(),
                    Net::D2 => v5::policy_net_d2(),
                    _ => v5::policy_net_fast(),
                };
                v5::logp_with(net, &self.gr, g, p, acts, &ctx, gains)
            }
        }
    }

    /// The deck note this bot applies (None when notes are off or no note matches its deck).
    pub fn deck_note(&self, g: &Game, p: u8) -> Option<&'static super::notes::DeckNote> {
        if !self.cfg.notes {
            return None;
        }
        *self.note.get_or_init(|| super::notes::for_player(g, p))
    }

    /// GreedyPolicy.choose_action: prune moves that can't help, pick, then the Support plan and challenge-first
    pub fn choose_action_py(&mut self, g: &Game, p: u8, actions: &[Action]) -> Action {
        let actions = if actions.len() > 1 { sanity::prune(g, p, actions, !self.gr.simulating) } else { actions.to_vec() };
        let mut a = self.choose_action_inner(g, p, &actions);
        if !self.gr.simulating && actions.len() > 1 {
            if let Some(b) = self.gr.follow_support_plan(g, p, &actions) {
                a = b;
            }
            if let Some(b) = sanity::challenge_first(g, p, &a, &actions) {
                a = b;
            }
        }
        a
    }

    /// HumanPolicy._choose_action
    fn choose_action_inner(&mut self, g: &Game, p: u8, actions: &[Action]) -> Action {
        let inks: Vec<Action> = actions.iter().filter(|a| matches!(a, Action::Ink(_))).cloned().collect();
        if !inks.is_empty() {
            return self.choose_ink(g, p, inks, actions);
        }
        if actions.len() == 1 {
            return actions[0].clone();
        }
        self.pick(g, p, actions)
    }

    /// GreedyPolicy.choose_ink
    fn choose_ink(&mut self, g: &Game, p: u8, inks: Vec<Action>, actions: &[Action]) -> Action {
        match self.ink_step(g, p, inks, actions) {
            Ok(a) => a,
            Err(rest) => self.choose_action_py(g, p, &rest),
        }
    }

    /// GreedyPolicy.choose_ink's decision: Ok(the ink move), or Err(the other moves) when it would not ink now.
    pub fn ink_step(&mut self, g: &Game, p: u8, mut inks: Vec<Action>, actions: &[Action]) -> Result<Action, Vec<Action>> {
        let rest: Vec<Action> = actions.iter().filter(|a| !matches!(a, Action::Ink(_))).cloned().collect();
        if self.gr.ink_stop(g, p) && !rest.is_empty() {
            return Err(rest);
        }
        let hand = g.pl(p).hand.clone();
        let avail = g.ink_available(p);
        let playable: Vec<Uid> = actions
            .iter()
            .filter_map(|a| match a {
                Action::Play(u) | Action::Shift(u, ..) => Some(*u),
                _ => None,
            })
            .collect();
        let only_play = |u: Uid| playable.contains(&u) && !hand.iter().any(|&v| v != u && g.c(v).d.cost <= avail + 1);
        let keep: Vec<Action> = inks.iter().filter(|a| !only_play(nets::act_card(a).unwrap())).cloned().collect();
        if keep.is_empty() {
            if !rest.is_empty() {
                return Err(rest);
            }
        } else if keep.len() < inks.len() {
            inks = keep;
        }
        if self.cfg.combo != 0.0 && (!self.cfg.combo_gate || vs_fast(g, p)) {
            let other: Vec<Action> = inks.iter().filter(|a| !is_piece(g, nets::act_card(a).unwrap())).cloned().collect();
            if !other.is_empty() {
                inks = other;
            }
        }
        if let Some(n) = self.deck_note(g, p) {
            inks = super::notes::filter_inks(n, g, p, inks);
        }
        let i = self.gr.ink_pick(g, p, &inks);
        Ok(inks[i].clone())
    }

    /// HumanPolicy._trade_logit
    fn trade_logit(&self, g: &Game, a: &Action) -> f64 {
        let Action::Challenge(att, tgt) = a else { return 0.0 };
        let (att, tgt) = (*att, *tgt);
        let (ca, ct) = (g.c(att), g.c(tgt));
        let mut kills =
            (ab::challenge_damage(g, att, true) - ab::resist(g, tgt)).max(0) >= ab::willpower(g, tgt) - ct.damage;
        let dies = (ab::challenge_damage(g, tgt, false) - ab::resist(g, att)).max(0) >= ab::willpower(g, att) - ca.damage;
        if ct.tmp.get("shield") != 0 {
            kills = false;
        }
        if kills && !dies {
            return self.cfg.trade;
        }
        if dies && !kills {
            return -2.0 * self.cfg.trade;
        }
        0.0
    }

    /// The bot's move logits (log P_human + lean + gain + trade + fundamentals) and the human model's own top move.
    pub fn instinct(&self, g: &Game, p: u8, actions: &[Action]) -> (Vec<f64>, usize) {
        let mut gains: Option<Vec<f64>> = None;
        if self.cfg.gain != 0.0 {
            let base = evaluate(g, p);
            gains = Some(
                actions
                    .iter()
                    .map(|a| if matches!(a, Action::End) { 0.0 } else { self.gr.score_action(g, p, a) - base })
                    .collect(),
            );
        }
        let mut lp = self.logp(g, p, actions, gains.as_deref());
        let top = argmax(&lp);
        if !self.cfg.bias.is_empty() {
            for (i, a) in actions.iter().enumerate() {
                lp[i] += self.cfg.bias.iter().find(|b| b.0 == a.kind()).map(|b| b.1).unwrap_or(0.0);
            }
        }
        if let Some(gs) = &gains {
            for i in 0..lp.len() {
                lp[i] += self.cfg.gain * gs[i];
            }
        }
        if self.cfg.trade != 0.0 {
            for (i, a) in actions.iter().enumerate() {
                lp[i] += self.trade_logit(g, a);
            }
        }
        if self.cfg.fund != 0.0 {
            let f = super::fundamentals::logits(g, p, actions, self.cfg.fund);
            for i in 0..lp.len() {
                lp[i] += f[i];
            }
        }
        if self.cfg.combo != 0.0 {
            for (i, a) in actions.iter().enumerate() {
                lp[i] += combo_logit(g, p, a, self.cfg.combo, self.cfg.combo_gate);
            }
        }
        if let Some(n) = self.deck_note(g, p) {
            let f = super::notes::logits(n, g, p, actions);
            for i in 0..lp.len() {
                lp[i] += f[i];
            }
        }
        (lp, top)
    }

    /// HumanPolicy._pick
    fn pick(&mut self, g: &Game, p: u8, actions: &[Action]) -> Action {
        if self.cfg.guard {
            if let Some(a) = hardrules::hard_rule(g, p, actions) {
                self.agree[1] += 1;
                let lp = self.logp(g, p, actions, None);
                if actions[argmax(&lp)] == a {
                    self.agree[0] += 1;
                }
                return a;
            }
        }
        let (lp, top) = self.instinct(g, p, actions);
        self.agree[1] += 1;
        if self.cfg.temp > 0.0 {
            let lmax = lp.iter().copied().fold(f64::NEG_INFINITY, f64::max);
            let z: Vec<f64> = lp
                .iter()
                .map(|&x| {
                    let v = x / self.cfg.temp;
                    if self.cfg.floor > 0.0 && !(x >= lmax + self.cfg.floor.ln()) {
                        f64::NEG_INFINITY
                    } else {
                        v
                    }
                })
                .collect();
            let zmax = z.iter().copied().fold(f64::NEG_INFINITY, f64::max);
            let mut pr: Vec<f64> = z.iter().map(|&x| (x - zmax).exp()).collect();
            let mut s = 0.0;
            for &q in &pr {
                s += q;
            }
            for q in pr.iter_mut() {
                *q /= s;
            }
            let r = self.rng.random();
            let mut acc = 0.0;
            for (j, &q) in pr.iter().enumerate() {
                acc += q;
                if r <= acc {
                    if j == top {
                        self.agree[0] += 1;
                    }
                    return actions[j].clone();
                }
            }
        }
        let j = argmax(&lp);
        if j == top {
            self.agree[0] += 1;
        }
        actions[j].clone()
    }
}

/// np.argmax: the first largest
pub fn argmax(v: &[f64]) -> usize {
    let mut best = 0;
    for i in 1..v.len() {
        if v[i] > v[best] {
            best = i;
        }
    }
    best
}

/// ai.human_logp(pol, NET, g, p, acts, gains): log P_human over acts, normalised over acts. The v2 model scores
/// every legal non-ink move (its move features compare each move with all the others), then keeps acts.
pub fn human_logp(gr: &Greedy, g: &Game, p: u8, acts: &[Action], gains: Option<&[f64]>) -> Vec<f64> {
    let net = nets::human_net();
    let mut full: Vec<Action> =
        if g.active == p { g.legal_actions().into_iter().filter(|a| !matches!(a, Action::Ink(_))).collect() } else { vec![] };
    if full.is_empty() || acts.iter().any(|a| !full.contains(a)) {
        full = acts.to_vec();
    }
    let pos: Vec<usize> = acts.iter().map(|a| full.iter().position(|b| b == a).unwrap()).collect();
    let gs: Option<Vec<f64>> = if net.no_gain {
        None
    } else {
        let mut base: Option<f64> = None;
        let mut out = vec![];
        for (j, a) in full.iter().enumerate() {
            let given = gains.and_then(|gv| pos.iter().position(|&x| x == j).map(|k| gv[k]));
            let v = match given {
                Some(v) => v,
                None => {
                    if matches!(a, Action::End) {
                        0.0
                    } else {
                        let b = *base.get_or_insert_with(|| evaluate(g, p));
                        gr.score_action(g, p, a) - b
                    }
                }
            };
            out.push(v);
        }
        Some(out)
    };
    let z = net.scores(g, p, &full, gs.as_deref());
    let mut z: Vec<f64> = pos.iter().map(|&j| z[j]).collect();
    let m = z.iter().copied().fold(f64::NEG_INFINITY, f64::max);
    for x in z.iter_mut() {
        *x -= m;
    }
    let mut s = 0.0;
    for &x in &z {
        s += x.exp();
    }
    let ls = s.ln();
    z.iter().map(|x| x - ls).collect()
}

impl Policy for HumanPolicy {
    fn mulligan(&mut self, g: &Game, p: u8, hand: &[Uid]) -> Vec<Uid> {
        let temp = self.cfg.mull_human.expect("bot without mull_human");
        let back = mulligan::human_mulligan(g, p, hand, &mut self.rng, temp);
        match self.cfg.mull_style {
            Some(st) => super::matchup::adjust(g, p, hand, back, st),
            None => back,
        }
    }
    fn choose_action(&mut self, g: &Game, p: u8, actions: &[Action]) -> usize {
        let a = self.choose_action_py(g, p, actions);
        self.note_move(g, &a);
        actions.iter().position(|b| *b == a).expect("bot picked an illegal action")
    }
    fn choose(&mut self, g: &Game, p: u8, kind: &'static str, options: &[Choice], info: &AskInfo) -> Option<usize> {
        if let Some(n) = self.deck_note(g, p) {
            if let Some(j) = super::notes::prefer(n, g, p, kind, options) {
                return Some(j);
            }
        }
        if self.cfg.combo != 0.0 && (!self.cfg.combo_gate || vs_fast(g, p)) && kind.starts_with("discard") && kind != "discard_from_opponent" {
            // keep the combo pieces: pick among the other cards when there are any
            let keep: Vec<usize> = (0..options.len())
                .filter(|&j| !matches!(options[j], Choice::Card(u) if g.c(u).owner == p && is_piece(g, u)))
                .collect();
            if !keep.is_empty() && keep.len() < options.len() {
                let sub: Vec<Choice> = keep.iter().map(|&j| options[j].clone()).collect();
                return self.gr.choose(g, p, kind, &sub, info).map(|k| keep[k]);
            }
        }
        self.gr.choose(g, p, kind, options, info)
    }
}

pub const MMS: &str = "10-97";
pub const WITHER: &str = "13-101";

fn is_piece(g: &Game, u: Uid) -> bool {
    let id = g.c(u).d.id;
    id == MMS || id == WITHER
}

/// Opposing characters that 1 + 2 damage would banish, and opposing characters already damaged.
fn combo_targets(g: &Game, p: u8) -> (usize, usize) {
    let op = g.chars(1 - p);
    let kill = op.iter().filter(|&&u| ab::willpower(g, u) - g.c(u).damage <= 3).count();
    let dmg = op.iter().filter(|&&u| g.c(u).damage > 0).count();
    (kill, dmg)
}

/// The combo plan's nudge for one move. Malicious when To Wither a Flower is in hand and can still be cast this turn
/// (ink left, or a ready singer of cost 4+ not used for Malicious) and it would banish 2+ characters: +w; Malicious
/// without that: -w/2 (hold it). To Wither a Flower on 2+ damaged characters: +w; on none: -w/2.
/// The opponent's shown colours look like an aggro deck (lorcana/matchup.py profile: fast share >= 0.5).
fn vs_fast(g: &Game, p: u8) -> bool {
    super::matchup::opp_colors(g, p).and_then(super::matchup::profile).map_or(false, |pr| pr.fast >= 0.5)
}

fn combo_logit(g: &Game, p: u8, a: &Action, w: f64, gate: bool) -> f64 {
    if gate {
        if g.pl(p).turns_taken < 5 {
            return 0.0;
        }
        let fast = vs_fast(g, p);
        let (kill, _) = combo_targets(g, p);
        if !fast && kill < 3 && !matches!(a, Action::Play(u) | Action::Sing(u, _) if g.c(*u).d.id == WITHER) {
            return 0.0;
        }
    }
    let (song, singers): (Uid, &[Uid]) = match a {
        Action::Play(u) => (*u, &[]),
        Action::Sing(u, s) => (*u, s.as_slice()),
        _ => return 0.0,
    };
    let id = g.c(song).d.id;
    if id == MMS {
        let wither = g.pl(p).hand.iter().any(|&u| g.c(u).d.id == WITHER);
        let ink_left = g.ink_available(p) - if matches!(a, Action::Play(_)) { g.c(song).d.cost } else { 0 };
        let singer_left = g
            .chars(p)
            .into_iter()
            .any(|u| !singers.contains(&u) && !g.c(u).exerted && g.is_dry(u) && ab::singer_value(g, u) >= 4);
        let (kill, _) = combo_targets(g, p);
        if wither && (ink_left >= 4 || singer_left) && kill >= 2 {
            return w;
        }
        return -0.5 * w;
    }
    if id == WITHER {
        let (_, dmg) = combo_targets(g, p);
        return if dmg >= 2 { w } else if dmg == 0 { -0.5 * w } else { 0.0 };
    }
    0.0
}

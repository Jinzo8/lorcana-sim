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
    /// v6 (rust/data/policy_v6.json): v5 fine-tuned with the overlay's watched games (results/human-v6)
    V6,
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
    /// weight of the six fundamentals (lorcana/fundamentals.py): MOOO, and CODY and MATT since 2026-12-10
    pub fund: f64,
    /// the human move model
    pub net: Net,
    /// blend with the human move model v6 (results/human-v6): the bot's model score becomes
    /// (1 - human_mix) x log P_net + human_mix x log P_v6. 0 = the bot's own model only, 1 = v6 only.
    pub human_mix: f64,
    /// Circle of Life combo plan (Malicious, Mean, and Scary then To Wither a Flower the same turn): logit weight,
    /// 0 = off. Also keeps both cards out of the inkwell and the discard. Rust only (bot "mooo-mmsw").
    pub combo: f64,
    /// KRISTON's start-of-turn principles assessment (bot/principles.rs): logit per lore of its bonus; 0 = off
    pub principles: f64,
    /// value-model nudge: weight on the change in the value model's win logit (src/value) after the move, judged
    /// on a copy with the hidden cards redealt; 0 = off
    pub value: f64,
    /// false: ignore the human move model and every nudge on top of it; the move is picked from the value nudge
    /// alone (`value` x the value model's change in win logit), at the bot's temperature
    pub policy: bool,
    /// Emerald/Ruby Leviathan plan (Retro Evolution Device on Olaf -> The Leviathan wipe): logit weight, 0 = off.
    /// Also keeps Retro Evolution Device and Olaf out of the inkwell. Rust only (bot names ending "-er").
    pub er_plan: f64,
    /// Emerald/Ruby: dig for the missing combo piece (draw/loot cards while The Leviathan isn't in hand or no
    /// Olaf is in play or hand): logit weight, 0 = off. Bot names ending "-erx" / "-erd".
    pub er_dig: f64,
    /// the Emerald/Ruby combo line as a plan over turns (bot/erline.rs). On for every bot since 2026-12-10 (Hayden):
    /// it only acts on Olaf, Retro Evolution Device and The Leviathan in our own hand and play. 0 = off ("<bot>-noerl")
    pub er_line: f64,
    /// Emerald/Ruby: early board (cheap characters on our first 5 turns, challenges on exerted questers then):
    /// logit weight, 0 = off. Bot names ending "-erx" / "-erb".
    pub er_block: f64,
    /// plan-level search (bot/plan.rs): the goal this bot follows, nudging its moves by `goal_w` x the goal's
    /// logits; Goal::None = off. Set by the search on its own side of the rollouts.
    pub goal: super::plan::Goal,
    pub goal_w: f64,
    /// gate the combo plan: only from own turn 5, and only against fast colours (matchup profile fast >= 0.5) or
    /// when the sweep would banish 3+ characters; pieces are protected from ink and discard only against fast colours
    pub combo_gate: bool,
    /// apply the deck notes (bot/notes.rs) when the bot's own deck matches one. Off here so bot_config stays the
    /// Python bots move for move; the roster (bot/roster.rs) turns it on for every bot ("-notes" turns it off).
    pub notes: bool,
    /// lore race nudge (bot/race.rs `race_bonus`): logit per lore; quest harder when the race clock says we get to
    /// 20 first, hit their questers when it says they do; 0 = off. Rust only (bot names ending "-race").
    pub race: f64,
    /// deep principles (bot/deep.rs): a weight per piece, all 0 = off. Rust only (bot names with "-deep").
    pub deep: super::deep::DeepCfg,
    /// look for a winning line this turn with any moves (race::find_lethal), not only quests, before anything
    /// else. Rust only (bot names ending "-race" / "-lethal").
    pub lethal: bool,
    /// ink the only card we could play when the hand also holds a card we can't reach yet (an uninkable or
    /// costlier card above our ink): without it a small hand can sit on 2-3 ink for the rest of the game.
    /// On by default; bot names ending "-noreach" (or `+cfg:ink_reach=false`) turn it off
    pub ink_reach: bool,
    /// deck-out guard (eval::deck_short): weight per card the deck is short of one draw per turn left plus a margin,
    /// so optional draws and self-mill stop when the deck runs low. Spectated games 2026-12-11. Off here (the
    /// -v4 bots stay the Python bots); the roster turns it on at eval::DECK_OUT for the others, and bot names with "-nodeckout" (or `+cfg:deck_out=0`) turn it off, for their rollouts too
    pub deck_out: f64,
    /// move first (sanity::move_first): before a quest or challenge with a character, or before ending the turn,
    /// move into one of our locations whose "moves here" trigger pays now (Merlin's Shop and Smithy). Spectated
    /// games 2026-12-11. On in the roster except for the -v4 bots; "-nomovefirst" (or `+cfg:move_first=false`) turns it off
    pub move_first: bool,
    /// don't ink a song a ready character could sing for free right now, when another card can be inked. With real
    /// hands (150 replays, results/spectate-2026-12-11b) the bot inked 38 such songs to the human's 13.
    /// Opt-in ("+cfg:sing_keep=true")
    pub sing_keep: bool,
    /// sing a free song that draws (Strike a Good Match, Akood et Emuti) before inking, so the ink choice sees the
    /// new cards; the cheapest singers sing. Humans sang 11 of 22 Strike a Good Match with a singer ready, the bot 2
    /// and inked 9. Ladder +1.9 +- 1.8 over 324 paired games (+10 on control). On in the roster except for the -v4
    /// bots; "-nosingdraw" (or `+cfg:sing_draw=false`) turns it off
    pub sing_draw: bool,
    /// learned mulligan (bot/mullmodel.rs): 1 = score every keep by the hand model's expected win chance, for the
    /// decks it knows (others keep the human mulligan); 0 = off
    pub mull_model: f64,
    /// song-engine keep bonus in the ink choice (greedy.rs `song_keep`), in keep-value points; 0 = off.
    /// Rust only, opt-in ("+cfg:song_keep=2").
    pub song_keep: f64,
    /// draw keep bonus in the ink choice (greedy.rs `draw_keep`: actions and songs that draw or add a card to the
    /// hand), in keep-value points; 0 = off. Rust only, opt-in ("+cfg:draw_keep=2").
    pub draw_keep: f64,
    /// move-logit bonus for playing a card that draws or puts cards into your hand (greedy.rs `draw_play`: 1 for
    /// such an action or song, 0.5 for a character or item that does it when played); 0 = off. Rust only.
    pub draw_play: f64,
    /// hand-aware human ink model (bot/handink.rs) in the ink choice, in keep-value points per logit (the card-only
    /// model it replaces weighs 8); 0 = off. Rust only, opt-in ("+cfg:hand_ink=8").
    pub hand_ink: f64,
    /// with hand_ink: the weight of the hand-written keep value (greedy.rs KeepValues::base); 0 = the human model
    /// alone. Default 1.
    pub hand_ink_base: f64,
    /// with hand_ink: scale of the model's pair terms (1 = as fit; 0 = no hand context, for the ablation)
    pub hand_ink_pair: f64,
    /// hand-aware human mulligan model (bot/handink.rs keep_logits); 0 = off. Rust only, opt-in. With the learned
    /// mulligan (mull_model) on a deck it knows: the weight, in win chance per nat of mean log-likelihood, of the
    /// human model in the score of each keep ("+cfg:hand_mull=0.05"). Otherwise any non-zero value keeps exactly
    /// the cards the human model keeps more often than not.
    pub hand_mull: f64,
    /// the learned mulligan (mull_model) on a deck it doesn't know exactly: use the model of the closest known list
    /// if they share at least this many cards; 0 = exact lists only (the default). Rust only, opt-in
    /// ("+cfg:mull_near=45"; the overlay uses 45).
    pub mull_near: usize,
    /// recursion keep value in the ink choice (greedy.rs `recur_keep`: what a "return from your discard" card
    /// could bring back), as a multiple; 0 = off. Rust only, opt-in ("+cfg:recur=1").
    pub recur: f64,
    /// sweeper-pair keep value in the ink and discard choices (greedy.rs `sweep_keep`: Malicious, Mean, and Scary
    /// and To Wither a Flower in a deck that holds both, more with opposing characters the pair would banish), in
    /// keep-value points; 0 = off. Rust only, opt-in ("+cfg:sweep_keep=3").
    pub sweep_keep: f64,
    /// discount-fuel keep value in the ink choice (greedy.rs `fuel_keep`: actions costing 3 or less while a
    /// character that gets cheaper per action in the discard is still to come), in keep-value points; 0 = off.
    /// Rust only, opt-in ("+cfg:fuel_keep=1").
    pub fuel_keep: f64,
    /// mulligan: keep a cheap sweeper ("each opposing", cost <= 4) unless the opponent is shown as slow
    /// (mullmodel.rs `sweep_bonus`), +0.1 x W win chance; 0 = off. Rust only, opt-in ("+cfg:mull_sweep=1").
    pub mull_sweep: f64,
    /// the same sweeper keep at weight 1, but only when our deck holds both halves of the opening combo
    /// (mullmodel.rs `deck_has_combo`: Malicious and To Wither a Flower, read from card text); `mull_sweep` above wins
    /// when non-zero. On for roster bots (Hayden, 2026-12-11: "any deck that has both of the cards").
    pub mull_sweep_col: bool,
    /// DEVEN (lorcana/bots.py "deven", roadmap step 7): weight of a character's ability value (bot/irtags.rs, from
    /// its IR tags) in its board value, Python W["c_abil"]; 0 = off. "+cfg:c_abil=0.25"
    pub c_abil: f64,
    /// DEVEN: weight of the IR tag keep value (removal / draw / cheat cards) in the ink choice, W["tag_keep"]; 0 = off
    pub tag_keep: f64,
    /// DEVEN (roadmap step 8): GreedyPolicy feature "search_targets", effect targets picked by replaying the effect
    pub search_targets: bool,
    /// DEVEN: GreedyPolicy feature "may_rollout", "you may" effects tried both ways inside look-ahead copies
    pub may_rollout: bool,
    /// HUMAN (Hayden, 2026-12-11): play only what was learned from people. The v5 human move model's top move with
    /// no hand-written lean and no Support plan or challenge-first reordering (see also `ink_human`). The roster also leaves
    /// the deck notes, deep principles and turn planner off for it. The hard rules and the pruning of moves that
    /// can't help stay on as guards. Rust only.
    pub pure: bool,
    /// pick the ink card by the hand-aware human ink model alone (`human_ink_pick`; with hand_ink = -1 the older
    /// card-only model) instead of GreedyPolicy's keep values. On for HUMAN; "+cfg:ink_human=0" gives HUMAN the
    /// greedy ink choice. Rust only.
    pub ink_human: bool,
}

impl BotConfig {
    /// Sets one numeric or on/off field by name (the roster's "+cfg:key=value" switch, bot/roster.rs), so a
    /// variant of a bot can be named on a command line or in a ladder entry (bin/ladder.rs) without a new roster
    /// name. A new feature flag on BotConfig needs one line here to be reachable that way.
    pub fn set(&mut self, key: &str, val: &str) -> Result<(), String> {
        let num = || val.parse::<f64>().map_err(|_| format!("bot setting {key}={val}: expected a number"));
        let flag = || match val {
            "true" | "1" | "on" => Ok(true),
            "false" | "0" | "off" => Ok(false),
            _ => Err(format!("bot setting {key}={val}: expected true or false")),
        };
        match key {
            "temp" => self.temp = num()?,
            "gain" => self.gain = num()?,
            "trade" => self.trade = num()?,
            "floor" => self.floor = num()?,
            "fund" => self.fund = num()?,
            "combo" => self.combo = num()?,
            "principles" => self.principles = num()?,
            "value" => self.value = num()?,
            "er_plan" => self.er_plan = num()?,
            "er_dig" => self.er_dig = num()?,
            "er_block" => self.er_block = num()?,
            "er_line" => self.er_line = num()?,
            "goal_w" => self.goal_w = num()?,
            "race" => self.race = num()?,
            "deck_out" => self.deck_out = num()?,
            "mull_model" => self.mull_model = num()?,
            "song_keep" => self.song_keep = num()?,
            "draw_keep" => self.draw_keep = num()?,
            "draw_play" => self.draw_play = num()?,
            "hand_ink" => self.hand_ink = num()?,
            "hand_ink_base" => self.hand_ink_base = num()?,
            "hand_ink_pair" => self.hand_ink_pair = num()?,
            "hand_mull" => self.hand_mull = num()?,
            "mull_near" => self.mull_near = num()? as usize,
            "recur" => self.recur = num()?,
            "human_mix" => self.human_mix = num()?,
            "sweep_keep" => self.sweep_keep = num()?,
            "fuel_keep" => self.fuel_keep = num()?,
            "mull_sweep" => self.mull_sweep = num()?,
            "mull_sweep_col" => self.mull_sweep_col = flag()?,
            "c_abil" => self.c_abil = num()?,
            "tag_keep" => self.tag_keep = num()?,
            "search_targets" => self.search_targets = flag()?,
            "may_rollout" => self.may_rollout = flag()?,
            "guard" => self.guard = flag()?,
            "policy" => self.policy = flag()?,
            "combo_gate" => self.combo_gate = flag()?,
            "notes" => self.notes = flag()?,
            "lethal" => self.lethal = flag()?,
            "ink_reach" => self.ink_reach = flag()?,
            "move_first" => self.move_first = flag()?,
            "sing_keep" => self.sing_keep = flag()?,
            "sing_draw" => self.sing_draw = flag()?,
            "pure" => self.pure = flag()?,
            "ink_human" => self.ink_human = flag()?,
            _ => return Err(format!("unknown bot setting {key} (see BotConfig::set in bot/human.rs)")),
        }
        Ok(())
    }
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
    // HUMAN (Hayden, 2026-12-11: "play as close to a strong human as possible", from the human games and apart from
    // the other bots): the v5 human move model (not d1, which learned from MOOO+search), its top move (a strong
    // player plays their read, they don't roll for it; "+cfg:temp=1" samples like MIMIC), the human ink model for
    // the ink card and the duels.ink keep rates for the mulligan (temperature 0: keep what people mostly keep).
    // Nothing from MOOO: no style lean, gain nudge, trade term, fundamentals, recursion keep or learned mulligan.
    // "human-v4" reads the v4 model, "human-v5" v5; since 2026-12-11 HUMAN and MIMIC read v6 (results/human-v6). (No "human-d1": the d1 model only makes sense with MOOO's additions on top,
    // which it was trained around; alone it won 1.8% against MOOO.)
    if let Some(net) = match lower.as_str() {
        "human" => Some(Net::V6),
        "human-v5" => Some(Net::V5),
        "human-v4" => Some(Net::V4),
        "human-v6" => Some(Net::V6),
        _ => None,
    } {
        let mut c = bot_config_v4("cody")?;
        c.name = crate::state::intern(&lower);
        c.temp = 0.0;
        c.gain = 0.0;
        c.trade = 0.0;
        c.bias = vec![];
        c.fund = 0.0;
        c.mull_human = Some(0.0);
        c.mull_style = None;
        c.er_line = 0.0;
        c.net = net;
        c.pure = true;
        c.ink_human = true;
        // the hand-aware human mulligan (bot/handink.rs, PR 232): send back what people send back more often than not
        c.hand_mull = 1.0;
        return Some(c);
    }
    for (suffix, net) in [("-v5fast", Net::V5Fast), ("-v5", Net::V5), ("-v6", Net::V6), ("-v4", Net::V4), ("-d1", Net::D1), ("-d2", Net::D2)] {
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
        c.net = if lower == "mimic" { Net::V6 } else { Net::V5Fast };
        return Some(c);
    }
    // "cody-classic" / "matt-classic": CODY and MATT as they were before the 2026-12-10 upgrade below
    if let Some(base) = lower.strip_suffix("-classic") {
        if base == "cody" || base == "matt" {
            let mut c = bot_config_v4(base)?;
            c.name = crate::state::intern(&lower);
            c.net = Net::D1;
            return Some(c);
        }
    }
    let mut c = bot_config_v4(&lower)?;
    c.net = Net::D1;
    // half human, half search-taught (Hayden, 2026-12-11: "use v6 as default for all bots and blend the human
    // choice with the search moves"; results/human-v6): the model score is the mean of d1's and v6's log P.
    // Same strength as d1 alone (50.0% +- 1.5 over 4,000 games; with the search 51.0% +- 5.0 over 384), pure v6
    // was 48.6%. Playouts inside the search and the planner stay on d1. "+cfg:human_mix=0" is d1 alone.
    c.human_mix = 0.5;
    // CODY and MATT upgrade (Hayden, 2026-12-10: "make them better overall"; results/bots/cody-matt-upgrade.md):
    // the six fundamentals at MOOO's weight, and mulligans that keep what people mostly keep (temperature 0)
    // instead of sampling. Their styles stay: CODY's challenge lean and casual colour read, MATT's quest/develop
    // lean and racer mulligan. Under the turn planner (on by default) the move temperature does not apply.
    if c.name == "cody" || c.name == "matt" {
        c.fund = 2.0;
        c.mull_human = Some(0.0);
    }
    // the learned mulligan (bot/mullmodel.rs; Hayden's default since 2026-12-10, results/mulligan-model): +4.2 +- 1.2
    // points for MOOO over the human keep rates, 2,160 paired games. "+cfg:mull_model=0" turns it off.
    c.mull_model = 1.0;
    // recursion keep value (greedy.rs `recur_keep`; Hayden's default since 2026-12-11, results/control-human):
    // Max Goof - Rebellious Teen inked 78% -> 41%, played 12% -> 31%; paired search games flat (28 -> 29 of 128).
    // "+cfg:recur=0" turns it off.
    c.recur = 3.0;
    // cheap-sweeper mulligan (mullmodel.rs `sweep_bonus`; Hayden's default since 2026-12-11, results/control-human):
    // keep Malicious, and Wither with a damage source, double for the pair, unless the opponent is shown as slow.
    // Circle of Life vs aggro under search: +3.1 ± 5.3 (v1), +2.0 ± 4.8 (v2). On for decks holding both Malicious
    // and Wither; "+cfg:mull_sweep_col=0" turns it off, "+cfg:mull_sweep=1" turns it on for every deck.
    c.mull_sweep_col = true;
    Some(c)
}

fn bot_config_v4(name: &str) -> Option<BotConfig> {
    // "<bot>-deven": the bot with DEVEN's card-text features (lorcana/bots.py "deven": W c_abil 0.25, tag_keep 1,
    // features search_targets and may_rollout). "mooo-deven-v4" is the bot parity check's DEVEN (py_bots.py)
    if let Some(base) = name.strip_suffix("-deven") {
        let mut c = bot_config_v4(base)?;
        c.name = crate::state::intern(name);
        deven(&mut c);
        return Some(c);
    }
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
        human_mix: 0.0,
        combo: 0.0,
        principles: 0.0,
        value: 0.0,
        policy: true,
        er_plan: 0.0,
        er_dig: 0.0,
        er_line: 3.0,
        er_block: 0.0,
        goal: super::plan::Goal::None,
        goal_w: 0.0,
        combo_gate: false,
        notes: false,
        race: 0.0,
        deep: super::deep::DeepCfg::default(),
        lethal: false,
        ink_reach: true,
        deck_out: 0.0,
        move_first: false,
        sing_keep: false,
        sing_draw: false,
        mull_model: 0.0,
        song_keep: 0.0,
        draw_keep: 0.0,
        draw_play: 0.0,
        hand_ink: 0.0,
        hand_ink_base: 1.0,
        hand_ink_pair: 1.0,
        hand_mull: 0.0,
        mull_near: 0,
        recur: 0.0,
        sweep_keep: 0.0,
        fuel_keep: 0.0,
        mull_sweep: 0.0,
        mull_sweep_col: false,
        c_abil: 0.0,
        tag_keep: 0.0,
        search_targets: false,
        may_rollout: false,
        pure: false,
        ink_human: false,
    };
    match name.to_ascii_lowercase().as_str() {
        "cody" => Some(base("cody", 1.0, vec![("challenge", 2.0)], 1.0, "casual", 0.0)),
        "mooo" => Some(base("mooo", 0.0, vec![("challenge", 1.0)], 0.0, "steady", 2.0)),
        "mooo-mmsw" => Some(BotConfig { name: "mooo-mmsw", combo: 4.0, ..base("mooo", 0.0, vec![("challenge", 1.0)], 0.0, "steady", 2.0) }),
        "kriston" => Some(BotConfig { name: "kriston", principles: 1.0, ..base("mooo", 0.0, vec![("challenge", 1.0)], 0.0, "steady", 2.0) }),
        "mooo-mmsw2" => Some(BotConfig { name: "mooo-mmsw2", combo: 4.0, combo_gate: true, ..base("mooo", 0.0, vec![("challenge", 1.0)], 0.0, "steady", 2.0) }),
        "matt" => Some(base("matt", 0.5, vec![("quest", 0.25), ("play", 0.15), ("challenge", 0.5)], 0.5, "racer", 0.0)),
        _ => None,
    }
}

/// DEVEN's card-text features (lorcana/bots.py "deven"), on top of any bot: ability value in the evaluation
/// (c_abil 0.25), the IR keep value in the ink choice (tag_keep 1), and search over effect choices (search_targets,
/// may_rollout).
pub fn deven(c: &mut BotConfig) {
    c.c_abil = 0.25;
    c.tag_keep = 1.0;
    c.search_targets = true;
    c.may_rollout = true;
}

pub struct HumanPolicy {
    pub cfg: BotConfig,
    pub rng: PyRandom,
    pub gr: Greedy,
    /// [moves that were the human model's top pick, moves chosen among 2+ options]
    pub agree: [u64; 2],
    /// what this player has done so far this turn (the v5 model reads it)
    pub ctx: RefCell<CtxTracker>,
    /// the principles assessment of this turn (computed at our first decision of the turn)
    pub assess: RefCell<Option<super::principles::Assessment>>,
    /// the deck note for this bot's deck, once looked up
    note: std::cell::OnceCell<Option<&'static super::notes::DeckNote>>,
}

impl HumanPolicy {
    /// Python: HumanPolicy(seed) with random.Random(seed) for an int seed
    pub fn new(cfg: BotConfig, seed: u64) -> Self {
        let gr = Greedy {
            feat: super::greedy::Feat { search_targets: cfg.search_targets, may_rollout: cfg.may_rollout },
            w: super::irtags::AbilW { c_abil: cfg.c_abil, tag_keep: cfg.tag_keep },
            ..Greedy::default()
        };
        HumanPolicy { cfg, rng: PyRandom::new(seed), gr, agree: [0, 0], ctx: RefCell::new(CtxTracker::default()), assess: RefCell::new(None), note: Default::default() }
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
            Net::V5 | Net::V5Fast | Net::D1 | Net::D2 | Net::V6 => {
                let ctx = self.ctx.borrow_mut().get(g);
                let net = match self.cfg.net {
                    Net::V5 => v5::policy_net(),
                    Net::D1 => v5::policy_net_d1(),
                    Net::D2 => v5::policy_net_d2(),
                    Net::V6 => v5::policy_net_v6(),
                    _ => v5::policy_net_fast(),
                };
                let lp = v5::logp_with(net, &self.gr, g, p, acts, &ctx, gains);
                let w = self.cfg.human_mix;
                if w > 0.0 && self.cfg.net != Net::V6 {
                    let h = v5::logp_with(v5::policy_net_v6(), &self.gr, g, p, acts, &ctx, gains);
                    lp.iter().zip(&h).map(|(a, b)| (1.0 - w) * a + w * b).collect()
                } else {
                    lp
                }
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
        super::deep::set_engine_w(self.cfg.deep.engine);
        super::eval::set_deck_w(self.cfg.deck_out);
        let actions = if actions.len() > 1 { sanity::prune(g, p, actions, !self.gr.simulating) } else { actions.to_vec() };
        // GreedyPolicy.choose_action: _with_w around _choose_action only (not the pruning or the checks after it)
        let w = self.gr.w;
        let mut a = super::irtags::with_w(w, || self.choose_action_inner(g, p, &actions));
        if !self.gr.simulating && actions.len() > 1 && !self.cfg.pure {
            if let Some(b) = self.gr.follow_support_plan(g, p, &actions) {
                a = b;
            }
            if let Some(b) = sanity::challenge_first(g, p, &a, &actions) {
                a = b;
            }
            if self.cfg.move_first {
                if let Some(b) = sanity::move_first(g, p, &a, &actions) {
                    a = b;
                }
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
    pub fn ink_step(&mut self, g: &Game, p: u8, inks: Vec<Action>, actions: &[Action]) -> Result<Action, Vec<Action>> {
        // the sweeper-pair keep value also counts in a deck note's own inking (notes.rs leviathan_keep)
        super::greedy::set_sweep_keep_w(self.cfg.sweep_keep);
        super::greedy::set_fuel_keep_w(self.cfg.fuel_keep);
        let r = self.ink_step_inner(g, p, inks, actions);
        super::greedy::set_sweep_keep_w(0.0);
        super::greedy::set_fuel_keep_w(0.0);
        r
    }

    fn ink_step_inner(&mut self, g: &Game, p: u8, mut inks: Vec<Action>, actions: &[Action]) -> Result<Action, Vec<Action>> {
        super::deep::set_engine_w(self.cfg.deep.engine);
        super::eval::set_deck_w(self.cfg.deck_out);
        let rest: Vec<Action> = actions.iter().filter(|a| !matches!(a, Action::Ink(_))).cloned().collect();
        if self.cfg.er_line != 0.0 {
            match super::erline::ink(g, p, actions) {
                Some(Some(a)) => return Ok(a),
                Some(None) if !rest.is_empty() => return Err(rest),
                _ => {}
            }
        }
        // a deck note with its own inking (notes.rs ink_plan) decides in place of everything below
        if !rest.is_empty() {
            if let Some(plan) = self.deck_note(g, p).and_then(|n| super::notes::ink_plan(n, g, p, &inks)) {
                return match plan {
                    Some(a) => Ok(a),
                    None => Err(rest),
                };
            }
        }
        if self.cfg.sing_draw {
            // a free song that draws goes before the ink drop
            let sings: Vec<&Action> = rest
                .iter()
                .filter(|a| matches!(a, Action::Sing(u, _) if super::greedy::draw_keep(g, *u) > 0.0))
                .collect();
            let cost = |a: &Action| match a {
                Action::Sing(_, s) => s.iter().map(|&x| (ab::lore_value(g, x) * 10 + g.c(x).d.cost) as i64).sum::<i64>(),
                _ => 0,
            };
            if let Some(a) = sings.into_iter().min_by_key(|a| cost(a)) {
                return Err(vec![a.clone()]);
            }
        }
        if self.gr.ink_stop(g, p) && !rest.is_empty() {
            return Err(rest);
        }
        self.ink_step_forced(g, p, inks, actions)
    }

    /// ink_step without the "stop inking" checks (GreedyPolicy.choose_ink(force=True)): the card it would ink, or
    /// Err when inking would cost the only card it can play.
    pub fn ink_step_forced(&mut self, g: &Game, p: u8, mut inks: Vec<Action>, actions: &[Action]) -> Result<Action, Vec<Action>> {
        let rest: Vec<Action> = actions.iter().filter(|a| !matches!(a, Action::Ink(_))).cloned().collect();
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
        let mut keep: Vec<Action> = inks.iter().filter(|a| !only_play(nets::act_card(a).unwrap())).cloned().collect();
        if keep.is_empty() && self.cfg.ink_reach {
            let well = g.pl(p).inkwell.len() as i32;
            if hand.iter().any(|&v| g.c(v).d.cost > well + 1) {
                keep = inks.clone();
            }
        }
        if keep.is_empty() {
            if !rest.is_empty() {
                return Err(rest);
            }
        } else if keep.len() < inks.len() {
            inks = keep;
        }
        if self.cfg.sing_keep {
            let singable = |u: Uid| actions.iter().any(|a| matches!(a, Action::Sing(v, _) if *v == u));
            let other: Vec<Action> = inks.iter().filter(|a| !singable(nets::act_card(a).unwrap())).cloned().collect();
            if !other.is_empty() {
                inks = other;
            }
        }
        if self.cfg.er_plan != 0.0 {
            let other: Vec<Action> = inks.iter().filter(|a| !is_er_piece(g, nets::act_card(a).unwrap())).cloned().collect();
            if !other.is_empty() {
                inks = other;
            }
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
        if self.cfg.deep.par != 0.0 {
            inks = super::deep::filter_inks(g, p, inks, &self.cfg.deep);
        }
        if self.cfg.ink_human {
            super::handink::set_pair_w(self.cfg.hand_ink_pair);
            let i = human_ink_pick(g, p, &inks, self.cfg.hand_ink == -1.0);
            super::handink::set_pair_w(1.0);
            return Ok(inks[i].clone());
        }
        super::greedy::set_song_keep_w(self.cfg.song_keep);
        super::greedy::set_recur_w(self.cfg.recur);
        super::greedy::set_sweep_keep_w(self.cfg.sweep_keep);
        super::greedy::set_draw_keep_w(self.cfg.draw_keep);
        super::handink::set_cfg(self.cfg.hand_ink, self.cfg.hand_ink_base);
        super::handink::set_pair_w(self.cfg.hand_ink_pair);
        let i = self.gr.ink_pick(g, p, &inks);
        super::greedy::set_draw_keep_w(0.0);
        super::greedy::set_song_keep_w(0.0);
        super::greedy::set_recur_w(0.0);
        super::greedy::set_sweep_keep_w(0.0);
        super::handink::set_cfg(0.0, 1.0);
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
        super::deep::set_engine_w(self.cfg.deep.engine);
        super::eval::set_deck_w(self.cfg.deck_out);
        if !self.cfg.policy {
            let w = if self.cfg.value != 0.0 { self.cfg.value } else { 1.0 };
            let lp: Vec<f64> = value_nudge(g, p, actions).into_iter().map(|x| w * x).collect();
            let top = argmax(&lp);
            return (lp, top);
        }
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
        if self.cfg.draw_play != 0.0 {
            for (i, a) in actions.iter().enumerate() {
                if let Action::Play(u) | Action::Shift(u, ..) | Action::Sing(u, _) = a {
                    lp[i] += self.cfg.draw_play * super::greedy::draw_play(g, *u);
                }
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
        if self.cfg.er_plan != 0.0 {
            let ctx = ErCtx::new(g, p);
            for (i, a) in actions.iter().enumerate() {
                lp[i] += er_logit(g, p, a, &ctx, self.cfg.er_plan);
            }
        }
        if self.cfg.er_dig != 0.0 || self.cfg.er_block != 0.0 {
            for (i, a) in actions.iter().enumerate() {
                lp[i] += er_extra_logit(g, p, a, self.cfg.er_dig, self.cfg.er_block);
            }
        }
        if self.cfg.goal != super::plan::Goal::None && self.cfg.goal_w != 0.0 {
            let v = super::plan::logits(g, p, actions, self.cfg.goal, self.cfg.goal_w);
            for i in 0..lp.len() {
                lp[i] += v[i];
            }
        }
        if self.cfg.principles != 0.0 && !self.gr.simulating {
            let mut cur = self.assess.borrow_mut();
            if !matches!(&*cur, Some(a) if a.p == p && a.turn == g.turn) {
                *cur = Some(super::principles::Assessment::new(g, p));
            }
            let ass = cur.as_ref().unwrap();
            for (i, a) in actions.iter().enumerate() {
                lp[i] += self.cfg.principles * super::principles::bonus(g, p, a, ass, actions);
            }
        }
        if self.cfg.value != 0.0 && !self.gr.simulating {
            let v = value_nudge(g, p, actions);
            for i in 0..lp.len() {
                lp[i] += self.cfg.value * v[i];
            }
        }
        if self.cfg.race != 0.0 && !self.gr.simulating {
            let r = super::race::clock(g, p);
            let v = super::race::race_bonus(g, p, actions, &r);
            for i in 0..lp.len() {
                lp[i] += self.cfg.race * v[i];
            }
        }
        if self.cfg.deep.any() && !self.gr.simulating {
            let v = super::deep::logits(g, p, actions, &self.cfg.deep);
            let before = argmax(&lp);
            for i in 0..lp.len() {
                lp[i] += v[i];
            }
            super::deep::count(argmax(&lp) != before);
        }
        (lp, top)
    }

    /// The Leviathan plan's combo turn (bot/leviathan.rs): the first step of a board-wipe line, if there is one.
    pub fn er_combo(&mut self, g: &Game, p: u8, actions: &[Action]) -> Option<Action> {
        if self.cfg.er_plan == 0.0 || self.gr.simulating || actions.len() < 2 {
            return None;
        }
        let seed = self.rng.getrandbits(32);
        super::leviathan::combo_turn(g, p, actions, seed)
    }

    /// HumanPolicy._pick
    fn pick(&mut self, g: &Game, p: u8, actions: &[Action]) -> Action {
        if self.cfg.lethal && !self.gr.simulating {
            if let Some(a) = super::race::lethal_move(g, p, actions, &super::race::LethalCfg::default()) {
                return a;
            }
        }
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
        let kept;
        let actions = if self.cfg.er_line != 0.0 {
            kept = super::erline::keep_moves(g, p, actions.to_vec());
            if kept.len() == 1 {
                return kept[0].clone();
            }
            &kept[..]
        } else {
            actions
        };
        if let Some(a) = self.er_combo(g, p, actions) {
            return a;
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

/// The card people would ink (HUMAN): the highest score of the hand-aware human ink model (bot/handink.rs, fit on
/// 39k ink decisions from the replays with the full hand: a per-card preference, position terms and a term for
/// every other card in hand), as an index into `inks`. `old` = the card-only model (lorcana/data/human_ink.json).
pub fn human_ink_pick(g: &Game, p: u8, inks: &[Action], old: bool) -> usize {
    let hand = &g.pl(p).hand;
    let ink_now = g.pl(p).inkwell.len() as i32;
    let sc: Vec<f64> = inks
        .iter()
        .map(|a| {
            let u = nets::act_card(a).unwrap();
            if old {
                let dd = &g.c(u).d;
                let copies = hand.iter().filter(|&&h| g.c(h).d.id == dd.id).count() as i32;
                nets::ink_score(dd.id, dd.cost, copies, ink_now)
            } else {
                super::handink::score(g, u, hand, ink_now)
            }
        })
        .collect();
    argmax(&sc)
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
    fn typed_decisions(&self) -> bool {
        true
    }
    fn mulligan(&mut self, g: &Game, p: u8, hand: &[Uid]) -> Vec<Uid> {
        let sw = if self.cfg.mull_sweep != 0.0 {
            self.cfg.mull_sweep
        } else if self.cfg.mull_sweep_col && super::mullmodel::deck_has_combo(g, p) {
            1.0
        } else {
            0.0
        };
        if self.cfg.mull_model != 0.0 {
            let seed = hand.iter().fold(g.first as u64 * 1_000_003 + p as u64, |a, &u| a.wrapping_mul(31).wrapping_add(u as u64 + 7));
            let hw = self.cfg.hand_mull;
            let picked = if hw != 0.0 || sw != 0.0 {
                let logits = if hw != 0.0 { Some(super::handink::keep_logits(g, hand, g.first == p)) } else { None };
                let bonus = |kept: &[bool]| {
                    logits.as_ref().map_or(0.0, |l| hw * super::handink::keep_loglik(l, kept))
                        + super::mullmodel::sweep_bonus(g, p, hand, kept, sw)
                };
                super::mullmodel::choose_with(g, p, hand, seed, Some(&bonus), self.cfg.mull_near)
            } else {
                super::mullmodel::choose(g, p, hand, seed, self.cfg.mull_near)
            };
            if let Some(back) = picked {
                return match self.deck_note(g, p) {
                    Some(n) => super::notes::plan_mulligan(n, g, hand, back),
                    None => back,
                };
            }
        }
        if self.cfg.hand_mull != 0.0 {
            let back = super::handink::human_back(g, hand, g.first == p);
            let back = super::mullmodel::sweep_keep(g, p, hand, back, sw);
            return match self.deck_note(g, p) {
                Some(n) => super::notes::plan_mulligan(n, g, hand, back),
                None => back,
            };
        }
        let temp = self.cfg.mull_human.expect("bot without mull_human");
        let back = mulligan::human_mulligan(g, p, hand, &mut self.rng, temp);
        let back = match self.cfg.mull_style {
            Some(st) => super::matchup::adjust(g, p, hand, back, st),
            None => back,
        };
        let back = super::mullmodel::sweep_keep(g, p, hand, back, sw);
        match self.deck_note(g, p) {
            Some(n) => super::notes::plan_mulligan(n, g, hand, back),
            None => back,
        }
    }
    fn choose_action(&mut self, g: &Game, p: u8, actions: &[Action]) -> usize {
        let a = self.choose_action_py(g, p, actions);
        self.note_move(g, &a);
        actions.iter().position(|b| *b == a).expect("bot picked an illegal action")
    }
    fn tracks_calls(&self) -> bool {
        self.gr.feat.search_targets
    }
    fn choose(&mut self, g: &Game, p: u8, kind: &'static str, options: &[Choice], info: &AskInfo) -> Option<usize> {
        // GreedyPolicy.choose runs under the policy's own weights (_with_w)
        let w = self.gr.w;
        // the sweeper-pair keep value counts in the discard choices too (greedy.rs "discard_own" reads keep values)
        super::greedy::set_sweep_keep_w(self.cfg.sweep_keep);
        let j = super::irtags::with_w(w, || self.choose_inner(g, p, kind, options, info));
        super::greedy::set_sweep_keep_w(0.0);
        j
    }
}

impl HumanPolicy {
    fn choose_inner(&mut self, g: &Game, p: u8, kind: &'static str, options: &[Choice], info: &AskInfo) -> Option<usize> {
        super::deep::set_engine_w(self.cfg.deep.engine);
        super::eval::set_deck_w(self.cfg.deck_out);
        if info.default.is_some() {
            // a hoisted choice (roadmap step 2): GreedyPolicy._hoisted answers it, before any other rule
            return self.gr.choose(g, p, kind, options, info);
        }
        if self.cfg.er_line != 0.0 {
            if let Some(j) = super::erline::choose(g, kind, options) {
                return Some(j);
            }
        }
        if let Some(n) = self.deck_note(g, p) {
            if let Some(j) = super::notes::prefer(n, g, p, kind, options) {
                return Some(j);
            }
            if let Some(j) = super::notes::plan_discard(n, g, p, kind, options) {
                return Some(j);
            }
        }
        if self.cfg.er_plan != 0.0 && kind.starts_with("discard") && kind != "discard_from_opponent" {
            // the Leviathan plan's discards (leviathan.keep_bonus / discard_bonus): keep the engine and combo
            // pieces, and among the rest throw an action first (it makes Olaf cheaper)
            let own = |j: usize| match options[j] {
                Choice::Card(u) if g.c(u).owner == p => Some(u),
                _ => None,
            };
            let rest: Vec<usize> = (0..options.len()).filter(|&j| own(j).map_or(true, |u| !is_er_keep(g, u))).collect();
            if !rest.is_empty() {
                let acts: Vec<usize> = rest
                    .iter()
                    .copied()
                    .filter(|&j| own(j).map_or(false, |u| g.c(u).d.ctype == crate::cards::CardType::Action))
                    .collect();
                let pool = if acts.is_empty() { rest } else { acts };
                if pool.len() < options.len() {
                    let sub: Vec<Choice> = pool.iter().map(|&j| options[j].clone()).collect();
                    return self.gr.choose(g, p, kind, &sub, info).map(|k| pool[k]);
                }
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

/// The value model's view of each move: logit(win chance after the move) - logit(win chance now), for p, on one
/// copy of the game with everything p can't see redealt (so the move's draws don't read the real deck). End and
/// moves that fail score 0.
pub fn value_nudge(g: &Game, p: u8, actions: &[Action]) -> Vec<f64> {
    let logit = |x: f64| {
        let x = x.clamp(1e-4, 1.0 - 1e-4);
        (x / (1.0 - x)).ln()
    };
    let seed = (g.turn as u64) * 1_000_003 + (p as u64) * 7919 + actions.len() as u64 + g.pl(p).lore as u64 * 31;
    let mut rng = PyRandom::new(seed);
    let mut seen = g.clone_with([super::greedy::quick(), super::greedy::quick()]);
    super::search::determinize(&mut seen, p, &mut rng);
    let z0 = logit(crate::value::win_prob(&seen, p));
    actions
        .iter()
        .map(|a| {
            if matches!(a, Action::End) {
                return 0.0;
            }
            let mut h = seen.clone_with([super::greedy::quick(), super::greedy::quick()]);
            match h.do_action(a) {
                Ok(_) => logit(crate::value::win_prob(&h, p)) - z0,
                Err(_) => 0.0,
            }
        })
        .collect()
}

pub const RETRO: &str = "11-100";
pub const OLAF: &str = "11-122";
pub const LEVIATHAN: &str = "12-125";
pub const PHILLIP: &str = "9-73";

/// The cards the Leviathan plan never discards while there is anything else (leviathan.keep_bonus).
fn is_er_keep(g: &Game, u: Uid) -> bool {
    matches!(g.c(u).d.id, RETRO | OLAF | LEVIATHAN | PHILLIP | RIVERA | TORN | "10-97")
}

/// The deck's draw / loot cards: Tod, Lyle, Max Goof, Strike a Good Match, Improvise, Inner Strength, Another
/// Tale to Spin, Strange Things.
const ER_DIG: &[&str] = &["13-81", "12-87", "14-89", "11-94", "9-96", "12-129", "14-96", "12-95"];

/// The two Emerald/Ruby add-ons to the Leviathan plan:
/// - dig (weight `dig`): while a combo piece is missing (The Leviathan not in hand, or no Olaf in hand or play),
///   +dig for playing a draw/loot card, +dig/2 for The Torn Corner's draw;
/// - early board (weight `block`): on our first 5 turns, +block for a character costing 3 or less while the
///   opponent has characters, and +block for challenging an exerted opposing character.
fn er_extra_logit(g: &Game, p: u8, a: &Action, dig: f64, block: f64) -> f64 {
    let pl = g.pl(p);
    let mut x = 0.0;
    if dig != 0.0 {
        let lev = pl.hand.iter().any(|&u| g.c(u).d.id == LEVIATHAN);
        let olaf = pl.hand.iter().chain(pl.play.iter()).any(|&u| g.c(u).d.id == OLAF);
        if !(lev && olaf) {
            match a {
                Action::Play(u) | Action::Sing(u, _) if ER_DIG.contains(&g.c(*u).d.id) => x += dig,
                Action::GenAbility(u, _) if g.c(*u).d.id == TORN => x += 0.5 * dig,
                _ => {}
            }
        }
    }
    if block != 0.0 && pl.turns_taken <= 5 {
        match a {
            Action::Play(u) => {
                let d = g.c(*u).d;
                if d.is_char() && d.cost <= 3 && !g.chars(1 - p).is_empty() {
                    x += block;
                }
            }
            Action::Challenge(_, t) if g.c(*t).exerted => x += block,
            _ => {}
        }
    }
    x
}

pub const RIVERA: &str = "14-132";
pub const TORN: &str = "14-133";

fn is_er_piece(g: &Game, u: Uid) -> bool {
    let id = g.c(u).d.id;
    id == RETRO || id == OLAF
}

/// What the Leviathan plan needs to know about the position, once per decision.
struct ErCtx {
    lev_in_hand: bool,
    /// a ready Retro Evolution Device of ours, and ink for its 1-ink cost
    dev_ready: bool,
    /// one of our characters in play costs 8+ (Olaf's printed cost is 9): Retro on it can play The Leviathan
    body_in_play: bool,
    /// what the wipe would banish now (eval::wipe_payoff, in char_value units)
    payoff: f64,
    discarded: i32,
}

impl ErCtx {
    fn new(g: &Game, p: u8) -> Self {
        let pl = g.pl(p);
        let lev_in_hand = pl.hand.iter().any(|&u| g.c(u).d.id == LEVIATHAN);
        let dev_ready = g.ink_available(p) >= 1
            && pl.play.iter().any(|&u| g.c(u).d.id == RETRO && !g.c(u).exerted);
        let body_in_play = g.chars(p).iter().any(|&u| g.c(u).d.cost >= 8 && g.c(u).d.id != LEVIATHAN);
        let payoff = if lev_in_hand { super::eval::wipe_payoff(g, p) } else { 0.0 };
        ErCtx { lev_in_hand, dev_ready, body_in_play, payoff, discarded: pl.discarded_turn }
    }
}

/// The Leviathan plan's nudge for one move:
/// - Retro Evolution Device's ability with an 8+ cost body in play and The Leviathan in hand: +2w when the wipe is
///   live (a card already went to our discard this turn, the banished body makes 2) and hits something; -w while
///   nothing has gone to the discard yet and an action could still be played first (play it, then fire);
/// - an action while that line is set up and nothing went to the discard yet: +w (it turns the wipe on);
/// - Olaf while The Leviathan is in hand and a Device is ready or in hand: +w (the body for the Device);
/// - Prince Phillip when the opponent has damaged characters: +w/2 (his wipe).
fn er_logit(g: &Game, p: u8, a: &Action, c: &ErCtx, w: f64) -> f64 {
    let line = c.lev_in_hand && c.dev_ready && c.body_in_play;
    match a {
        Action::GenAbility(u, _) if g.c(*u).d.id == RETRO => {
            if !(c.lev_in_hand && c.body_in_play) {
                return 0.0;
            }
            if c.discarded >= 1 {
                if c.payoff > 0.0 { 2.0 * w } else { 0.5 * w }
            } else {
                -w
            }
        }
        Action::Play(u) => {
            let d = g.c(*u).d;
            if d.ctype == crate::cards::CardType::Action && line && c.discarded == 0 && c.payoff > 0.0 {
                return w;
            }
            if d.id == OLAF && c.lev_in_hand {
                let dev = g.pl(p).play.iter().chain(g.pl(p).hand.iter()).any(|&x| g.c(x).d.id == RETRO);
                return if dev { w } else { 0.0 };
            }
            // the engine goes down early: Rivera Family Photo, then The Torn Corner (one of each)
            if (d.id == RIVERA || d.id == TORN) && !g.pl(p).play.iter().any(|&x| g.c(x).d.id == d.id) {
                return 0.5 * w;
            }
            if d.id == PHILLIP && g.chars(1 - p).iter().any(|&x| g.c(x).damage > 0) {
                return 0.5 * w;
            }
            0.0
        }
        Action::Shift(u, ..) if g.c(*u).d.id == PHILLIP => {
            if g.chars(1 - p).iter().any(|&x| g.c(x).damage > 0) { 0.5 * w } else { 0.0 }
        }
        Action::Sing(..) => {
            if line && c.discarded == 0 && c.payoff > 0.0 { w } else { 0.0 }
        }
        // "resolve the wipe, then pivot to the win": a character whose play effect is spent quests when the
        // opponent's board can't banish it this turn, or when their board is (nearly) empty
        Action::Quest(u) => {
            let lv = crate::abilities::lore_value(g, *u) as f64;
            let theirs = g.chars(1 - p).len();
            if theirs <= 1 || !super::fundamentals::threatened(g, *u, 0) { 0.5 * w * lv.min(3.0) / 3.0 + 0.25 * w } else { 0.0 }
        }
        _ => 0.0,
    }
}

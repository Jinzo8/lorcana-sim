//! Teaching the no-search bots what the search finds (AlphaZero-style policy distillation).
//!
//! `bin/distill_data` plays games with a searching bot (bot/search.rs) and records every decision the search
//! made: what the bot saw (the v5 policy model's inputs, all visible to the mover), the bot's own move scores
//! and the move the search chose. `bin/policy_train --offsets` then trains a policy model so that
//! the bot's scores with that model pick the search's move, starting from the v5 weights.
//!
//! The bot's move scores are log P_model + what the bot adds (style lean, one-step gain, trade, fundamentals,
//! deck notes). That added part is stored per move as an "offset" and held fixed in training, so the model learns
//! exactly the correction the bot needs, and a bot playing on the new model (bot names "-d1") stays the same
//! bot otherwise.
//!
//! A record holds only what the mover can see: the search ranks moves on a redealt copy of the game (`hide`)
//! and the features are read from that copy with `policy::observe`, which never reads the opponent's hidden
//! hand or either deck's order.

use std::io::{Read, Write};
use std::path::Path;

use super::data::{hash64, split_of, RawPos};
use super::policy::{gains, move_inputs, observe, Ctx};
use crate::bot::greedy::Greedy;
use crate::game::{Action, Game};

/// One searched decision.
pub struct Rec {
    pub turn: u16,
    pub dense: Vec<f32>,
    pub cards: Vec<(u8, &'static str)>,
    pub moves: Vec<super::policy::MoveIn>,
    /// the bot's move scores minus the model's log P (held fixed in training)
    pub offsets: Vec<f32>,
    /// the bot's own scores (log P + offsets)
    pub scores: Vec<f32>,
    /// the search's move, and the bot's own top move
    pub chosen: u16,
    pub top: u16,
    /// the search's mean rollout value of each move it tried
    pub q: Vec<Option<f32>>,
}

impl Rec {
    #[allow(clippy::too_many_arguments)]
    pub fn new(g: &Game, p: u8, acts: &[Action], ctx: &Ctx, scores: &[f64], model_logp: &[f64], chosen: usize, top: usize, q: Vec<Option<f32>>) -> Self {
        let obs = observe(g, p);
        let mut dense = obs.dense;
        ctx.push(&mut dense);
        let gs = gains(&Greedy::default(), g, p, acts);
        Rec {
            turn: g.turn.max(0) as u16,
            dense,
            cards: obs.cards,
            moves: move_inputs(g, p, acts, Some(&gs)),
            offsets: scores.iter().zip(model_logp).map(|(s, m)| (s - m) as f32).collect(),
            scores: scores.iter().map(|&x| x as f32).collect(),
            chosen: chosen as u16,
            top: top as u16,
            q,
        }
    }
}

/// Flag bit of a position where the search overruled the bot.
pub const F_CHANGED: u8 = 4;

/// A self-play game's records as training positions (the shard format of learn::data) and their offsets, split
/// by the game's key like the replay data.
pub fn to_raw(game_key: &str, seat: u8, recs: Vec<Rec>) -> Vec<(RawPos, Vec<f32>)> {
    let gid = hash64(game_key);
    let split = split_of(game_key);
    recs.into_iter()
        .map(|r| {
            let n = r.moves.len();
            let target: Vec<bool> = (0..n).map(|j| j == r.chosen as usize).collect();
            // the bot's own verdicts sit where the v4 model's do in replay data: its top move, the search
            // move's rank and log probability under the bot's scores at temperature 1
            let lse = {
                let m = r.scores.iter().copied().fold(f32::NEG_INFINITY, f32::max);
                m + r.scores.iter().map(|x| (x - m).exp()).sum::<f32>().ln()
            };
            let c = r.chosen as usize;
            let rank = r.scores.iter().enumerate().filter(|&(j, &x)| x > r.scores[c] || (x == r.scores[c] && j < c)).count();
            let raw = RawPos {
                gid,
                file: 0,
                seat,
                flags: if r.chosen != r.top { F_CHANGED } else { 0 },
                split,
                turn: r.turn,
                dense: r.dense,
                cards: r.cards,
                moves: r.moves,
                target,
                v4_top: r.top,
                v4_rank: rank as u16,
                v4_lp: r.scores[c] - lse,
                greedy_top: r.top,
            };
            (raw, r.offsets)
        })
        .collect()
}

/// Offsets file next to a shard: "<shard>.off", every move's offset as f32 in shard order.
pub fn offsets_path(shard: &Path) -> std::path::PathBuf {
    let mut s = shard.as_os_str().to_owned();
    s.push(".off");
    s.into()
}

pub fn write_offsets(shard: &Path, offs: &[Vec<f32>]) {
    let mut w = std::io::BufWriter::new(std::fs::File::create(offsets_path(shard)).expect("create offsets"));
    for o in offs {
        for x in o {
            w.write_all(&x.to_le_bytes()).unwrap();
        }
    }
}

pub fn read_offsets(shard: &Path) -> Option<Vec<f32>> {
    let mut b = vec![];
    std::fs::File::open(offsets_path(shard)).ok()?.read_to_end(&mut b).ok()?;
    Some(b.chunks(4).map(|c| f32::from_le_bytes(c.try_into().unwrap())).collect())
}

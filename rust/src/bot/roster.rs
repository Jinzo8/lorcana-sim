//! Which bots exist, and which of them may use the look-ahead search (bot/search.rs).
//!
//! A bot name may carry a search switch:
//!   "mooo"                         the bot as configured below (search on only if its `search` default is set)
//!   "mooo+search"                  search on with the bot's settings (or the defaults)
//!   "mooo+search:k=4,samples=8,turns=3"   search on with these settings changed
//!   "mooo-search"                  search off
//! A bot whose `allow_search` is false refuses "+search". To give a new bot the search, implement
//! `search::Searchable` for its policy (both methods have defaults) and add it to `spec` / `build`.

use super::human::{bot_config, BotConfig, HumanPolicy};
use super::search::{SearchConfig, Searching};
use crate::policy::Policy;

#[derive(Clone, Debug)]
pub struct BotSpec {
    pub name: &'static str,
    pub cfg: BotConfig,
    /// may this bot use the search at all
    pub allow_search: bool,
    /// the search settings it plays with (None: no search unless the name says "+search")
    pub search: Option<SearchConfig>,
}

/// The roster. CODY, MATT and MOOO play without search by default (they stay the Python bots, move for move), but
/// each may be given it with "+search".
pub fn spec(name: &str) -> Option<BotSpec> {
    let cfg = bot_config(name)?;
    let (allow_search, search) = match cfg.name {
        "cody" | "matt" | "mooo" => (true, None),
        _ => (false, None),
    };
    Some(BotSpec { name: cfg.name, cfg, allow_search, search })
}

/// Settings written as "k=4,samples=8,turns=3,prior=0.004,rollout=matt,learned=1" on top of `base`.
pub fn parse_search(base: SearchConfig, opts: &str) -> Result<SearchConfig, String> {
    let mut c = base;
    for kv in opts.split(',').filter(|s| !s.is_empty()) {
        let (k, v) = kv.split_once('=').ok_or_else(|| format!("search setting {kv}: expected key=value"))?;
        let bad = || format!("search setting {kv}: bad value");
        match k {
            "k" => c.top_k = v.parse().map_err(|_| bad())?,
            "samples" => c.samples = v.parse().map_err(|_| bad())?,
            "turns" => c.turns = v.parse().map_err(|_| bad())?,
            "prior" => c.prior_w = v.parse().map_err(|_| bad())?,
            "margin" => c.margin = v.parse().map_err(|_| bad())?,
            "rollout" => c.rollout = bot_config(v).ok_or_else(|| format!("rollout bot {v} unknown"))?,
            "roll_gain" => c.rollout.gain = v.parse().map_err(|_| bad())?,
            "learned" => c.learned_leaf = v == "1" || v == "true",
            _ => return Err(format!("unknown search setting {k}")),
        }
    }
    Ok(c)
}

/// The bot spec with the name's search switch applied.
pub fn resolve(name: &str) -> Result<BotSpec, String> {
    let (bot, switch) = match name.find(['+', '-']) {
        Some(i) => (&name[..i], Some(&name[i..])),
        None => (name, None),
    };
    let mut s = spec(bot).ok_or_else(|| format!("unknown bot {bot} (cody, matt, mooo)"))?;
    match switch {
        None => {}
        Some("-search") => s.search = None,
        Some(sw) if sw.starts_with("+search") => {
            if !s.allow_search {
                return Err(format!("{bot} is not allowed to use the search"));
            }
            let opts = sw["+search".len()..].trim_start_matches(':');
            s.search = Some(parse_search(s.search.clone().unwrap_or_default(), opts)?);
        }
        Some(sw) => return Err(format!("unknown bot switch {sw} (+search, -search)")),
    }
    Ok(s)
}

/// A policy for the bot name (with its search switch). `seed` seeds the bot as before; the search, if on, gets
/// its own seed derived from it, so a bot without search plays exactly as it did.
pub fn build(name: &str, seed: u64) -> Result<Box<dyn Policy>, String> {
    let s = resolve(name)?;
    let bot = HumanPolicy::new(s.cfg, seed);
    Ok(match s.search {
        None => Box::new(bot),
        Some(c) => Box::new(Searching::new(bot, c, seed.wrapping_mul(0x9E37_79B9_7F4A_7C15) >> 16)),
    })
}

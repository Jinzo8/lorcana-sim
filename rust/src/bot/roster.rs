//! The bots, and which of them may use the look-ahead search (bot/search.rs).
//!
//! A bot name may carry a search switch:
//!   "mooo"                                 the bot as listed below (search only if it has it by default)
//!   "mooo+search"                          search on, with the bot's own search settings or `default_search`
//!   "mooo+search:depth=3,sims=48"          search on, with these settings changed (any SearchConfig field)
//!   "mooo+search:{\"depth\":3}"            the same, as JSON
//!   "zach-search"                          search off (ZACH without search is MOOO)
//!   "mooo-turnplan"                         without the turn planner (bot/turnplan.rs), which every bot without search
//!                                          uses by default (not the -v4 bots); "mooo+turnplan:beam=16" changes its
//!                                          settings, "mooo+turnplan+search" keeps it on under the search
//!   "mooo-notes", "zach-notes"             without the deck notes (bot/notes.rs), which every bot here applies by
//!                                          default when its own deck matches one (bot_config alone keeps them off)
//!   "mooo+info", "cody+info"               with information first (bot/infofirst.rs); off by default: no gain
//!                                          for CODY/MATT/MOOO, a loss for the search bots (results/info-first)
//!   "zach-nofocus"                         the search without focus fire (bot/focus.rs), on by default
//!   "zach-nohand"                          the search bot without the hand-aware ink choice and mulligan
//!                                          (bot/handink.rs), on by default for search bots
//!   "zach-noreach"                         never ink the only playable card, even below an unreachable one (BotConfig
//!                                          ink_reach, on by default)
//!   "zach-nodeckout"                       without the deck-out guard in evaluate (BotConfig deck_out, on by default)
//!   "zach-nomovefirst"                     without moving into a paying location first (sanity::move_first)
//!   "zach-nosingdraw"                      without singing a free draw song before the ink drop (BotConfig sing_draw)
//!   "zach-noexpose"                        the search without the free-kill quest penalty (bot/expose.rs), on by
//!                                          default (expose=0.01)
//!   "mooo+cfg:principles=1,race=0.5"       any numeric or on/off BotConfig field set by name (BotConfig::set);
//!                                          goes last, after any search switch: "mooo+search:sims=24+cfg:fund=3"
//! A bot whose `allow_search` is false refuses "+search" (and plays without search even if it had a default).
//!
//! To give a new bot the search: implement `search::Searchable` for its policy (every method has a default),
//! add it to `spec` with `allow_search: true`, and to `make_bot`.

use serde_json::Value;

use super::human::{bot_config, BotConfig, HumanPolicy};
use super::turnplan::{TurnPlanConfig, TurnPlanPolicy};
use super::search::{SearchConfig, SearchPolicy, Searchable};
use crate::policy::Policy;

#[derive(Clone, Debug)]
pub struct BotSpec {
    pub name: &'static str,
    /// the human-style bot that plays (or, with search, gives the instincts)
    pub cfg: BotConfig,
    /// may this bot use the search at all
    pub allow_search: bool,
    /// its search settings (None: plays without search unless the name says "+search")
    pub search: Option<SearchConfig>,
    /// information first (bot/infofirst.rs): "+info" turns it on (off by default, results/info-first)
    pub info_first: bool,
    /// the turn planner's settings (bot/turnplan.rs). On by default for the plain bots; "-turnplan" turns it off, "+turnplan"
    /// turns it on (also under the search, where it is off by default)
    pub turnplan: Option<TurnPlanConfig>,
    /// keep the turn planner on under the search (CODY and MATT; the others need "+turnplan" for that)
    pub plan_under_search: bool,
}

/// ZACH's search (results/rust/zach-search.md): MOOO's instincts, 96 rollouts over the top 6 moves, 3 turns deep.
pub fn zach_search() -> SearchConfig {
    SearchConfig { depth: 3, ..SearchConfig::default() }
}

/// The 2026-12-11 rebrand (Hayden: "rebrand ZACH, CODY, MATT into the best versions of mooo+search ... split them
/// so they use different tools so they have some individuality still"): all three are MOOO's instincts under the
/// roster search (`default_search`: 36 playouts, 3 turns deep, value-model leaf, focus fire, learned mulligan, deep
/// principles), each with one tool of its own taken from the top of the ladder (results/ladder/LADDER.md):
/// - ZACH, the punisher: no quest penalty (expose=0); instead every leaf counts the free kills waiting on the board
///   (leaf_expose=0.1, bot/expose.rs), ours and theirs (ladder entry search-leafx, 1706).
/// - CODY, the fundamentalist: the six fundamentals' position score (bot/fundamentals.rs) added to every leaf at
///   0.05 per lore (+1.2 +- 7.5 vs mooo+search, ladder cody-fund; the same search as STARSCREEN, whose instincts are
///   also MOOO's). Tried and dropped: the hand guesser (guess=model, 9-19 vs mooo+search, cody-4), the turn planner
///   under the search (-7.1 +- 2.3, cody-3), duels.ink keep rates with the "steady" mulligan lean (-19 +- 19,
///   cody-5), always searching a quest plus a leaf tie-break (-3.6 +- 3.3, cody-tie).
/// - MATT, the strategist: plan-level search (bot/plan.rs) picks a goal each turn from race / stabilize / develop
///   (league entry MOOO-PLAN, top of the deck-rotation fit), plus the lore race layer (bot/race.rs): the deep lethal
///   finder, and leaves scored as won or lost when a player can quest to 20 with the board alone. The race layer
///   alone played the 2026-12-11 test move for move as mooo+search, so the plan is MATT's real tool. The "racer"
///   mulligan lean on duels.ink keep rates was tried and cost about 18 points (matt-5).
/// All three keep the learned mulligan (bot/mullmodel.rs), the roster default.
pub fn zach_punisher_search() -> SearchConfig {
    SearchConfig { expose: 0.0, leaf_expose: 0.1, ..default_search() }
}

/// CODY's search since the 2026-12-11 rebrand (see zach_punisher_search).
pub fn cody_reader_search() -> SearchConfig {
    SearchConfig { guess: "model".into(), ..default_search() }
}

/// MATT's search since the 2026-12-11 rebrand (see zach_punisher_search).
pub fn matt_strategist_search() -> SearchConfig {
    SearchConfig { plan: "race/stabilize/develop".into(), ..default_search() }
}

/// What "+search" turns on when the bot has no search settings of its own (results/rust/search-layer.md): 36
/// playouts a move, 3 turns deep, MOOO plays the rollouts at temperature 0, the value model (src/value) scores
/// the leaf (Hayden's default since 2026-12-10: 72.0% vs 70.6% with the learned model over CODY, MATT and MOOO,
/// 432 games each on the same seeds, results/value-model/README.md), and the bot's own move stands unless another beats it by 3 points of win chance. As strong as ZACH's
/// 96-playout settings in the test (70.1% vs 69.3% over CODY, MATT and MOOO) at 2.5x the speed.
pub fn default_search() -> SearchConfig {
    SearchConfig {
        sims: 36,
        depth: 3,
        roll_temp: None,
        prior: 0.004,
        margin: 0.03,
        leaf: "value".into(),
        ..SearchConfig::default()
    }
}

/// CODY's and MATT's search since 2026-12-10 (Hayden: "search ahead but only one turn"): 16 playouts a move, through
/// the opponent's reply only (depth 1), with the turn planner kept on underneath and the bot's own instincts ranking
/// the moves. About 2 core-seconds a game; "cody-search" / "matt-search" play without it, as cheap as MOOO.
/// Measured (results/bots/cody-matt-upgrade.md): CODY 55.0% vs MOOO over 800 games (49.9% without the search).
pub fn one_turn_search() -> SearchConfig {
    SearchConfig { depth: 1, sims: 16, ..default_search() }
}

/// STARSCREEN's search: the roster default with the value model as the leaf, plus the six fundamentals' position
/// score (bot/fundamentals.rs) added to the leaf's win logit at 0.05 per lore. MOOO's instincts.
pub fn starscreen_search() -> SearchConfig {
    SearchConfig { leaf: "value".into(), leaf_fund: 0.05, ..default_search() }
}

/// SEGHER's search, the control-deck specialist (Hayden, 2026-12-11; results/segher/README.md): the roster search
/// (`default_search`: 3 turns deep, value-model leaf) with turn lines on (bot/lines.rs: set-up + payoff lines as
/// extra candidates, played out whole in their rollouts, and the best line's cards kept out of the inkwell) and 96
/// rollouts a decision instead of 36. MOOO's instincts, with the hand-aware ink choice and mulligan on (see `spec`).
/// Built for Circle of Life / Emerald/Amethyst style decks.
pub fn segher_search() -> SearchConfig {
    SearchConfig { lines: true, sims: 96, ..default_search() }
}

/// The roster. MOOO plays without search by default and may be given it; ZACH is MOOO with the search on. CODY and
/// MATT search one turn ahead by default since 2026-12-10 (`one_turn_search`; "cody-search" turns it off, and
/// "cody-classic" / "matt-classic" are the bots from before that day, without search).
pub fn spec(name: &str) -> Option<BotSpec> {
    let lower = name.to_ascii_lowercase();
    // "<bot>-er": the bot with the Emerald/Ruby Leviathan plan and the Malicious + To Wither a Flower combo on
    // "<bot>-erx" / "-erd" / "-erb": the "-er" bot plus digging for the combo pieces (d), an early board (b), or both
    for (suf, dig, block) in [("-erx", 2.0, 2.0), ("-erd", 2.0, 0.0), ("-erb", 0.0, 2.0)] {
        if let Some(base) = lower.strip_suffix(suf) {
            let mut s = spec(&format!("{base}-er"))?;
            s.cfg.er_dig = dig;
            s.cfg.er_block = block;
            s.name = crate::state::intern(&lower);
            return Some(s);
        }
    }
    // "<bot>-race": the lore race layer (bot/race.rs): the deep lethal finder (and, with search, the race checks at
    // the root and leaves); "<bot>-race@W": also the race nudge at weight W (it lost points at every weight
    // tried, see race::race_bonus); "<bot>-lethal": the same as "-race"
    if let Some((base, w)) = lower.rsplit_once("-race") {
        if w.is_empty() || w.starts_with('@') {
            let mut s = spec(base)?;
            s.cfg.lethal = true;
            s.cfg.race = if w.is_empty() { 0.0 } else { w[1..].parse().ok()? };
            s.name = crate::state::intern(&lower);
            return Some(s);
        }
    }
    // "<bot>-deep": the deep principles (bot/deep.rs), every piece at weight 1; "<bot>-deep@hand;par" only those
    // pieces; "<bot>-deep@hand=2;par=0.5" those weights (pieces: hand, safe, par, role, engine)
    if let Some((base, w)) = lower.rsplit_once("-deep") {
        if w.is_empty() || w.starts_with('@') {
            let mut s = spec(base)?;
            s.cfg.deep = super::deep::DeepCfg::parse(w.strip_prefix('@').unwrap_or(""))?;
            s.name = crate::state::intern(&lower);
            return Some(s);
        }
    }
    // "<bot>-deven": the bot with DEVEN's card-text features (human::deven: ability value c_abil 0.25, IR keep value
    // tag_keep 1, search over effect targets and "you may" trials); "+cfg:c_abil=0" etc. change them
    if let Some(base) = lower.strip_suffix("-deven") {
        if bot_config(&lower).is_none() {
            let mut s = spec(base)?;
            super::human::deven(&mut s.cfg);
            s.name = crate::state::intern(&lower);
            return Some(s);
        }
    }
    if let Some(base) = lower.strip_suffix("-lethal") {
        let mut s = spec(base)?;
        s.cfg.lethal = true;
        s.name = crate::state::intern(&lower);
        return Some(s);
    }
    // "<bot>-noerl": without the Emerald/Ruby combo line (bot/erline.rs), which every bot plays by default;
    // "<bot>-erl": the old name of a bot with it on, kept so earlier commands still run
    if let Some(base) = lower.strip_suffix("-noerl") {
        let mut s = spec(base)?;
        s.cfg.er_line = 0.0;
        s.name = crate::state::intern(&lower);
        return Some(s);
    }
    if let Some(base) = lower.strip_suffix("-erl") {
        let mut s = spec(base)?;
        s.cfg.er_line = 3.0;
        s.name = crate::state::intern(&lower);
        return Some(s);
    }
    if let Some(base) = lower.strip_suffix("-er") {
        let mut s = spec(base)?;
        s.cfg.er_plan = 4.0;
        s.cfg.combo = 4.0;
        s.name = crate::state::intern(&lower);
        return Some(s);
    }
    let (bot, allow_search, search) = match lower.as_str() {
        "cody-v2" => ("cody", true, Some(one_turn_search())),
        "matt-v2" => ("matt", true, Some(one_turn_search())),
        // the 2026-12-11 rebrand (see zach_punisher_search): MOOO's instincts under the roster search, one tool each
        "zach" => ("mooo", true, Some(zach_punisher_search())),
        "cody" => ("mooo", true, Some(starscreen_search())),
        "matt" => ("mooo", true, Some(matt_strategist_search())),
        "zach-v1" => ("mooo", true, Some(zach_search())),
        "mooo" => (lower.as_str(), true, None),
        // any other bot that bot_config knows (e.g. new model versions) may search too
        other if bot_config(other).is_some() => (other, true, None),
        "segher" => ("mooo", true, Some(segher_search())),
        "starscreen" => ("mooo", true, Some(starscreen_search())),
        // DEVEN (lorcana/bots.py "deven" is Optimus + the card-text roadmap features; Rust has no Optimus): MOOO's
        // instincts under the roster search, with DEVEN's features (human::deven)
        "deven" => ("mooo-deven", true, Some(default_search())),
        _ => return None,
    };
    let mut cfg = bot_config(bot)?;
    // SEGHER: the hand-aware ink choice and mulligan (bot/human.rs hand_ink / hand_mull, PR 232) on by default
    // (Hayden, 2026-12-11; results/segher: +2.5 +- 3.1 on the control bench, and closer to what people do)
    if lower == "segher" {
        cfg.hand_ink = 16.0;
        cfg.hand_mull = 0.05;
    }
    // MATT the racer: the lore race layer (as "mooo-race"); its search turns `race` on below in `resolve`
    if lower == "matt" {
        cfg.lethal = true;
    }
    // deck notes on, except for the -v4 bots, which stay the Python bots move for move
    cfg.notes = cfg.net != super::human::Net::V4 && !cfg.pure;
    // deep principles (bot/deep.rs) on at weight 1 for the same bots (Hayden, 2026-12-10); "-nodeep" turns them
    // off, "-deep@..." sets the pieces and weights
    if cfg.net != super::human::Net::V4 && !cfg.pure {
        cfg.deep = super::deep::DeepCfg::all();
        // the deck-out guard and "move into a paying location first" (spectated games, 2026-12-11)
        cfg.deck_out = super::eval::DECK_OUT;
        cfg.move_first = true;
        // sing a free draw song before the ink drop (real-hand replays, results/spectate-2026-12-11b)
        cfg.sing_draw = true;
    }
    let name: &'static str = match lower.as_str() {
        "zach" | "zach-v1" | "cody" | "matt" | "cody-v2" | "matt-v2" | "starscreen" | "segher" | "deven" => crate::state::intern(&lower),
        _ => cfg.name,
    };
    // the turn planner on by default (Hayden, 2026-12-10; results/turnplan), except for the -v4 bots (Python-identical)
    // and the bots that search by default (the planner adds nothing under the search)
    // (HUMAN neither: it plays the human move model's own pick)
    let turnplan = (cfg.net != super::human::Net::V4 && search.is_none() && !cfg.pure).then(TurnPlanConfig::default);
    let plan_under_search = matches!(lower.as_str(), "cody-v2" | "matt-v2");
    let turnplan = if plan_under_search { Some(TurnPlanConfig::default()) } else { turnplan };
    Some(BotSpec { name, cfg, allow_search, search, turnplan, plan_under_search, info_first: false })
}

/// `opts` ("key=value,key=value" or a JSON object) applied on top of `base`.
pub fn parse_search(base: SearchConfig, opts: &str) -> Result<SearchConfig, String> {
    parse_opts(base, opts)
}

/// `opts` applied on top of `base`, for any settings struct (SearchConfig, TurnPlanConfig).
pub fn parse_opts<T: serde::Serialize + serde::de::DeserializeOwned>(base: T, opts: &str) -> Result<T, String> {
    let mut v = serde_json::to_value(&base).map_err(|e| e.to_string())?;
    let opts = opts.trim();
    let changes: serde_json::Map<String, Value> = if opts.starts_with('{') {
        serde_json::from_str(opts).map_err(|e| format!("search settings {opts}: {e}"))?
    } else {
        let mut m = serde_json::Map::new();
        for kv in opts.split(',').filter(|s| !s.is_empty()) {
            let (k, x) = kv.split_once('=').ok_or_else(|| format!("search setting {kv}: expected key=value"))?;
            let x = serde_json::from_str(x).unwrap_or_else(|_| Value::String(x.to_string()));
            m.insert(k.to_string(), x);
        }
        m
    };
    for (k, x) in changes {
        if v.get(&k).is_none() {
            return Err(format!("unknown search setting {k}"));
        }
        v[&k] = x;
    }
    serde_json::from_value(v).map_err(|e| format!("search settings {opts}: {e}"))
}

/// The bot spec with the name's search switch applied.
pub fn resolve(name: &str) -> Result<BotSpec, String> {
    // "-notes": play without the deck notes (bot/notes.rs), which every roster bot applies by default
    let no_notes = name.contains("-notes");
    // "+info": information first (bot/infofirst.rs)
    let info = name.contains("+info");
    let name = &name.replace("-notes", "").replace("+info", "");
    // "+cfg:key=value,..." (always last): BotConfig fields set by name, e.g. "mooo+search+cfg:principles=1"
    let (name, cfg_opts) = match name.split_once("+cfg:") {
        Some((n, o)) => (n.to_string(), Some(o.to_string())),
        None => (name.to_string(), None),
    };
    let name = &name;
    // "-nodeep": play without the deep principles (bot/deep.rs), which every roster bot applies by default
    let no_deep = name.contains("-nodeep");
    let name = &name.replace("-nodeep", "");
    // "-nofocus": the search without focus fire (bot/focus.rs), which every search bot uses by default
    let no_focus = name.contains("-nofocus");
    let name = &name.replace("-nofocus", "");
    // "-noreach": never ink the only card we could play, even with an unreachable card in hand (BotConfig
    // ink_reach, on by default); its search's rollout bot too
    let no_reach = name.contains("-noreach");
    let name = &name.replace("-noreach", "");
    // "-nodeckout": no deck-out guard in evaluate (BotConfig deck_out, on by default); its rollouts too
    let no_deckout = name.contains("-nodeckout");
    let name = &name.replace("-nodeckout", "");
    // "-nomovefirst": no "move into a paying location first" (BotConfig move_first, on by default); its rollouts too
    let no_movefirst = name.contains("-nomovefirst");
    let name = &name.replace("-nomovefirst", "");
    // "-nosingdraw": ink before singing a free draw song (BotConfig sing_draw, on by default); its rollouts too
    let no_singdraw = name.contains("-nosingdraw");
    let name = &name.replace("-nosingdraw", "");
    // "-noexpose": the search without the free-kill quest penalty (bot/expose.rs), on by default
    let no_expose = name.contains("-noexpose");
    let name = &name.replace("-noexpose", "");
    // "-nodraw": a search bot without the draw value (draw_play=1, draw_keep=3), on by default for search bots
    let no_draw = name.contains("-nodraw");
    let name = &name.replace("-nodraw", "");
    // "-nohand": a search bot without the hand-aware ink choice and mulligan (hand_ink=16, hand_mull=0.05), on by
    // default for search bots
    let no_hand = name.contains("-nohand");
    let name = &name.replace("-nohand", "");
    // "-turnplan": play without the turn planner, which the plain roster bots use by default
    let no_plan = name.contains("-turnplan");
    let name = &name.replace("-turnplan", "");
    // "+turnplan" / "+turnplan:beam=16": the turn planner (bot/turnplan.rs); it may sit before or after "+search"
    let (name, plan) = match name.find("+turnplan") {
        None => (name.to_string(), None),
        Some(i) => {
            let rest = &name[i + "+turnplan".len()..];
            let end = [rest.find("+search"), rest.find("-search")].into_iter().flatten().min().unwrap_or(rest.len());
            let opts = rest[..end].trim_start_matches(':');
            let pc = parse_opts(TurnPlanConfig::default(), opts).map_err(|e| format!("plan settings: {e}"))?;
            (format!("{}{}", &name[..i], &rest[end..]), Some(pc))
        }
    };
    let name = &name;
    // only "+search" / "-search" are switches, so bot names may hold a "-" ("mooo-v5")
    let cut = [name.find("+search"), name.find("-search")].into_iter().flatten().min().unwrap_or(name.len());
    let (bot, switch) = (&name[..cut], &name[cut..]);
    let mut s = spec(bot).ok_or_else(|| format!("unknown bot {bot} (cody, matt, mooo, zach, starscreen, zach-v1, cody-v2, matt-v2, cody-classic, matt-classic)"))?;
    if !s.allow_search {
        s.search = None;
    }
    match switch {
        "" => {}
        "-search" => s.search = None,
        sw if sw.starts_with("+search") => {
            if !s.allow_search {
                return Err(format!("{bot} is not allowed to use the search"));
            }
            let opts = sw["+search".len()..].trim_start_matches(':');
            // HUMAN's search ("human+search") is the default search: HUMAN's instincts rank the moves and make the
            // ink, effect and mulligan choices, MOOO plays out the rollouts (results/human-bot: 54% vs MOOO and
            // 63.6% human agreement, against 45% and 62.3% with HUMAN in the rollouts, "human+search:roll=human")
            s.search = Some(parse_search(s.search.clone().unwrap_or_else(default_search), opts)?);
        }
        sw => return Err(format!("unknown bot switch {sw} (+search, -search)")),
    }
    // a "-er" bot's search plays its rollouts with the Leviathan plan too (both seats: the plan only acts on the
    // cards it names, so it changes nothing for the opponent's deck)
    // a "-noerl" bot's search plays its rollouts without the combo line too
    if s.cfg.er_line == 0.0 {
        if let Some(c) = s.search.as_mut() {
            if !c.roll.ends_with("-noerl") {
                c.roll = format!("{}-noerl", c.roll);
            }
        }
    }
    // a "-er" bot's search plays its rollouts with the Leviathan plan too (both seats: the plan only acts on the
    // cards it names, so it changes nothing for the opponent's deck)
    // a "-erl" bot's search plays its rollouts with the combo line too, so a set-up move is judged with the line
    // that follows it
    if s.cfg.er_line != 0.0 {
        if let Some(c) = s.search.as_mut() {
            if !c.roll.ends_with("-erl") {
                c.roll = format!("{}-erl", c.roll);
            }
        }
    }
    if s.cfg.er_plan != 0.0 {
        if let Some(c) = s.search.as_mut() {
            if !c.roll.ends_with("-er") {
                c.roll = format!("{}-er", c.roll);
            }
            // and its leaves count the setup toward the wipe (unless the name set leaf_combo itself)
            if c.leaf_combo == 0.0 && !name.contains("leaf_combo") {
                c.leaf_combo = 0.1;
            }
        }
    }
    // a "-race" / "-lethal" bot's search uses the race layer at its root and leaves (unless the name set it)
    if s.cfg.lethal {
        if let Some(c) = s.search.as_mut() {
            if !name.contains("race=") && !name.contains("\"race\"") {
                c.race = true;
            }
        }
    }
    if no_focus {
        if let Some(c) = s.search.as_mut() {
            c.focus = false;
        }
    }
    if no_expose {
        if let Some(c) = s.search.as_mut() {
            c.expose = 0.0;
        }
    }
    if no_reach {
        s.cfg.ink_reach = false;
        if let Some(c) = s.search.as_mut() {
            if !c.roll.contains("ink_reach") {
                c.roll = if c.roll.contains("+cfg:") { format!("{},ink_reach=false", c.roll) } else { format!("{}+cfg:ink_reach=false", c.roll) };
            }
        }
    }
    for (off, key) in [(no_deckout, "deck_out=0"), (no_movefirst, "move_first=false"), (no_singdraw, "sing_draw=false")] {
        if !off {
            continue;
        }
        if key.starts_with("deck_out") {
            s.cfg.deck_out = 0.0;
        } else if key.starts_with("move_first") {
            s.cfg.move_first = false;
        } else {
            s.cfg.sing_draw = false;
        }
        if let Some(c) = s.search.as_mut() {
            let k = key.split('=').next().unwrap();
            if !c.roll.contains(k) {
                c.roll = if c.roll.contains("+cfg:") { format!("{},{key}", c.roll) } else { format!("{}+cfg:{key}", c.roll) };
            }
        }
    }
    if no_deep {
        s.cfg.deep = super::deep::DeepCfg::default();
    }
    // with the deep principles on, the search adds their position score to its leaves (unless the name set it)
    if s.cfg.deep.any() {
        if let Some(c) = s.search.as_mut() {
            c.deep = s.cfg.deep;
            if c.leaf_deep == 0.0 && !name.contains("leaf_deep") {
                c.leaf_deep = 0.05;
            }
        }
    }
    if no_notes {
        s.cfg.notes = false;
    }
    if info {
        s.info_first = true;
    }
    // draw value on for every search bot (Hayden, 2026-12-11: value draw cards higher on every deck;
    // results/spectate-2026-12-10/draw.md): its own move choice favours draw plays and keeps draw spells out of
    // the inkwell; its rollouts play as before
    if s.search.is_some() && !no_draw {
        s.cfg.draw_play = 1.0;
        s.cfg.draw_keep = 3.0;
    }
    // hand-aware ink choice and mulligan (bot/handink.rs) on for every search bot (Hayden, 2026-12-11;
    // results/hand-ink: +4.6 +- 2.1 over 648 paired searched games on the nine proven decks, +4.0 twice on Circle of
    // Life; no gain without the search, so the plain bots stay as they were). Its rollouts play as before.
    // "-nohand" or "+cfg:hand_ink=0,hand_mull=0" turns them off.
    if s.search.is_some() && !no_hand {
        if s.cfg.hand_ink == 0.0 {
            s.cfg.hand_ink = 16.0;
        }
        if s.cfg.hand_mull == 0.0 {
            s.cfg.hand_mull = 0.05;
        }
    }
    for kv in cfg_opts.iter().flat_map(|o| o.split(',')).filter(|kv| !kv.is_empty()) {
        let (k, v) = kv.split_once('=').ok_or_else(|| format!("bot setting {kv}: expected key=value"))?;
        s.cfg.set(k.trim(), v.trim())?;
    }
    // with the search on, the planner only when the name asks for it ("+turnplan+search"); without it, on for every
    // bot but the -v4 ones ("zach-search" plays as "mooo")
    // nor for the "-race" / "-lethal" bots, whose lethal finder runs inside the bot's own move choice, which the
    // planner replaces ("+turnplan" still turns it on); nor for HUMAN (`pure`), which plays the human model's pick
    s.turnplan = ((s.search.is_none() || s.plan_under_search) && s.cfg.net != super::human::Net::V4 && !s.cfg.lethal && s.cfg.race == 0.0 && !s.cfg.pure)
        .then(TurnPlanConfig::default);
    if plan.is_some() {
        s.turnplan = plan;
    }
    if no_plan {
        s.turnplan = None;
    }
    Ok(s)
}

/// The bot itself, without search (with the turn planner when the spec has it).
pub fn make_bot(s: &BotSpec, seed: u64) -> Box<dyn Searchable> {
    let bot = Box::new(HumanPolicy::new(s.cfg.clone(), seed));
    match &s.turnplan {
        None => bot,
        Some(pc) => Box::new(TurnPlanPolicy::wrap(bot, pc.clone(), seed)),
    }
}

/// A policy for the spec. The bot gets `seed` as it always has, so a bot without search plays exactly as before.
pub fn build_spec(s: &BotSpec, seed: u64) -> Box<dyn Policy> {
    let bot: Box<dyn Policy> = match &s.search {
        None if s.turnplan.is_none() => Box::new(HumanPolicy::new(s.cfg.clone(), seed)),
        None => make_bot(s, seed),
        Some(c) => Box::new(SearchPolicy::wrap(make_bot(s, seed), c.clone(), seed)),
    };
    if !s.info_first {
        return bot;
    }
    // the copy's turn in the check is played by the bot itself, without search and without this layer
    let plain = BotSpec { search: None, info_first: false, ..s.clone() };
    Box::new(super::infofirst::InfoFirst::new(bot, plain, seed))
}

/// A policy for the bot name (with its search switch).
pub fn build(name: &str, seed: u64) -> Result<Box<dyn Policy>, String> {
    Ok(build_spec(&resolve(name)?, seed))
}

#[cfg(test)]
mod hand_default_tests {
    use super::resolve;

    #[test]
    fn hand_aware_ink_and_mulligan_are_on_for_search_bots_only() {
        let on = resolve("mooo+search").unwrap().cfg;
        assert_eq!((on.hand_ink, on.hand_mull), (16.0, 0.05));
        assert_eq!(resolve("zach").unwrap().cfg.hand_ink, 16.0);
        let plain = resolve("mooo").unwrap().cfg;
        assert_eq!((plain.hand_ink, plain.hand_mull), (0.0, 0.0));
        let off = resolve("mooo+search-nohand").unwrap().cfg;
        assert_eq!((off.hand_ink, off.hand_mull), (0.0, 0.0));
        let set = resolve("mooo+search+cfg:hand_ink=0,hand_mull=0").unwrap().cfg;
        assert_eq!((set.hand_ink, set.hand_mull), (0.0, 0.0));
        // "-noreach" on a search bot gives its rollout bot a "+cfg:" suffix, which the search must be able to read
        assert!(resolve("mooo+search-noreach").unwrap().search.unwrap().roll.contains("+cfg:ink_reach=false"));
    }
}

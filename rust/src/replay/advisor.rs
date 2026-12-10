//! advisor/state.py: build a sim Game from an advisor state (the JSON to_state makes), registering stand-in
//! cards for ones the sim doesn't know.

use std::collections::HashMap;

use serde_json::Value;

use super::py::{as_str, get, int, list, truthy};
use super::registry::{self as reg, Standin, Stats};
use crate::cards::{self, CardDef};
use crate::game::Game;
use crate::policy::Policy;
use crate::rng::PyRandom;
use crate::state::{CardInst, KMap, KSet, Mod, Uid, Zone, NO_LOC};

pub const PLACEHOLDER: &str = "advisor-unknown";
pub const INK: &str = "advisor-ink";

fn unknown_stats(cid: &str) -> Stats {
    Stats {
        name: format!("Unknown card ({cid})"),
        ctype: "character".into(),
        colors: vec!["amber".into()],
        cost: 3,
        inkable: true,
        strength: 2,
        willpower: 3,
        lore: 1,
        text: "(stand-in: the sim doesn't know this card)".into(),
        ..Default::default()
    }
}

fn opt_int(v: Option<&Value>) -> Option<i32> {
    match v {
        None | Some(Value::Null) => None,
        Some(x) => Some(int(Some(x)) as i32),
    }
}

/// `int(info.get(k, 0) or 0)`
fn int0(info: &Value, k: &str) -> i32 {
    int(get(info, k)) as i32
}

fn flag(info: &Value, k: &str) -> bool {
    truthy(get(info, k))
}

fn vanilla_stats(cid: &str, info: &Value) -> Stats {
    let full = match get(info, "name") {
        Some(Value::String(s)) => s.clone(),
        Some(v) => v.to_string(),
        None => cid.to_string(),
    };
    let (name, version) = match full.split_once(" - ") {
        Some((a, b)) => (a.to_string(), b.to_string()),
        None => (full.clone(), String::new()),
    };
    let version = match get(info, "version") {
        Some(Value::String(s)) => s.clone(),
        _ => version,
    };
    let colors: Vec<String> = match get(info, "colors") {
        Some(Value::String(s)) if !s.is_empty() => s.split(',').map(|c| c.to_lowercase()).collect(),
        Some(Value::Array(a)) if !a.is_empty() => {
            a.iter().map(|c| c.as_str().unwrap_or("").to_lowercase()).collect()
        }
        _ => vec!["amber".into()],
    };
    Stats {
        name,
        version,
        ctype: as_str(get(info, "type")).unwrap_or("character").to_string(),
        colors,
        cost: int0(info, "cost"),
        inkable: get(info, "inkable").map_or(true, |v| truthy(Some(v))),
        strength: int0(info, "strength"),
        willpower: int0(info, "willpower"),
        lore: int0(info, "lore"),
        classifications: list(info, "classifications").iter().map(|c| c.as_str().unwrap_or("").to_string()).collect(),
        song: flag(info, "song"),
        shift: opt_int(get(info, "shift")),
        evasive: flag(info, "evasive"),
        bodyguard: flag(info, "bodyguard"),
        rush: flag(info, "rush"),
        ward: flag(info, "ward"),
        resist: int0(info, "resist"),
        challenger: int0(info, "challenger"),
        support: flag(info, "support"),
        reckless: flag(info, "reckless"),
        singer: opt_int(get(info, "singer")),
        text: "(vanilla stand-in registered by the advisor)".into(),
    }
}

/// Python _ensure_card: make sure the sim knows `cid` (registering a stand-in when it doesn't); returns the id the
/// sim uses.
pub fn ensure_card(cid: &str, defs: &Value, unknown: &mut Vec<String>) -> String {
    let cid = reg::canonical(cid);
    let info = get(defs, &cid);
    let kind = reg::standin(&cid);
    let has_info = truthy(info);
    if reg::in_cards(&cid) && (kind != Some(Standin::Unknown) || !has_info) {
        if kind == Some(Standin::Unknown) && !unknown.contains(&cid) {
            unknown.push(cid.clone());
        }
        return cid;
    }
    if !has_info {
        if !unknown.contains(&cid) {
            unknown.push(cid.clone());
        }
        reg::register(&cid, &unknown_stats(&cid), Some(Standin::Unknown));
        return cid;
    }
    reg::register(&cid, &vanilla_stats(&cid, info.unwrap()), Some(Standin::Vanilla));
    cid
}

fn placeholder() -> String {
    if !reg::in_cards(PLACEHOLDER) {
        let s = Stats {
            name: "Unknown card".into(),
            ctype: "character".into(),
            colors: vec!["amber".into()],
            cost: 3,
            inkable: true,
            strength: 2,
            willpower: 3,
            lore: 1,
            ..Default::default()
        };
        reg::register(PLACEHOLDER, &s, Some(Standin::Unknown));
    }
    PLACEHOLDER.to_string()
}

fn placeholder_ink() -> String {
    if !reg::in_cards(INK) {
        let s = Stats {
            name: "Inked card".into(),
            ctype: "action".into(),
            colors: vec!["amber".into()],
            cost: 9,
            inkable: true,
            ..Default::default()
        };
        reg::register(INK, &s, None);
    }
    INK.to_string()
}

/// Python _entry: (card id, info dict) from a card entry (an id, a name, or {"id": .., "ref": ..}).
fn entry(x: &Value) -> (Option<String>, Option<&Value>) {
    match x {
        Value::Object(_) => {
            let mut cid = match get(x, "id") {
                Some(Value::String(s)) if !s.is_empty() => Some(s.clone()),
                _ => None,
            };
            if cid.is_none() {
                if let Some(Value::String(n)) = get(x, "name") {
                    if !n.is_empty() {
                        cid = Some(reg::by_name(n));
                    }
                }
            }
            (cid, Some(x))
        }
        Value::String(s) if !reg::in_cards(s) && s.contains(' ') => (Some(reg::by_name(s)), None),
        Value::String(s) => (Some(s.clone()), None),
        _ => (None, None),
    }
}

pub struct Built {
    pub game: Game,
    /// sim uid -> the card's duels.ink instance id
    pub refs: Vec<Option<Value>>,
    pub unknown: Vec<String>,
}

fn ref_key(v: &Value) -> String {
    serde_json::to_string(v).unwrap()
}

/// Python build_game(state, policies, seed).
pub fn build_game(state: &Value, policies: [Box<dyn Policy>; 2], seed: u64) -> Result<Built, String> {
    let null = Value::Null;
    let defs = get(state, "cards").unwrap_or(&null);
    let mut unknown = Vec::new();
    let first = get(state, "first").map_or(0, |v| int(Some(v))) as u8;
    let mut g = Game::new([&[], &[]], policies, seed, Some(first));
    let me = get(state, "me").map_or(0, |v| int(Some(v)));
    let active = get(state, "active").map_or(me, |v| int(Some(v))) as u8;
    let turn = int(get(state, "turn")) as i32;
    let mut refs: Vec<Option<Value>> = Vec::new();
    let mut rng = PyRandom::new(seed);

    fn add(
        g: &mut Game,
        refs: &mut Vec<Option<Value>>,
        unknown: &mut Vec<String>,
        defs: &Value,
        p: u8,
        cid: &str,
        zone: Zone,
        info: Option<&Value>,
    ) -> Result<Uid, String> {
        let uid = g.cards.len();
        if uid >= 256 {
            return Err("ValueError: more than 256 cards in the position".into());
        }
        let cid = ensure_card(cid, defs, unknown);
        let d: &'static CardDef = reg::get(&reg::canon(&cid)).ok_or_else(|| format!("KeyError: '{cid}'"))?;
        g.cards.push(CardInst {
            d,
            owner: p,
            zone,
            exerted: false,
            damage: 0,
            entered_turn: -1,
            under: Vec::new(),
            tmp: KMap::default(),
            used: KSet::default(),
            mods: Vec::new(),
            at: NO_LOC,
        });
        let r = info.and_then(|i| get(i, "ref")).filter(|r| !r.is_null()).cloned();
        refs.push(r);
        Ok(uid as Uid)
    }

    let players = super::py::list(state, "players");
    let mut known: [Vec<Option<String>>; 2] = [Vec::new(), Vec::new()];
    let mut at_refs: Vec<(Uid, Value)> = Vec::new();
    for (p, ps) in players.iter().enumerate().take(2) {
        let p8 = p as u8;
        g.players[p].lore = int(get(ps, "lore")) as i32;
        g.players[p].inked = truthy(get(ps, "inked"));
        for x in list(ps, "hand") {
            let (cid, info) = entry(x);
            if let Some(cid) = cid {
                let u = add(&mut g, &mut refs, &mut unknown, defs, p8, &cid, Zone::Hand, info)?;
                g.players[p].hand.push(u);
                known[p].push(Some(cid));
            }
        }
        match get(ps, "inkwell") {
            Some(Value::Array(ink)) => {
                for x in ink {
                    let (cid, info) = entry(x);
                    let c = cid.clone().unwrap_or_else(placeholder_ink);
                    let u = add(&mut g, &mut refs, &mut unknown, defs, p8, &c, Zone::Inkwell, info)?;
                    g.cards[u as usize].exerted = info.map_or(false, |i| truthy(get(i, "exerted")));
                    g.players[p].inkwell.push(u);
                    if let Some(cid) = cid {
                        known[p].push(Some(cid));
                        g.players[p].revealed_ink.add(u);
                    }
                }
            }
            _ => {
                let n = int(get(ps, "inkwell_count"));
                let ready = get(ps, "ink_ready").map_or(n, |v| int(Some(v)));
                for i in 0..n {
                    let c = placeholder_ink();
                    let u = add(&mut g, &mut refs, &mut unknown, defs, p8, &c, Zone::Inkwell, None)?;
                    g.cards[u as usize].exerted = i >= ready;
                    g.players[p].inkwell.push(u);
                }
            }
        }
        for x in list(ps, "play") {
            let (cid, info) = entry(x);
            let c = cid.clone().ok_or("TypeError: a card in play without an id")?;
            let u = add(&mut g, &mut refs, &mut unknown, defs, p8, &c, Zone::Play, info)?;
            let info = info.unwrap_or(&null);
            {
                let ci = &mut g.cards[u as usize];
                ci.exerted = truthy(get(info, "exerted"));
                ci.damage = int(get(info, "damage")) as i32;
                if truthy(get(info, "str_mod")) {
                    ci.tmp.set("str", int(get(info, "str_mod")) as i32);
                }
                let dry = get(info, "dry").map_or(true, |v| truthy(Some(v)));
                ci.entered_turn = if dry { turn - 1 } else { turn };
            }
            for y in list(info, "under") {
                let (ucid, _) = entry(y);
                let uc = ucid.clone().ok_or("TypeError: a card under another without an id")?;
                let uu = add(&mut g, &mut refs, &mut unknown, defs, p8, &uc, Zone::Under, None)?;
                g.cards[u as usize].under.push(uu);
                known[p].push(ucid);
            }
            for e in list(info, "effects") {
                let key = crate::state::intern(as_str(get(e, "key")).unwrap_or(""));
                let v = match get(e, "value") {
                    Some(v) if truthy(Some(v)) => int(Some(v)) as i32,
                    _ => 1,
                };
                let ci = &mut g.cards[u as usize];
                match get(e, "until") {
                    None | Some(Value::Null) => ci.tmp.add(key, v),
                    Some(t) => ci.mods.push(Mod { key, amount: v, until: int(Some(t)) as i8 }),
                }
            }
            if let Some(at) = get(info, "at").filter(|a| !a.is_null()) {
                at_refs.push((u, at.clone()));
            }
            g.players[p].play.push(u);
            known[p].push(cid);
        }
        for x in list(ps, "discard") {
            let (cid, info) = entry(x);
            let c = cid.clone().ok_or("TypeError: a discarded card without an id")?;
            let u = add(&mut g, &mut refs, &mut unknown, defs, p8, &c, Zone::Discard, info)?;
            g.players[p].discard.push(u);
            known[p].push(cid);
        }
    }

    // characters at a location
    let mut by_ref: HashMap<String, Uid> = HashMap::new();
    for (u, r) in refs.iter().enumerate() {
        if let Some(r) = r {
            by_ref.insert(ref_key(r), u as Uid);
        }
    }
    for (u, r) in at_refs.iter() {
        if let Some(&loc) = by_ref.get(&ref_key(r)) {
            if g.cards[loc as usize].d.is(cards::CardType::Location) {
                g.cards[*u as usize].at = loc as i16;
            }
        }
    }

    // hidden zones: fill from the decklist minus what we've seen, else from seen cards
    for (p, ps) in players.iter().enumerate().take(2) {
        let p8 = p as u8;
        g.players[p].ink_drops = int(get(ps, "ink_drops")) as i32;
        g.players[p].discounts = list(ps, "discounts").iter().map(|x| int(Some(x)) as i32).collect();
        g.players[p].discarded_turn = int(get(ps, "discarded_turn")) as i32;
        let hand_shown = truthy(get(ps, "hand"));
        let hidden_hand = if hand_shown { 0 } else { int(get(ps, "hand_count")) };
        if truthy(get(ps, "deck")) && hidden_hand == 0 {
            for cid in list(ps, "deck") {
                let c = match cid {
                    Value::String(s) => s.clone(),
                    other => return Err(format!("TypeError: deck entry {other}")),
                };
                let u = add(&mut g, &mut refs, &mut unknown, defs, p8, &c, Zone::Deck, None)?;
                g.players[p].deck.push(u);
            }
            continue;
        }
        let spec = get(state, if p as i64 == me { "my_deck" } else { "opp_deck" });
        let mut pool: Vec<String> = match spec {
            Some(Value::String(name)) if !name.is_empty() => {
                let ids = cards::db().decks.get(name).ok_or_else(|| format!("KeyError: '{name}'"))?.clone();
                ids.iter().map(|c| ensure_card(c, defs, &mut unknown)).collect()
            }
            Some(Value::Array(ids)) if !ids.is_empty() => ids
                .iter()
                .map(|c| ensure_card(c.as_str().unwrap_or(""), defs, &mut unknown))
                .collect(),
            _ => Vec::new(),
        };
        if !pool.is_empty() {
            for cid in known[p].iter().flatten() {
                let cid = reg::canonical(cid);
                if let Some(i) = pool.iter().position(|x| *x == cid) {
                    pool.remove(i);
                }
            }
        }
        if pool.is_empty() {
            let mut seen: Vec<String> = known[p]
                .iter()
                .flatten()
                .map(|c| reg::canonical(c))
                .filter(|c| reg::in_cards(c))
                .collect();
            if seen.is_empty() {
                seen.push(placeholder());
            }
            pool = Vec::with_capacity(seen.len() * 15);
            for _ in 0..15 {
                pool.extend(seen.iter().cloned());
            }
        }
        rng.shuffle(&mut pool);
        let deck_n = get(ps, "deck_count").map_or(30, |v| int(Some(v)));
        let need = (hidden_hand + deck_n).max(0) as usize;
        while pool.len() < need {
            let k = need - pool.len();
            let ext: Vec<String> = pool.iter().take(k).cloned().collect();
            pool.extend(ext);
        }
        for cid in pool.iter().take(hidden_hand.max(0) as usize) {
            let u = add(&mut g, &mut refs, &mut unknown, defs, p8, cid, Zone::Hand, None)?;
            g.players[p].hand.push(u);
        }
        for cid in pool.iter().take(need).skip(hidden_hand.max(0) as usize) {
            let u = add(&mut g, &mut refs, &mut unknown, defs, p8, cid, Zone::Deck, None)?;
            g.players[p].deck.push(u);
        }
    }

    g.turn = turn.max(1);
    g.active = active;
    if get(state, "first").is_none() {
        g.first = if g.turn % 2 == 1 { active } else { 1 - active };
    }
    for p in 0..2u8 {
        g.players[p as usize].turns_taken = (g.turn + if p == g.first { 1 } else { 0 }) / 2;
    }
    if let Some(ps) = players.get(active as usize) {
        g.players[active as usize].chars_played = int(get(ps, "chars_played")) as i32;
    }
    g.refresh_auras();
    Ok(Built { game: g, refs, unknown })
}

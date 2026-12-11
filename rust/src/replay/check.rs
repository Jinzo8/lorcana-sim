//! tools/human_games.py, the replay half: duels.ink replay -> one game record and one decision per move, each
//! move checked in the sim (sim_check: build the position, make the same move, compare with what duels.ink showed).

use std::cell::RefCell;
use std::collections::BTreeMap;
use std::panic::{catch_unwind, AssertUnwindSafe};
use std::rc::Rc;

use serde_json::{json, Map, Value};

use super::advisor::{build_game, ensure_card};
use super::duels::{alias_by_name_ref, load_replay, replay_steps, to_state, Step};
use super::py::{as_str, get, get_or, int, list, player_id, py_eq, repr, repr_strs, sha1_hex, truthy};
use super::registry::{self as reg, Standin};
use crate::bot::greedy::quick;
use crate::game::{Action, Game};
use crate::policy::{AskInfo, Choice, Policy};
use crate::state::{Uid, Zone};

pub const SCHEMA: &str = "human-game/v1";

fn kind_of(t: &str) -> String {
    match t {
        "ADD_TO_INK" => "ink",
        "PLAY_CARD" => "play",
        "QUEST" => "quest",
        "CHALLENGE" | "ATTACK" => "challenge",
        "END_TURN" => "end",
        "SING" => "sing",
        "SHIFT" => "shift",
        "BOOST" => "boost",
        "ACTIVATE_ABILITY" => "ability",
        "MOVE_TO_LOCATION" => "move",
        "MULLIGAN" => "mulligan",
        other => return other.to_lowercase(),
    }
    .to_string()
}

const HAND_MOVES: [&str; 4] = ["ink", "play", "shift", "sing"];
const GAME_MOVES: [&str; 9] = ["ink", "play", "shift", "sing", "quest", "challenge", "boost", "ability", "move"];

fn log_types(kind: &str) -> Option<&'static [&'static str]> {
    Some(match kind {
        "play" => &["CARD_PLAYED"],
        "ability" => &["ABILITY_ACTIVATED"],
        "boost" => &["CARD_BOOSTED"],
        "quest" => &["CARD_QUEST"],
        "ink" => &["CARD_INKED"],
        _ => return None,
    })
}

fn short_hash(s: Option<&Value>) -> Value {
    match s {
        Some(Value::String(s)) if !s.is_empty() => json!(sha1_hex(s.as_bytes())[..8].to_string()),
        _ => Value::Null,
    }
}

fn canon(cid: &str) -> String {
    reg::hg_canon(cid)
}

/// `a.get(k) or b.get(k2)`
fn or2(a: &Value, k1: &str, k2: &str) -> Value {
    get_or(a, k1).or_else(|| get(a, k2)).cloned().unwrap_or(Value::Null)
}

/// Python action_from_duels: normalise a duels.ink action record.
pub fn action_from_duels(a: &Value) -> Map<String, Value> {
    let t = get_or(a, "type").or_else(|| get_or(a, "actionType")).and_then(|v| v.as_str()).unwrap_or("");
    let kind = kind_of(t);
    let seat = player_id(get(a, "player")).map_or(Value::Null, |p| json!(p - 1));
    let (mut cards, mut refs, mut names) = (vec![], vec![], vec![]);
    let g = |k: &str| get(a, k).cloned().unwrap_or(Value::Null);
    if kind == "challenge" && (truthy(get(a, "attackerCardId")) || truthy(get(a, "attackerInstanceId"))) {
        cards.extend([g("attackerCardId"), g("defenderCardId")]);
        refs.extend([g("attackerInstanceId"), g("defenderInstanceId")]);
        names.extend([g("attackerName"), g("defenderName")]);
    } else if kind == "move" {
        cards.extend([g("characterCardId"), g("locationCardId")]);
        refs.extend([g("characterInstanceId"), g("locationInstanceId")]);
        names.extend([g("characterName"), g("locationName")]);
    } else if truthy(get(a, "cardId")) || truthy(get(a, "cardInstanceId")) {
        cards.push(g("cardId"));
        refs.push(g("cardInstanceId"));
        names.push(g("cardName"));
    }
    let mut out = Map::new();
    out.insert("kind".into(), json!(kind));
    out.insert("seat".into(), seat);
    out.insert("cards".into(), Value::Array(cards));
    out.insert("refs".into(), Value::Array(refs));
    out.insert("names".into(), Value::Array(names));
    out.insert("source".into(), json!("duels"));
    let mut extra = Map::new();
    for k in ["loreGained", "damageToDefender", "damageToAttacker", "defenderBanished", "attackerBanished", "abilityName", "cardType", "source"] {
        if let Some(v) = get(a, k) {
            extra.insert(if k == "source" { "from".into() } else { k.to_string() }, v.clone());
        }
    }
    if !extra.is_empty() {
        out.insert("detail".into(), Value::Object(extra));
    }
    out
}

/// {ref: entry} of a state zone (Python _by_ref), in insertion order.
fn by_ref<'a>(ps: &'a Value, zone: &str) -> Vec<(Value, &'a Value)> {
    let mut out: Vec<(Value, &Value)> = Vec::new();
    if let Some(Value::Array(z)) = get(ps, zone) {
        for x in z {
            if x.is_object() && truthy(get(x, "ref")) {
                let r = x["ref"].clone();
                match out.iter_mut().find(|(k, _)| *k == r) {
                    Some(e) => e.1 = x,
                    None => out.push((r, x)),
                }
            }
        }
    }
    out
}

/// Python seen_cards: {seat: {ref or (zone, i): card id}} for every face-up card in a state.
fn seen_cards(state: &Value, out: &mut [BTreeMap<String, String>; 2]) {
    for (p, ps) in list(state, "players").iter().enumerate().take(2) {
        for zone in ["hand", "play", "discard", "inkwell"] {
            let Some(Value::Array(z)) = get(ps, zone) else { continue };
            for (i, x) in z.iter().enumerate() {
                let cid = if x.is_object() { get(x, "id") } else { Some(x) };
                let Some(Value::String(cid)) = cid else { continue };
                let rf = if x.is_object() { get(x, "ref").cloned().unwrap_or(Value::Null) } else { Value::Null };
                let key = if truthy(Some(&rf)) {
                    format!("R{}", serde_json::to_string(&rf).unwrap())
                } else {
                    format!("T{zone}\u{0}{i}\u{0}{cid}")
                };
                out[p].insert(key, cid.clone());
                if x.is_object() {
                    for (j, u) in list(x, "under").iter().enumerate() {
                        let uid = if u.is_object() { get(u, "id") } else { Some(u) };
                        if let Some(Value::String(uid)) = uid {
                            out[p].insert(format!("U{}\u{0}{j}", serde_json::to_string(&rf).unwrap()), uid.clone());
                        }
                    }
                }
            }
        }
    }
}

/// Python deck_label: best-matching named deck for the distinct cards a player showed ('?' when unsure).
pub fn deck_label<'a>(ids: impl Iterator<Item = &'a String>) -> Value {
    let mut distinct: Vec<String> = ids.map(|c| canon(c)).collect();
    distinct.sort();
    distinct.dedup();
    if distinct.len() < 4 {
        return Value::Null;
    }
    let db = crate::cards::db();
    let (mut best, mut best_n): (Option<&String>, usize) = (None, 0);
    for name in db.deck_order.iter() {
        let deck: std::collections::HashSet<String> = db.decks[name].iter().map(|c| canon(c)).collect();
        let n = distinct.iter().filter(|c| deck.contains(*c)).count();
        if n > best_n {
            best = Some(name);
            best_n = n;
        }
    }
    if best_n == distinct.len() {
        return json!(best.unwrap());
    }
    if best_n as f64 >= 0.75 * distinct.len() as f64 {
        return json!(format!("{}?", best.unwrap()));
    }
    Value::Null
}

// --------------------------------------------------------------------------- views
const HIDDEN: &str = "?";

#[derive(Clone, Debug, PartialEq)]
enum F {
    Num(i64),
    Zone(BTreeMap<String, i64>),
}

type View = Vec<(String, F)>;

fn vget<'a>(v: &'a View, k: &str) -> Option<&'a F> {
    v.iter().find(|x| x.0 == k).map(|x| &x.1)
}

fn counter(items: impl Iterator<Item = String>) -> F {
    let mut m = BTreeMap::new();
    for x in items {
        *m.entry(x).or_insert(0) += 1;
    }
    F::Zone(m)
}

fn card_key(cid: &str, exerted: bool, damage: i64) -> String {
    let mut k = canon(cid);
    if exerted {
        k.push_str("(ex)");
    }
    if damage != 0 {
        k.push_str(&format!("/{damage}"));
    }
    k
}

fn sim_view(g: &Game, hidden: &[Uid]) -> View {
    let mut out = Vec::new();
    for p in 0..2 {
        let pl = &g.players[p];
        out.push((format!("seat{p}.lore"), F::Num(pl.lore as i64)));
        out.push((
            format!("seat{p}.play"),
            counter(pl.play.iter().map(|&u| {
                let c = g.c(u);
                card_key(c.d.id, c.exerted, c.damage as i64)
            })),
        ));
        out.push((format!("seat{p}.inkwell"), F::Num(pl.inkwell.len() as i64)));
        out.push((
            format!("seat{p}.discard"),
            counter(pl.discard.iter().map(|&u| if hidden.contains(&u) { HIDDEN.to_string() } else { canon(g.c(u).d.id) })),
        ));
    }
    out
}

fn ids_of(zone: &[Value]) -> impl Iterator<Item = &str> {
    zone.iter().filter_map(|x| {
        let c = if x.is_object() { get(x, "id") } else { Some(x) };
        c.and_then(|c| c.as_str())
    })
}

fn state_view(state: &Value) -> View {
    let mut out = Vec::new();
    for (p, ps) in list(state, "players").iter().enumerate() {
        out.push((format!("seat{p}.lore"), F::Num(int(get(ps, "lore")))));
        out.push((
            format!("seat{p}.play"),
            counter(list(ps, "play").iter().filter(|x| x.is_object()).map(|x| {
                card_key(as_str(get(x, "id")).unwrap_or(""), truthy(get(x, "exerted")), int(get(x, "damage")))
            })),
        ));
        let ink = match get(ps, "inkwell") {
            Some(Value::Array(a)) => a.len() as i64,
            _ => int(get(ps, "inkwell_count")),
        };
        out.push((format!("seat{p}.inkwell"), F::Num(ink)));
        if let Some(Value::Array(d)) = get(ps, "discard") {
            out.push((format!("seat{p}.discard"), counter(ids_of(d).map(canon))));
        }
    }
    out
}

#[derive(Clone, Debug, PartialEq)]
enum Chg {
    Num(i64),
    Zone(Vec<String>, Vec<String>),
}

fn minus(a: &BTreeMap<String, i64>, b: &BTreeMap<String, i64>) -> Vec<String> {
    let mut out = Vec::new();
    for (k, &n) in a {
        let m = n - b.get(k).copied().unwrap_or(0);
        for _ in 0..m.max(0) {
            out.push(k.clone());
        }
    }
    out
}

fn delta(a: &View, b: &View) -> Vec<(String, Chg)> {
    let mut out = Vec::new();
    for (k, bv) in b {
        let Some(av) = vget(a, k) else { continue };
        match (av, bv) {
            (F::Zone(x), F::Zone(y)) => {
                let (add, rem) = (minus(y, x), minus(x, y));
                if !add.is_empty() || !rem.is_empty() {
                    out.push((k.clone(), Chg::Zone(add, rem)));
                }
            }
            (F::Num(x), F::Num(y)) => {
                if x != y {
                    out.push((k.clone(), Chg::Num(y - x)));
                }
            }
            _ => {}
        }
    }
    out
}

fn fmt_change(v: Option<&Chg>) -> String {
    match v {
        None => "nothing".into(),
        Some(Chg::Num(n)) => format!("{n:+}"),
        Some(Chg::Zone(add, rem)) => {
            let s: Vec<String> = add.iter().map(|x| format!("+{x}")).chain(rem.iter().map(|x| format!("-{x}"))).collect();
            if s.is_empty() {
                "nothing".into()
            } else {
                s.join(" ")
            }
        }
    }
}

fn wild_equal(s: Option<&Chg>, d: Option<&Chg>) -> bool {
    let (Some(Chg::Zone(s0, s1)), Some(Chg::Zone(d0, d1))) = (s, d) else { return false };
    let cnt = |v: &Vec<String>| {
        let mut m: BTreeMap<String, i64> = BTreeMap::new();
        for x in v {
            *m.entry(x.clone()).or_insert(0) += 1;
        }
        m
    };
    let mut sa = cnt(s0);
    let da = cnt(d0);
    let wild = sa.remove(HIDDEN).unwrap_or(0);
    if wild == 0 || s1 != d1 {
        return false;
    }
    minus(&sa, &da).is_empty() && minus(&da, &sa).len() as i64 == wild
}

fn compare_move(sim_before: &View, sim_after: &View, before: &Value, after: &Value) -> Vec<String> {
    let ds = delta(sim_before, sim_after);
    let av = state_view(after);
    let dd = delta(&state_view(before), &av);
    let dget = |v: &Vec<(String, Chg)>, k: &str| v.iter().find(|x| x.0 == k).map(|x| x.1.clone());
    let mut diffs = Vec::new();
    for (k, _) in av.iter() {
        if vget(sim_after, k).is_none() {
            continue;
        }
        let (s, d) = (dget(&ds, k), dget(&dd, k));
        if s != d && !wild_equal(s.as_ref(), d.as_ref()) {
            diffs.push(format!("{k} sim {}, duels {}", fmt_change(s.as_ref()), fmt_change(d.as_ref())));
        }
    }
    diffs
}

fn mapping_problems(g: &Game, state: &Value) -> Vec<String> {
    let sv = sim_view(g, &[]);
    let dv = state_view(state);
    let mut out = Vec::new();
    for (k, d) in dv.iter() {
        let Some(s) = vget(&sv, k) else { continue };
        if s == d {
            continue;
        }
        match (s, d) {
            (F::Zone(s), F::Zone(d)) => out.push(format!(
                "{k} only in sim {}, only in duels {}",
                repr_strs(&minus(s, d)),
                repr_strs(&minus(d, s))
            )),
            (F::Num(s), F::Num(d)) => out.push(format!("{k} sim {s}, duels {d}")),
            _ => {}
        }
    }
    out
}

// --------------------------------------------------------------------------- scripted answers
#[derive(Clone, Copy, Debug, PartialEq)]
enum Ans {
    Idx(usize),
    Yes(bool),
}

type Script = Vec<(usize, Ans)>;

/// Python _Scripted: answers the n-th question of the move from the script, else the hint cards, else the real
/// policy; logs every question (its number of options, None for a yes/no decide()).
struct Scripted {
    base: Box<dyn Policy>,
    script: Rc<Script>,
    log: Rc<RefCell<Vec<Option<usize>>>>,
    hints: Rc<Vec<String>>,
}

impl Policy for Scripted {
    fn typed_decisions(&self) -> bool {
        self.base.typed_decisions()
    }
    fn tracks_calls(&self) -> bool {
        self.base.tracks_calls()
    }
    fn has_decide(&self) -> bool {
        true
    }
    fn mulligan(&mut self, g: &Game, p: u8, hand: &[Uid]) -> Vec<Uid> {
        self.base.mulligan(g, p, hand)
    }
    fn choose_action(&mut self, g: &Game, p: u8, actions: &[Action]) -> usize {
        self.base.choose_action(g, p, actions)
    }
    fn choose(&mut self, g: &Game, p: u8, kind: &'static str, options: &[Choice], info: &AskInfo) -> Option<usize> {
        let n = {
            let mut l = self.log.borrow_mut();
            l.push(Some(options.len()));
            l.len() - 1
        };
        let pick = self.script.iter().find(|x| x.0 == n).map(|x| x.1);
        if !options.is_empty() {
            if let Some(Ans::Idx(i)) = pick {
                if i < options.len() {
                    return Some(i);
                }
            }
            if pick.is_none() && !self.hints.is_empty() {
                for (i, o) in options.iter().enumerate() {
                    let u = match *o {
                        Choice::Card(u) => Some(u as usize),
                        Choice::Int(x) if x >= 0 => Some(x as usize),
                        _ => None,
                    };
                    if let Some(u) = u {
                        if u < g.cards.len() && self.hints.contains(&canon(g.cards[u].d.id)) {
                            return Some(i);
                        }
                    }
                }
            }
        } else if let Some(Ans::Yes(_)) = pick {
            // Python hands the bool itself back as the pick; with no options there is nothing to point at
            return None;
        }
        self.base.choose(g, p, kind, options, info)
    }
    fn last_ask(&self) -> Option<usize> {
        self.log.borrow().len().checked_sub(1)
    }
    fn options_shrunk(&mut self, asks: &[usize], len: usize) {
        let mut l = self.log.borrow_mut();
        for &a in asks {
            if let Some(e) = l.get_mut(a) {
                *e = Some(len);
            }
        }
    }
    fn decide(&mut self, _g: &Game, _p: u8, _kind: &'static str, default: bool, _uid: Option<Uid>) -> bool {
        let n = {
            let mut l = self.log.borrow_mut();
            l.push(None);
            l.len() - 1
        };
        match self.script.iter().find(|x| x.0 == n).map(|x| x.1) {
            Some(Ans::Yes(b)) => b,
            _ => default,
        }
    }
}

fn quiet_panics() {
    static ONCE: std::sync::Once = std::sync::Once::new();
    ONCE.call_once(|| {
        let prev = std::panic::take_hook();
        std::panic::set_hook(Box::new(move |info| {
            if std::env::var_os("REPLAY_PANICS").is_some() {
                prev(info);
            }
        }));
    });
}

/// h = g.clone(); h.do(a). Err(message) when the sim crashed (Python: any exception but GameOver).
fn do_on_copy(g: &Game, a: &Action, pols: [Box<dyn Policy>; 2]) -> Result<Game, String> {
    let mut h = g.clone_with(pols);
    match catch_unwind(AssertUnwindSafe(|| {
        let _ = h.do_action(a);
    })) {
        Ok(()) => Ok(h),
        Err(e) => Err(e
            .downcast_ref::<String>()
            .cloned()
            .or_else(|| e.downcast_ref::<&str>().map(|s| s.to_string()))
            .unwrap_or_default()),
    }
}

thread_local! {
    /// REPLAY_DEBUG=<file part>:<decision>: print the scripted runs of that decision's check
    static DEBUG: std::cell::Cell<bool> = const { std::cell::Cell::new(false) };
}

fn run_scripted(g: &Game, a: &Action, script: Script, log: Rc<RefCell<Vec<Option<usize>>>>, hints: Rc<Vec<String>>) -> Option<Game> {
    let script = Rc::new(script);
    let mk = || -> Box<dyn Policy> {
        Box::new(Scripted { base: quick(), script: script.clone(), log: log.clone(), hints: hints.clone() })
    };
    let r = do_on_copy(g, a, [mk(), mk()]).ok();
    if DEBUG.with(|d| d.get()) {
        eprintln!("RUN {} {:?} {:?} {:?} {}", a.fmt(), script, hints, log.borrow(), if r.is_none() { "crash" } else { "" });
    }
    r
}

/// Python _alt_scripts: other answers to the first two questions the move asked.
fn alt_scripts(probe: &[Option<usize>]) -> Vec<Script> {
    let answers = |o: Option<usize>| -> Vec<Ans> {
        match o {
            Some(n) if n > 0 => (0..n.min(8)).map(Ans::Idx).collect(),
            _ => vec![Ans::Yes(true), Ans::Yes(false)],
        }
    };
    let mut out: Vec<Script> = Vec::new();
    if let Some(&p0) = probe.first() {
        out.extend(answers(p0).into_iter().map(|x| vec![(0, x)]));
    }
    if probe.len() > 1 {
        out.extend(answers(probe[1]).into_iter().map(|y| vec![(1, y)]));
        for x in answers(probe[0]).into_iter().take(4) {
            for y in answers(probe[1]).into_iter().take(4) {
                out.push(vec![(0, x), (1, y)]);
            }
        }
    }
    out.truncate(24);
    out
}

fn first_uid(a: &Action) -> Option<Uid> {
    match *a {
        Action::Ink(u) | Action::Play(u) | Action::Quest(u) | Action::Boost(u) => Some(u),
        Action::Shift(u, ..) | Action::Sing(u, _) | Action::Ability(u, ..) | Action::GenAbility(u, _) => Some(u),
        Action::Challenge(u, _) | Action::Move(u, _) => Some(u),
        Action::End => None,
    }
}

fn second_uid(a: &Action) -> Option<Uid> {
    match *a {
        Action::Challenge(_, t) | Action::Move(_, t) => Some(t),
        _ => None,
    }
}

fn val_str(v: &Value) -> String {
    match v {
        Value::String(s) => s.clone(),
        other => repr(other),
    }
}

pub struct CheckResult {
    pub status: &'static str,
    pub detail: String,
    pub mapping: Vec<String>,
}

fn res(status: &'static str, detail: impl Into<String>, mapping: Vec<String>) -> CheckResult {
    CheckResult { status, detail: detail.into(), mapping }
}

/// Python sim_check(before, action, after, seed).
pub fn sim_check(before: &Value, action: &Map<String, Value>, after: &Value, seed: u64) -> CheckResult {
    quiet_panics();
    let kind = action.get("kind").and_then(|k| k.as_str()).unwrap_or("").to_string();
    if kind == "end" || kind == "mulligan" {
        return res("skipped", "turn end / mulligan", vec![]);
    }
    if !GAME_MOVES.contains(&kind.as_str()) {
        return res("skipped", "not a game move", vec![]);
    }
    let cards: Vec<Value> = action.get("cards").and_then(|c| c.as_array()).cloned().unwrap_or_default();
    let arefs: Vec<Value> = action.get("refs").and_then(|c| c.as_array()).cloned().unwrap_or_default();
    if cards.is_empty() || !truthy(Some(&cards[0])) {
        return res("skipped", "the log doesn't name the card", vec![]);
    }
    let phase_ok = match get(before, "phase") {
        None | Some(Value::Null) => true,
        Some(p) => p == "main",
    };
    if !phase_ok || truthy(get(before, "prompt")) || truthy(get(before, "prompt_any")) {
        return res("skipped", "position is waiting on a choice", vec![]);
    }
    if truthy(get(after, "prompt")) || truthy(get(after, "prompt_any")) {
        return res("skipped", "a choice from this move was still open in the next snapshot", vec![]);
    }
    let seat_v = action.get("seat").cloned().unwrap_or(Value::Null);
    let active_v = get(before, "active").cloned().unwrap_or(Value::Null);
    if !py_eq(&seat_v, &active_v) {
        return res("unmatched", format!("move by seat {} but seat {} is active", repr(&seat_v), repr(&active_v)), vec![]);
    }
    let seat = int(Some(&seat_v)) as u8;
    let mut defs = get(before, "cards").and_then(|c| c.as_object()).cloned().unwrap_or_default();
    if let Some(Value::Object(m)) = get(after, "cards") {
        for (k, v) in m {
            defs.insert(k.clone(), v.clone());
        }
    }
    let mut state = before.as_object().cloned().unwrap_or_default();
    state.insert("cards".into(), Value::Object(defs.clone()));
    let defs = Value::Object(defs);
    let state = Value::Object(state);
    let built = match build_game(&state, [quick(), quick()], seed) {
        Ok(b) => b,
        Err(e) => return res("unmatched", format!("build_game failed: {e}"), vec![]),
    };
    let mut g = built.game;
    let mut refs = built.refs;
    if g.state_check().is_err() {
        return res("skipped", "game already over in the sim position", vec![]);
    }
    let mapping = mapping_problems(&g, before);
    let players = list(before, "players");
    let mut hidden: Vec<Uid> = Vec::new();
    for p in 0..2usize {
        let pl = &g.players[p];
        if !truthy(players.get(p).and_then(|ps| get(ps, "deck"))) {
            hidden.extend(pl.deck.iter().copied());
        }
        hidden.extend(pl.hand.iter().copied().filter(|&u| refs[u as usize].is_none()));
    }
    let sim_before = sim_view(&g, &hidden);
    let is_unknown = |c: &Value| c.as_str().map_or(false, |c| !c.is_empty() && reg::standin(&canon(c)) == Some(Standin::Unknown));
    let mut unknown: Vec<String> = cards.iter().filter(|c| is_unknown(c)).map(|c| c.as_str().unwrap().to_string()).collect();
    let mut rev: std::collections::HashMap<String, Uid> = std::collections::HashMap::new();
    for (u, r) in refs.iter().enumerate() {
        if let Some(r) = r {
            rev.insert(serde_json::to_string(r).unwrap(), u as Uid);
        }
    }
    let mut slots: Vec<Vec<Uid>> = Vec::new();
    let is_hand_move = HAND_MOVES.contains(&kind.as_str());
    for (i, cidv) in cards.iter().enumerate() {
        let rf = arefs.get(i).cloned().unwrap_or(Value::Null);
        let cid = cidv.as_str().filter(|s| !s.is_empty());
        let u = if truthy(Some(&rf)) { rev.get(&serde_json::to_string(&rf).unwrap()).copied() } else { None };
        if let Some(u) = u {
            if i == 0 && is_hand_move && g.c(u).zone == Zone::Hand {
                let same = canon(g.c(u).d.id);
                let mut s = vec![u];
                s.extend(g.players[seat as usize].hand.iter().copied().filter(|&x| x != u && canon(g.c(x).d.id) == same));
                slots.push(s);
            } else {
                slots.push(vec![u]);
            }
            continue;
        }
        if i == 0 && is_hand_move {
            let hand = g.players[seat as usize].hand.clone();
            let same: Vec<Uid> = match cid {
                Some(c) => {
                    let cc = canon(c);
                    hand.iter().copied().filter(|&x| refs[x as usize].is_some() && canon(g.c(x).d.id) == cc).collect()
                }
                None => vec![],
            };
            if !same.is_empty() {
                slots.push(vec![same[0]]);
                continue;
            }
            let Some(cid) = cid else {
                return res("unmatched", format!("card ({}) not found", val_str(&rf)), mapping);
            };
            // Python rebinds `hidden` here: from now on only these hand cards count as guessed
            hidden = hand.iter().copied().filter(|&x| refs[x as usize].is_none()).collect();
            if hidden.is_empty() {
                return res("unmatched", format!("{cid} not in hand and no hidden card to stand in"), mapping);
            }
            let u = hidden[0];
            let c = ensure_card(cid, &defs, &mut Vec::new());
            let d = reg::get(&canon(&c)).expect("registered card");
            g.cards[u as usize].d = d;
            refs[u as usize] = Some(if truthy(Some(&rf)) { rf.clone() } else { json!(format!("replay:{u}")) });
            slots.push(vec![u]);
            continue;
        }
        let zone: Vec<Uid> = if i == 0 {
            g.players[seat as usize].play.clone()
        } else {
            let mut z = g.players[1 - seat as usize].play.clone();
            z.extend(g.players[seat as usize].play.iter().copied());
            z
        };
        let same: Vec<Uid> = match cid {
            Some(c) => {
                let cc = canon(c);
                zone.into_iter().filter(|&x| canon(g.c(x).d.id) == cc).collect()
            }
            None => vec![],
        };
        if same.is_empty() {
            if i > 0 && kind != "challenge" && kind != "move" {
                continue;
            }
            return res("unmatched", format!("card {} ({}) not found", val_str(cidv), val_str(&rf)), mapping);
        }
        slots.push(same);
    }
    let uids: Vec<Uid> = slots.iter().map(|s| s[0]).collect();
    let legal = g.legal_actions();
    let want: &[&str] = match kind.as_str() {
        "ink" => &["ink"],
        "play" => &["play", "shift", "sing"],
        "shift" => &["shift"],
        "sing" => &["sing"],
        "quest" => &["quest"],
        "challenge" => &["challenge"],
        "boost" => &["boost"],
        "ability" => &["ability", "gen_ability"],
        "move" => &["move"],
        _ => &[],
    };
    let in_slot = |a: &Action, s: usize| -> bool {
        match (s, slots.get(s)) {
            (0, Some(sl)) => first_uid(a).map_or(false, |u| sl.contains(&u)),
            (1, Some(sl)) => second_uid(a).map_or(false, |u| sl.contains(&u)),
            _ => false,
        }
    };
    let mut cands: Vec<Action> = Vec::new();
    for a in legal.iter() {
        if !want.contains(&a.kind()) || slots.is_empty() || !in_slot(a, 0) {
            continue;
        }
        if (kind == "challenge" || kind == "move") && (slots.len() < 2 || !in_slot(a, 1)) {
            continue;
        }
        cands.push(a.clone());
    }
    if kind == "ability" && cands.is_empty() {
        cands = legal.iter().filter(|a| want.contains(&a.kind())).cloned().collect();
    }
    if kind == "ink" && cands.is_empty() && !uids.is_empty() {
        let c0 = canon(g.c(uids[0]).d.id);
        cands = legal
            .iter()
            .filter(|a| matches!(a, Action::Ink(u) if canon(g.c(*u).d.id) == c0))
            .cloned()
            .collect();
    }
    if cands.is_empty() {
        let mut why: Vec<String> = legal
            .iter()
            .filter(|a| !slots.is_empty() && in_slot(a, 0))
            .map(|a| a.kind().to_string())
            .collect();
        why.sort();
        why.dedup();
        unknown.extend(cards.iter().filter(|c| is_unknown(c)).map(|c| c.as_str().unwrap().to_string()));
        let cards_repr = repr(&Value::Array(cards.clone()));
        if !unknown.is_empty() {
            unknown.sort();
            unknown.dedup();
            return res(
                "unknown_card",
                format!("{kind} {cards_repr} not legal; the sim has no stats for {}", repr_strs(&unknown)),
                mapping,
            );
        }
        let w = if why.is_empty() { "nothing".to_string() } else { repr_strs(&why) };
        return res("illegal", format!("{kind} {cards_repr} not legal (sim allows {w} with this card)"), mapping);
    }
    let mut best: Option<Action> = None;
    let mut best_diffs: Option<Vec<String>> = None;
    for a in cands.iter().take(12) {
        let h = match do_on_copy(&g, a, [quick(), quick()]) {
            Ok(h) => h,
            Err(e) => return res("illegal", format!("sim crashed on {}: panic: {e}", a.kind()), mapping),
        };
        let d = compare_move(&sim_before, &sim_view(&h, &hidden), before, after);
        if best_diffs.as_ref().map_or(true, |b| d.len() < b.len()) {
            best = Some(a.clone());
            best_diffs = Some(d.clone());
        }
        if d.is_empty() {
            break;
        }
    }
    let mut best_diffs = best_diffs.unwrap();
    if !best_diffs.is_empty() {
        let mut hints: Vec<String> = Vec::new();
        let chosen: Vec<Value> = action.get("chosen").and_then(|c| c.as_array()).cloned().unwrap_or_default();
        for c in cards.iter().skip(1).chain(chosen.iter()) {
            if let Some(c) = c.as_str().filter(|s| !s.is_empty()) {
                let k = canon(c);
                if !hints.contains(&k) {
                    hints.push(k);
                }
            }
        }
        if kind == "ability" && !slots.is_empty() && !cands.iter().any(|a| in_slot(a, 0)) {
            let k = canon(cards[0].as_str().unwrap_or(""));
            if !hints.contains(&k) {
                hints.push(k);
            }
        }
        let hints = Rc::new(hints);
        let none: Rc<Vec<String>> = Rc::new(Vec::new());
        for a in cands.iter().take(3) {
            let probe = Rc::new(RefCell::new(Vec::new()));
            let _ = run_scripted(&g, a, vec![], probe.clone(), hints.clone());
            let alts = alt_scripts(&probe.borrow());
            let mut tries: Vec<(Script, Rc<Vec<String>>)> = Vec::new();
            if !hints.is_empty() {
                tries.push((vec![], hints.clone()));
                tries.extend(alts.iter().map(|s| (s.clone(), hints.clone())));
            }
            tries.extend(alts.into_iter().map(|s| (s, none.clone())));
            for (script, hint) in tries {
                let Some(h) = run_scripted(&g, a, script, Rc::new(RefCell::new(Vec::new())), hint) else { continue };
                let d = compare_move(&sim_before, &sim_view(&h, &hidden), before, after);
                if d.len() < best_diffs.len() {
                    best = Some(a.clone());
                    best_diffs = d.clone();
                }
                if d.is_empty() {
                    return res("ok", format!("{} (other choice)", a.kind()), mapping);
                }
            }
        }
    }
    if best_diffs.is_empty() {
        return res("ok", best.unwrap().kind(), mapping);
    }
    res("diverged", best_diffs.join("; "), mapping)
}

// --------------------------------------------------------------------------- building records
fn action_type(f: &Value) -> String {
    get_or(f, "actionType").and_then(|v| v.as_str()).unwrap_or("").to_string()
}

fn ref_or_id(r: &Value) -> Value {
    or2(r, "id", "cardId")
}

/// Python build_replay_game(path, sim): (game record, decisions).
pub fn build_replay_game(path: &std::path::Path, sim: bool) -> Result<(Value, Vec<Value>), String> {
    let rep = load_replay(path)?;
    let fname = path.file_name().map(|n| n.to_string_lossy().to_string()).unwrap_or_default();
    let gid = get_or(&rep, "gameId").cloned().unwrap_or_else(|| json!(format!("replay:{fname}")));
    // to_state of every snapshot (0: the base snapshot, k + 1: after frame k), worked out in one pass. Python
    // calls to_state afresh each time; its output only changes when a sim check registers a stand-in card, so
    // the states from snapshot `from` on are worked out again then.
    let mut states_at: Vec<Value> = Vec::new();
    let steps = replay_steps(&rep, 0, &mut |_, s| states_at.push(to_state(s)))?;
    let mut gen = reg::generation();
    let mut state_of = |i: usize, states_at: &mut Vec<Value>| -> Value {
        if gen != reg::generation() {
            gen = reg::generation();
            let _ = replay_steps(&rep, i, &mut |j, s| states_at[j] = to_state(s));
        }
        states_at[i].clone()
    };
    let mut undone: Vec<i64> = Vec::new();
    for s in steps.iter() {
        let t = action_type(&s.frame);
        if let Some(n) = t.strip_prefix("FREE_UNDO:") {
            if let Ok(n) = n.trim().parse::<i64>() {
                undone.push(n);
            }
        }
    }
    let logs = list(&rep, "logs");
    for line in logs {
        for r in list(line, "cardRefs") {
            let cid = ref_or_id(r);
            if let (Some(cid), Some(Value::String(name))) = (cid.as_str(), get(r, "name")) {
                if !cid.is_empty() && !name.is_empty() && !reg::in_cards(cid) && !reg::in_reprints(cid) {
                    alias_by_name_ref(cid, name);
                }
            }
        }
    }
    let mut decisions: Vec<Map<String, Value>> = Vec::new();
    let mut first_me: Option<i64> = None;
    let mut n_states = 0usize;
    let mut unknown_cards: Vec<String> = Vec::new();
    let mut seen: [BTreeMap<String, String>; 2] = [BTreeMap::new(), BTreeMap::new()];
    let mut last: Option<Value> = None;
    for k in 0..steps.len() {
        let st = &steps[k];
        let f = &st.frame;
        let sb = state_of(k, &mut states_at);
        let sa = state_of(k + 1, &mut states_at);
        if k + 1 == steps.len() {
            last = Some(sa.clone());
        }
        let mut j = k;
        while j + 1 < steps.len() && action_type(&steps[j + 1].frame).starts_with("RESPOND_TO_PROMPT") {
            j += 1;
        }
        let resolved = if j > k { state_of(j + 1, &mut states_at) } else { sa.clone() };
        let step_logs = |s: &Step| &logs[s.logs.0..s.logs.1];
        let mut chosen: Vec<Value> = Vec::new();
        for s2 in &steps[k + 1..j + 1] {
            for line in step_logs(s2) {
                if as_str(get(line, "message")).map_or(false, |m| m.contains("chose")) {
                    chosen.extend(list(line, "cardRefs").iter().map(ref_or_id));
                }
            }
        }
        n_states += 1;
        if first_me.is_none() {
            first_me = Some(int(get(&sb, "me")));
        }
        if let Some(Value::Object(m)) = get(&sb, "cards") {
            unknown_cards.extend(m.keys().cloned());
        }
        seen_cards(&sb, &mut seen);
        let t = action_type(f);
        let seq_undone = get(f, "seq").map_or(false, |s| undone.iter().any(|u| py_eq(&json!(u), s)));
        if seq_undone
            || ["FREE_UNDO", "UNDO", "RESPOND_TO_PROMPT", "GAME_FINISH", "CONCEDE"].iter().any(|p| t.starts_with(p))
        {
            continue;
        }
        let mut raw: Map<String, Value> = Map::new();
        let mut found = false;
        for key in ["action", "takenAction"] {
            if let Some(Value::Object(m)) = get(f, key) {
                raw = m.clone();
                found = true;
                break;
            }
        }
        if !found || raw.is_empty() {
            raw = f.as_object().cloned().unwrap_or_default();
            raw.insert("type".into(), json!(t));
        }
        if !raw.contains_key("player") {
            raw.insert("player".into(), get(f, "player").cloned().unwrap_or(Value::Null));
        }
        let mut a = action_from_duels(&Value::Object(raw));
        a.insert("source".into(), json!("replay"));
        if !chosen.is_empty() {
            a.insert("chosen".into(), Value::Array(chosen.iter().filter(|c| truthy(Some(c))).cloned().collect()));
        }
        let kind = a["kind"].as_str().unwrap_or("").to_string();
        if a["refs"].as_array().map_or(true, |r| r.is_empty()) {
            let fp = get(f, "player").cloned().unwrap_or(Value::Null);
            let lp = |l: &Value| get(l, "player").cloned().unwrap_or(Value::Null);
            let mut mine: Vec<&Value> = step_logs(st).iter().filter(|l| py_eq(&lp(l), &fp)).collect();
            if let Some(types) = log_types(&kind) {
                let own = |l: &Value| as_str(get(l, "type")).map_or(false, |t| types.contains(&t)) && py_eq(&lp(l), &fp);
                let mut typed: Vec<&Value> = mine.iter().copied().filter(|l| own(l)).take(1).collect();
                if typed.is_empty() {
                    'outer: for s2 in &steps[k + 1..j + 1] {
                        for l in step_logs(s2) {
                            if own(l) {
                                typed = vec![l];
                                break 'outer;
                            }
                        }
                    }
                    if !typed.is_empty() {
                        a.insert("named_by".into(), json!("answer log"));
                    }
                }
                mine = if !typed.is_empty() { typed } else if kind == "ability" { vec![] } else { mine };
            }
            let refs: Vec<&Value> = mine.iter().flat_map(|l| list(l, "cardRefs").iter()).collect();
            a.insert("names".into(), Value::Array(refs.iter().map(|r| get(r, "name").cloned().unwrap_or(Value::Null)).collect()));
            a.insert("cards".into(), Value::Array(refs.iter().map(|r| ref_or_id(r)).collect()));
            a.insert("refs".into(), Value::Array(refs.iter().map(|r| get(r, "instanceId").cloned().unwrap_or(Value::Null)).collect()));
            let seat = a["seat"].as_i64();
            if refs.is_empty() && kind == "ability" && matches!(seat, Some(0) | Some(1)) {
                let s = seat.unwrap() as usize;
                let pb = by_ref(&list(&sb, "players")[s], "play");
                let pa = by_ref(&list(&sa, "players")[s], "play");
                let gone: Vec<&(Value, &Value)> = pb.iter().filter(|(r, _)| !pa.iter().any(|(x, _)| x == r)).collect();
                if gone.len() == 1 {
                    a.insert("cards".into(), json!([get(gone[0].1, "id").cloned().unwrap_or(Value::Null)]));
                    a.insert("refs".into(), json!([gone[0].0.clone()]));
                    a.insert("names".into(), json!([null]));
                    a.insert("named_by".into(), json!("left play"));
                }
            }
        }
        let mut d = Map::new();
        d.insert("game_id".into(), gid.clone());
        d.insert("i".into(), json!(decisions.len()));
        d.insert("turn".into(), get(&sb, "turn").cloned().unwrap_or(Value::Null));
        d.insert("seat".into(), a["seat"].clone());
        d.insert("focus".into(), json!(py_eq(&a["seat"], get(&sb, "me").unwrap_or(&Value::Null))));
        d.insert("state".into(), Value::Null);
        d.insert("action".into(), Value::Null);
        if sim {
            let mut a2 = a.clone();
            a2.insert("source".into(), json!("duels"));
            if let Ok(dbg) = std::env::var("REPLAY_DEBUG") {
                if let Some((fp, i)) = dbg.rsplit_once(':') {
                    DEBUG.with(|d| d.set(fname.contains(fp) && i.parse() == Ok(decisions.len())));
                }
            }
            let r = sim_check(&sb, &a2, &resolved, decisions.len() as u64);
            DEBUG.with(|d| d.set(false));
            d.insert("sim_check".into(), json!(r.status));
            d.insert("sim_detail".into(), json!(r.detail));
            d.insert("sim_mapping".into(), json!(r.mapping));
        } else {
            d.insert("sim_check".into(), json!("skipped"));
            d.insert("sim_detail".into(), json!("sim check off"));
        }
        d["state"] = sb;
        d["action"] = Value::Object(a);
        decisions.push(d);
    }
    if let Some(l) = &last {
        seen_cards(l, &mut seen);
    }
    let me = first_me.unwrap_or(0);
    let winner = player_id(get(&rep, "winner")).map(|w| w - 1);
    for d in decisions.iter_mut() {
        if let (Some(w), Some(s)) = (winner, d["seat"].as_i64()) {
            if s == 0 || s == 1 {
                d.insert("won".into(), json!(s == w));
            }
        }
    }
    let null = Value::Null;
    let names = get(&rep, "playerNames").unwrap_or(&null);
    let mut players = Vec::new();
    for p in 0..2usize {
        let mut vals: Vec<String> = seen[p].values().cloned().collect();
        vals.sort();
        players.push(json!({
            "seat": p, "focus": p as i64 == me, "me": p as i64 == me,
            "name_hash": short_hash(get(names, &(p + 1).to_string())),
            "deck_seen": vals,
            "deck_label": deck_label(seen[p].values()),
        }));
    }
    let base = get(&rep, "baseSnapshot");
    let first = if truthy(base) {
        json!(get_or(base.unwrap(), "firstPlayer").map_or(1, |v| int(Some(v))) - 1)
    } else {
        Value::Null
    };
    unknown_cards.sort();
    unknown_cards.dedup();
    let mut simc: Map<String, Value> = Map::new();
    for d in decisions.iter() {
        let k = d["sim_check"].as_str().unwrap().to_string();
        let n = simc.get(&k).and_then(|v| v.as_i64()).unwrap_or(0);
        simc.insert(k, json!(n + 1));
    }
    let end = as_str(get(&rep, "victoryReason")).unwrap_or("").to_lowercase();
    let rec = json!({
        "schema": SCHEMA, "game_id": gid, "source": "replay", "pov": "replay",
        "files": [fname],
        "played_at": get_or(&rep, "createdAt").or_else(|| get(&rep, "startedAt")).cloned().unwrap_or(Value::Null),
        "players": players,
        "first": first,
        "winner": winner,
        "end_reason": if end.is_empty() { Value::Null } else { json!(end) },
        "turns": [1, get(&rep, "turnCount").cloned().unwrap_or(Value::Null)],
        "snapshots": n_states,
        "unknown_cards": unknown_cards,
        "quality": {"complete": winner.is_some(), "from_start": true, "has_result": winner.is_some(),
                    "result_conflict": false, "exact_moves": true, "decisions": decisions.len(),
                    "sim": simc},
    });
    Ok((rec, decisions.into_iter().map(Value::Object).collect()))
}

// --------------------------------------------------------------------------- duels.ink match history
/// Python history_queue: S14-BO1 / S14-BO3 / S14-QP, else duels.ink's queue_id, else None.
pub fn history_queue(h: &Value) -> Value {
    let season = as_str(get_or(h, "season_name")).unwrap_or("");
    let q = as_str(get_or(h, "queue_id")).unwrap_or("");
    if q == "quick-play-core-set14" {
        return json!("S14-QP");
    }
    if season.contains("Set 14") && !format!("{season}{q}").to_lowercase().contains("infinity") {
        let f = match get_or(h, "match_format") {
            Some(Value::String(s)) => s.to_uppercase(),
            Some(v) => v.to_string().to_uppercase(),
            None => "BO1".into(),
        };
        return json!(format!("S14-{f}"));
    }
    if q.is_empty() {
        Value::Null
    } else {
        json!(q)
    }
}

/// Python load_history: {replay file name or game id: entry} from every match-history.json under folder.
pub fn load_history(folder: &std::path::Path) -> std::collections::HashMap<String, Value> {
    let mut out = std::collections::HashMap::new();
    let mut paths = Vec::new();
    walk(folder, &mut |p| {
        if p.file_name().map_or(false, |n| n == "match-history.json") {
            paths.push(p.to_path_buf());
        }
    });
    paths.sort();
    for p in paths {
        let Ok(text) = std::fs::read_to_string(&p) else { continue };
        let Ok(Value::Array(entries)) = serde_json::from_str::<Value>(&text) else { continue };
        for h in entries {
            let Some(gid) = get_or(&h, "game_id").cloned() else { continue };
            if !h.is_object() {
                continue;
            }
            if let Some(Value::String(f)) = get_or(&h, "replay_filename") {
                out.insert(f.clone(), h.clone());
            }
            let key = match gid {
                Value::String(s) => s,
                other => other.to_string(),
            };
            out.entry(key).or_insert(h);
        }
    }
    out
}

/// Files under a folder, recursively (skipping hidden names, like Python's glob).
pub fn walk(dir: &std::path::Path, f: &mut dyn FnMut(&std::path::Path)) {
    let Ok(rd) = std::fs::read_dir(dir) else { return };
    for e in rd.flatten() {
        let p = e.path();
        if e.file_name().to_string_lossy().starts_with('.') {
            continue;
        }
        // the entry's own type (no extra stat per file: slow on network and VM-shared folders)
        let is_dir = e.file_type().map_or(false, |t| if t.is_symlink() { p.is_dir() } else { t.is_dir() });
        if is_dir {
            walk(&p, f);
        } else {
            f(&p);
        }
    }
}

pub fn history_for<'a>(history: &'a std::collections::HashMap<String, Value>, name: &str) -> Option<&'a Value> {
    history.get(name).or_else(|| history.get(name.split("_p").next().unwrap_or(name)))
}

/// Python apply_history: fill a replay record's format, first player, ratings and own deck from match history.
pub fn apply_history(rec: &mut Value, h: &Value) {
    let me = get_or(h, "your_player").map_or(0, |v| int(Some(v))) - 1;
    rec["queue"] = history_queue(h);
    rec["ranked"] = get(h, "ranked").cloned().unwrap_or(Value::Null);
    if me != 0 && me != 1 {
        return;
    }
    let (me, opp) = (me as usize, 1 - me as usize);
    for p in 0..2 {
        rec["players"][p]["focus"] = json!(p == me);
        rec["players"][p]["me"] = json!(p == me);
    }
    if let Some(Value::Bool(wf)) = get(h, "went_first") {
        rec["first"] = json!(if *wf { me } else { opp });
    }
    let g = |k: &str| get(h, k).cloned().unwrap_or(Value::Null);
    rec["players"][me]["rating"] = g("mmr_before");
    rec["players"][opp]["rating"] = g("opp_mmr_before");
    rec["players"][me]["colors"] = g("your_deck_colors");
    rec["players"][opp]["colors"] = g("opp_deck_colors");
    if truthy(get(h, "your_decklist")) {
        let mut dl = Map::new();
        for c in list(h, "your_decklist") {
            if let Some(id) = get_or(c, "cardId") {
                let key = match id {
                    Value::String(s) => s.clone(),
                    other => other.to_string(),
                };
                dl.insert(key, get(c, "count").cloned().unwrap_or(json!(1)));
            }
        }
        rec["players"][me]["decklist"] = Value::Object(dl);
    }
    let r: Vec<f64> = ["mmr_before", "opp_mmr_before"]
        .iter()
        .filter_map(|k| match get(h, k) {
            Some(Value::Number(n)) => n.as_f64(),
            Some(Value::Bool(b)) => Some(*b as i64 as f64),
            _ => None,
        })
        .collect();
    rec["average_elo"] = if r.len() == 2 { json!(((r[0] + r[1]) / 2.0).round_ties_even() as i64) } else { Value::Null };
    let mut hist = Map::new();
    for k in ["queue_id", "season_name", "match_format", "mode", "result", "end_reason", "went_first", "your_player", "turns"] {
        hist.insert(k.into(), g(k));
    }
    rec["history"] = Value::Object(hist);
}

//! Deep principles: five soft pieces about time, each with its own weight (`DeepCfg`), all off by default.
//! Nothing here is a hard rule: every piece is a nudge on the bot's move scores (`logits`, in nats = lore x weight),
//! a term the search can add to its leaf (`position`, in lore), a price inside `evaluate` (the engine value) or a
//! filter on which card to ink (`filter_inks`, which never removes the last choice).
//!
//!   hand    The opponent's hand is a threat. From the cards they could hold (their unseen cards: hand and deck
//!           together, never which of them is in hand), the chance they hold an answer that reaches each of our
//!           characters next turn, and the chance they hold a board wipe. A character they can probably remove
//!           anyway banks its lore now (holding it back protects nothing), and a board already wide enough is not
//!           widened into a likely wipe.
//!   safe    Deterrence. Only exerted characters can be challenged, so a quester that one of the other side's
//!           characters banishes for free is pinned: it scores once and dies. Each side has a full lore rate
//!           (everything quests) and a safe one. Developing a character that pins their questers is credited,
//!           losing our only pinner in a trade is charged, and the leaf's race clock uses the effective rates.
//!   par     A held answer has option value. A removal card's par is the expected best target it meets in the
//!           next two turns, from the characters left in their list. Spending it on a target worth less costs the
//!           difference, less so the shorter their clock; an answer above par is kept out of the inkwell.
//!   role    Who is the beatdown, from the matchup: the long-game edge of our list against theirs
//!           (lorcana/data/role_table.json). The control side trades and keeps its characters home when they are
//!           threatened; the beatdown quests.
//!   engine  A character is worth what it does each turn it lives. Cards whose cost is not explained by their
//!           stats and whose text keeps working (whenever, each turn, exert abilities, discounts, singers) get an
//!           engine value, added to `evaluate` (so removal targets and trades see it) and to challenge scores.
//!
//! Hidden information: the only hidden cards read are the opponent's unseen cards as one pool (hand not known to
//! us + deck), exactly what the search redeals, so every number is the same on a redealt copy
//! (tests/deep.rs checks it). Their list is taken as known, as in the search.

use std::cell::{Cell, RefCell};
use std::collections::HashMap;
use std::sync::OnceLock;

use serde::{Deserialize, Serialize};

use super::fundamentals as fd;
use super::greedy;
use super::matchup::META_DECKS;
use crate::abilities as ab;
use crate::cards::{self, CardDef, CardType};
use crate::game::{Action, Game, WIN_LORE};
use crate::state::{Uid, Zone};

#[derive(Clone, Copy, Debug, Default, PartialEq, Serialize, Deserialize)]
#[serde(default)]
pub struct DeepCfg {
    pub hand: f64,
    pub safe: f64,
    pub par: f64,
    pub role: f64,
    pub engine: f64,
}

pub const PIECES: [&str; 5] = ["hand", "safe", "par", "role", "engine"];

impl DeepCfg {
    pub fn all() -> Self {
        DeepCfg { hand: 1.0, safe: 1.0, par: 1.0, role: 1.0, engine: 1.0 }
    }
    pub fn any(&self) -> bool {
        self.hand != 0.0 || self.safe != 0.0 || self.par != 0.0 || self.role != 0.0 || self.engine != 0.0
    }
    fn set(&mut self, k: &str, v: f64) -> bool {
        match k {
            "hand" => self.hand = v,
            "safe" => self.safe = v,
            "par" => self.par = v,
            "role" => self.role = v,
            "engine" => self.engine = v,
            _ => return false,
        }
        true
    }
    /// "" = every piece at weight 1; "hand;par" = only those at 1; "hand=2;par=0.5" = those weights.
    pub fn parse(s: &str) -> Option<Self> {
        if s.is_empty() {
            return Some(Self::all());
        }
        let mut c = DeepCfg::default();
        for part in s.split(';') {
            let (k, v) = match part.split_once('=') {
                Some((k, v)) => (k, v.parse().ok()?),
                None => (part, 1.0),
            };
            if !c.set(k, v) {
                return None;
            }
        }
        Some(c)
    }
}

// ------------------------------------------------------------------ what a card does, read from its text

/// A way a card removes a character.
#[derive(Clone, Debug, PartialEq)]
pub struct Answer {
    /// damage dealt; 99 = banish or bounce; -1 = as many as its player has characters in play
    pub dmg: i32,
    /// hits every opposing character
    pub wipe: bool,
    pub damaged_only: bool,
    pub max_str: Option<i32>,
    pub min_str: Option<i32>,
    pub max_cost: Option<i32>,
    pub bounce: bool,
}

#[derive(Clone, Debug, Default)]
pub struct CardInfo {
    pub answers: Vec<Answer>,
    /// ink of the card's cost that its stats don't explain, when its text keeps working while it is in play
    pub engine: f64,
}

/// The number that ends `s` ("deal 3" -> 3).
fn num_before(s: &str) -> Option<i32> {
    let t = s.trim_end();
    let digits: String = t.chars().rev().take_while(|c| c.is_ascii_digit()).collect::<Vec<_>>().into_iter().rev().collect();
    digits.parse().ok()
}

fn limit(rest: &str, tail: &str) -> Option<i32> {
    let i = rest.find(tail)?;
    num_before(&rest[..i])
}

/// Does the text after "chosen " name a character the opponent owns (or any character)?
fn names_their_character(rest: &str) -> bool {
    let r = rest.trim_start_matches("opposing ").trim_start_matches("damaged ").trim_start_matches("opposing ");
    if !r.starts_with("character") {
        return false;
    }
    let r = &r["character".len()..];
    !(r.starts_with(" of yours") || r.starts_with("s of yours") || r.starts_with(" named") || r.starts_with(" with evasive")
        || r.starts_with(" with singer") || r.starts_with(" who "))
}

fn clause(rest: &str) -> &str {
    let end = rest.find(|c| c == '.' || c == ';').unwrap_or(rest.len());
    &rest[..end]
}

fn parse_answers(text: &str) -> Vec<Answer> {
    let t = text.to_ascii_lowercase();
    let mut out: Vec<Answer> = vec![];
    let base = |dmg: i32| Answer { dmg, wipe: false, damaged_only: false, max_str: None, min_str: None, max_cost: None, bounce: false };
    // board wipes
    for key in ["each opposing character", "each opposing damaged character", "all opposing damaged characters", "all opposing characters"] {
        if let Some(i) = t.find(key) {
            let before = &t[..i];
            let damaged = key.contains("damaged");
            let sentence_start = before.rfind('.').map(|j| j + 1).unwrap_or(0);
            let sent = &before[sentence_start..];
            let dmg = if sent.contains("banish") {
                Some(99)
            } else if let Some(j) = sent.rfind(" damage") {
                num_before(&sent[..j])
            } else {
                None
            };
            if let Some(dmg) = dmg {
                out.push(Answer { wipe: true, damaged_only: damaged, ..base(dmg) });
            }
        }
    }
    if t.contains("banish all characters") {
        out.push(Answer { wipe: true, ..base(99) });
    }
    // damage to one character
    let mut from = 0;
    while let Some(i) = t[from..].find("damage to chosen ") {
        let at = from + i;
        let rest = &t[at + "damage to chosen ".len()..];
        if names_their_character(rest) {
            let c = clause(rest);
            let dmg = match num_before(&t[..at]) {
                Some(n) => Some(n),
                None if c.contains("equal to the number of characters you have") => Some(-1),
                None => None,
            };
            if let Some(dmg) = dmg {
                out.push(Answer { damaged_only: rest.starts_with("damaged") || rest.starts_with("opposing damaged"), ..base(dmg) });
            }
        }
        from = at + 1;
    }
    // banish one character
    from = 0;
    while let Some(i) = t[from..].find("banish chosen ") {
        let at = from + i;
        let rest = &t[at + "banish chosen ".len()..];
        // "banish chosen character of yours to ..." is a cost, and the clause before a "to banish chosen" is too
        if names_their_character(rest) {
            let c = clause(rest);
            out.push(Answer {
                damaged_only: rest.starts_with("damaged") || rest.starts_with("opposing damaged"),
                max_str: limit(c, " {s} or less"),
                min_str: limit(c, " {s} or more"),
                max_cost: c.find("cost ").and_then(|_| limit(c, " or less")).filter(|_| !c.contains("{s} or less")),
                ..base(99)
            });
        }
        from = at + 1;
    }
    // return one character to its player's hand
    from = 0;
    while let Some(i) = t[from..].find("return chosen ") {
        let at = from + i;
        let rest = &t[at + "return chosen ".len()..];
        let c = clause(rest);
        if c.contains("to their player's hand") && c.contains("character") && !c.contains("of yours") {
            out.push(Answer {
                damaged_only: rest.starts_with("damaged"),
                max_str: limit(c, " {s} or less"),
                max_cost: if c.contains("cost ") && !c.contains("{s} or less") { limit(c, " or less") } else { None },
                bounce: true,
                ..base(99)
            });
        }
        from = at + 1;
    }
    out
}

/// Cost of a character with these stats and no text (least squares over the 228 characters with no abilities).
fn vanilla_cost(d: &CardDef) -> f64 {
    0.44 * d.strength as f64 + 0.45 * d.willpower as f64 + 0.73 * d.lore as f64 - 0.99
}

fn engine_of(d: &CardDef) -> f64 {
    if d.ctype != CardType::Character {
        return 0.0;
    }
    let mut recurring = d.singer.is_some() || d.support;
    for a in d.abilities.iter() {
        let t = a.to_ascii_lowercase();
        if t.contains("whenever ") || t.contains("at the start of your turn") || t.contains("at the end of your turn")
            || t.contains("{e}") || t.contains("your other ") || t.contains("less to play") || t.contains("once per turn")
            || t.contains("once during your turn")
        {
            recurring = true;
        }
    }
    if !recurring {
        return 0.0;
    }
    (d.cost as f64 - vanilla_cost(d)).clamp(0.0, 4.0)
}

fn info_table() -> &'static Vec<CardInfo> {
    static T: OnceLock<Vec<CardInfo>> = OnceLock::new();
    T.get_or_init(|| {
        cards::db()
            .cards
            .iter()
            .map(|d| {
                let mut answers = vec![];
                for a in d.abilities.iter() {
                    answers.extend(parse_answers(a));
                }
                CardInfo { answers, engine: engine_of(d) }
            })
            .collect()
    })
}

static NONE: CardInfo = CardInfo { answers: vec![], engine: 0.0 };

/// What the card does, from its text (cards added after start-up have none).
pub fn info(d: &CardDef) -> &'static CardInfo {
    info_table().get(d.idx as usize).unwrap_or(&NONE)
}

pub fn engine(d: &CardDef) -> f64 {
    info(d).engine
}

// ------------------------------------------------------------------ the engine weight evaluate reads

thread_local! {
    static ENGINE_W: Cell<f64> = const { Cell::new(0.0) };
}

/// The weight of the engine value in `eval::evaluate` on this thread: each bot sets its own before it decides.
pub fn engine_w() -> f64 {
    ENGINE_W.with(|c| c.get())
}

pub fn set_engine_w(w: f64) {
    ENGINE_W.with(|c| c.set(w));
}

// ------------------------------------------------------------------ the cards they could hold

/// 1 - C(n - k, d) / C(n, d): the chance that d cards out of n hold at least one of k.
pub fn hold_prob(n: i32, k: i32, d: i32) -> f64 {
    if k <= 0 || d <= 0 || n <= 0 {
        return 0.0;
    }
    if k + d > n {
        return 1.0;
    }
    let mut miss = 1.0;
    for i in 0..d {
        miss *= (n - k - i) as f64 / (n - i) as f64;
    }
    1.0 - miss
}

fn remaining(g: &Game, u: Uid) -> i32 {
    ab::willpower(g, u) - g.c(u).damage
}

/// Could this answer, cast by a player with `caster_chars` characters, remove u as it stands?
pub fn reaches(g: &Game, a: &Answer, u: Uid, caster_chars: i32) -> bool {
    let c = g.c(u);
    if !a.wipe && ab::has_ward(g, u) {
        return false;
    }
    if a.damaged_only && !a.wipe && c.damage == 0 {
        return false;
    }
    let s = ab::strength(g, u, false);
    if a.max_str.is_some_and(|m| s > m) || a.min_str.is_some_and(|m| s < m) || a.max_cost.is_some_and(|m| c.d.cost > m) {
        return false;
    }
    match a.dmg {
        99 => true,
        -1 => (caster_chars - ab::resist(g, u)).max(0) >= remaining(g, u),
        n => (n - ab::resist(g, u)).max(0) >= remaining(g, u),
    }
}

/// Could this answer remove a fresh copy of d?
fn reaches_def(a: &Answer, d: &CardDef, caster_chars: i32) -> bool {
    if (!a.wipe && d.ward) || a.damaged_only {
        return false;
    }
    if a.max_str.is_some_and(|m| d.strength > m) || a.min_str.is_some_and(|m| d.strength < m) || a.max_cost.is_some_and(|m| d.cost > m) {
        return false;
    }
    match a.dmg {
        99 => true,
        -1 => (caster_chars - d.resist).max(0) >= d.willpower,
        n => (n - d.resist).max(0) >= d.willpower,
    }
}

/// One card the opponent could hold (or holds, when we saw it go to their hand).
struct PoolCard {
    d: &'static CardDef,
    count: i32,
    known: bool,
}

/// Their unseen cards as one pool, and what they can cast next turn.
struct Pool {
    cards: Vec<PoolCard>,
    /// unseen cards (hidden hand + deck)
    n: i32,
    /// hidden hand cards, plus their next draw
    draws: i32,
    ink_next: i32,
    best_singer: i32,
    their_chars: i32,
}

impl Pool {
    fn new(g: &Game, p: u8) -> Pool {
        let o = Game::opp(p);
        let op = g.pl(o);
        let mut counts: HashMap<u16, (i32, i32)> = HashMap::new();
        let mut hidden = 0;
        for &u in op.hand.iter() {
            let e = counts.entry(g.c(u).d.idx).or_insert((0, 0));
            if op.known_hand.contains(u) {
                e.1 += 1;
            } else {
                e.0 += 1;
                hidden += 1;
            }
        }
        for &u in op.deck.iter() {
            counts.entry(g.c(u).d.idx).or_insert((0, 0)).0 += 1;
        }
        let mut cards_v: Vec<PoolCard> = vec![];
        let mut n = 0;
        let mut keys: Vec<u16> = counts.keys().copied().collect();
        keys.sort_unstable();
        for k in keys {
            let (unseen, known) = counts[&k];
            n += unseen;
            if unseen > 0 {
                cards_v.push(PoolCard { d: cards::card(k), count: unseen, known: false });
            }
            if known > 0 {
                cards_v.push(PoolCard { d: cards::card(k), count: known, known: true });
            }
        }
        let their = g.chars(o);
        let best_singer = their.iter().map(|&u| ab::singer_value(g, u)).max().unwrap_or(0);
        Pool {
            cards: cards_v,
            n,
            draws: hidden + if op.deck.is_empty() { 0 } else { 1 },
            ink_next: op.inkwell.len() as i32 + 1,
            best_singer,
            their_chars: their.len() as i32,
        }
    }

    fn castable(&self, d: &CardDef) -> bool {
        d.cost <= self.ink_next || (d.song && d.cost <= self.best_singer)
    }

    /// The chance they remove u next turn with a card from hand: (any answer, a board wipe).
    fn kill_prob(&self, g: &Game, u: Uid) -> (f64, f64) {
        let (mut k, mut k_half, mut kw, mut kw_half) = (0, 0, 0, 0);
        let (mut sure, mut sure_w) = (false, false);
        for pc in self.cards.iter() {
            if !self.castable(pc.d) {
                continue;
            }
            let inf = info(pc.d);
            // a character's own "when you play" answer adds a body first
            let caster = self.their_chars + if pc.d.ctype == CardType::Character { 1 } else { 0 };
            // the answer that reaches u; a wipe of damaged characters only when nothing else does
            let hits: Vec<&Answer> = inf.answers.iter().filter(|a| reaches(g, a, u, caster)).collect();
            let Some(a) = hits.iter().find(|a| !(a.wipe && a.damaged_only)).or(hits.first()).copied() else { continue };
            // a wipe of damaged characters needs its ping first: half a threat to an undamaged character
            let half = a.wipe && a.damaged_only && g.c(u).damage == 0;
            if pc.known {
                if !half {
                    sure = true;
                    sure_w |= a.wipe;
                }
                continue;
            }
            if half {
                k_half += pc.count;
                kw_half += pc.count;
            } else {
                k += pc.count;
                if a.wipe {
                    kw += pc.count;
                }
            }
        }
        let join = |sure: bool, k: i32, k_half: i32| -> f64 {
            if sure {
                return 1.0;
            }
            let full = hold_prob(self.n, k, self.draws);
            let half = 0.5 * hold_prob(self.n, k_half, self.draws);
            1.0 - (1.0 - full) * (1.0 - half)
        };
        (join(sure, k, k_half), join(sure_w, kw, kw_half))
    }
}

// ------------------------------------------------------------------ deterrence: full and safe lore rates

fn quester(g: &Game, u: Uid) -> bool {
    ab::can_quest(g, u) && !ab::has_reckless(g, u) && ab::lore_value(g, u) > 0
}

fn location_lore(g: &Game, q: u8) -> i32 {
    g.pl(q).play.iter().filter(|&&u| g.c(u).d.ctype == CardType::Location).map(|&u| ab::lore_value(g, u).max(0)).sum()
}

/// (full, safe) lore per turn of q's board: safe leaves out the questers the other side banishes for free.
pub fn rates(g: &Game, q: u8) -> (i32, i32) {
    let loc = location_lore(g, q);
    let (mut full, mut safe) = (loc, loc);
    for u in g.chars(q) {
        if !quester(g, u) {
            continue;
        }
        let lv = ab::lore_value(g, u);
        full += lv;
        if !fd::threatened(g, u, 0) {
            safe += lv;
        }
    }
    (full, safe)
}

/// A pinned quester still scores once before it dies: it counts for this share of its lore.
const PINNED_SHARE: f64 = 0.4;

fn eff_rate(full: i32, safe: i32) -> f64 {
    safe as f64 + PINNED_SHARE * (full - safe) as f64
}

fn clock_of(lore: i32, rate: f64) -> f64 {
    let need = (WIN_LORE - lore).max(0) as f64;
    if need == 0.0 {
        0.0
    } else if rate <= 0.0 {
        12.0
    } else {
        (need / rate).ceil().min(12.0)
    }
}

/// q's turns to 20 at its effective rate (pinned questers count for a share).
pub fn eff_clock(g: &Game, q: u8) -> f64 {
    let (f, s) = rates(g, q);
    clock_of(g.pl(q).lore, eff_rate(f, s))
}

// ------------------------------------------------------------------ role: the long-game edge of the matchup

fn role_table() -> &'static HashMap<String, HashMap<String, f64>> {
    static T: OnceLock<HashMap<String, HashMap<String, f64>>> = OnceLock::new();
    T.get_or_init(|| {
        let v: serde_json::Value = serde_json::from_str(include_str!("../../../lorcana/data/role_table.json")).unwrap_or_default();
        let mut out = HashMap::new();
        if let Some(m) = v.as_object() {
            for (k, row) in m {
                if k.starts_with('_') {
                    continue;
                }
                if let Some(r) = row.as_object() {
                    out.insert(k.clone(), r.iter().filter_map(|(a, b)| b.as_f64().map(|x| (a.clone(), x))).collect());
                }
            }
        }
        out
    })
}

fn meta_lists() -> &'static Vec<(&'static str, HashMap<u16, i32>)> {
    static T: OnceLock<Vec<(&'static str, HashMap<u16, i32>)>> = OnceLock::new();
    T.get_or_init(|| {
        META_DECKS
            .iter()
            .filter_map(|&name| {
                let ids = cards::deck(name)?;
                let mut m = HashMap::new();
                for i in ids {
                    *m.entry(i).or_insert(0) += 1;
                }
                Some((name, m))
            })
            .collect()
    })
}

thread_local! {
    static LIST_CACHE: RefCell<HashMap<u64, Option<&'static str>>> = RefCell::new(HashMap::new());
}

/// The known list closest to q's 60 cards (40+ cards shared), or None.
pub fn list_of(g: &Game, q: u8) -> Option<&'static str> {
    let pl = g.pl(q);
    let mut have: HashMap<u16, i32> = HashMap::new();
    let mut key = 0u64;
    for zone in [&pl.deck, &pl.hand, &pl.play, &pl.discard, &pl.inkwell] {
        for &u in zone.iter() {
            let i = g.c(u).d.idx;
            *have.entry(i).or_insert(0) += 1;
            key = key.wrapping_add((i as u64 + 1).wrapping_mul(0x9E3779B97F4A7C15));
            for &x in g.c(u).under.iter() {
                let j = g.c(x).d.idx;
                *have.entry(j).or_insert(0) += 1;
                key = key.wrapping_add((j as u64 + 1).wrapping_mul(0x9E3779B97F4A7C15));
            }
        }
    }
    if let Some(v) = LIST_CACHE.with(|c| c.borrow().get(&key).copied()) {
        return v;
    }
    let mut best: Option<(&'static str, i32)> = None;
    for (name, list) in meta_lists().iter() {
        let shared: i32 = list.iter().map(|(i, n)| (*n).min(have.get(i).copied().unwrap_or(0))).sum();
        if best.map_or(true, |b| shared > b.1) {
            best = Some((name, shared));
        }
    }
    let v = best.filter(|b| b.1 >= 40).map(|b| b.0);
    LIST_CACHE.with(|c| c.borrow_mut().insert(key, v));
    v
}

/// The long-game edge of p's list against the opponent's, in [-1, 1]: > 0 = p has inevitability (play control),
/// < 0 = p is the beatdown. 0 when either list is not in the table.
pub fn role_edge(g: &Game, p: u8) -> f64 {
    let (Some(me), Some(them)) = (list_of(g, p), list_of(g, Game::opp(p))) else { return 0.0 };
    role_table().get(me).and_then(|r| r.get(them)).copied().unwrap_or(0.0).clamp(-1.0, 1.0)
}

// ------------------------------------------------------------------ worth and par

fn turns_left(g: &Game, owner: u8) -> f64 {
    fd::HORIZON.min(fd::clock(g, Game::opp(owner)).max(1) as f64)
}

/// A character's worth in lore: its lore over the turns it has, the card, and its engine value.
fn worth(g: &Game, u: Uid, engine_w: f64) -> f64 {
    let c = g.c(u);
    ab::lore_value(g, u) as f64 * turns_left(g, c.owner) + fd::CARD + engine_w * 0.5 * engine(c.d)
}

fn worth_def(d: &CardDef, engine_w: f64) -> f64 {
    d.lore as f64 * fd::HORIZON + fd::CARD + engine_w * 0.5 * engine(d)
}

/// The expected best target one of our answers meets in the next two turns, from the characters they could play.
fn par_of(pool: &Pool, answers: &[Answer], my_chars: i32, engine_w: f64) -> f64 {
    let mut cand: Vec<(f64, f64)> = vec![];
    for pc in pool.cards.iter() {
        if pc.d.ctype != CardType::Character || pc.d.cost > pool.ink_next + 1 {
            continue;
        }
        if !answers.iter().any(|a| !a.wipe && reaches_def(a, pc.d, my_chars)) {
            continue;
        }
        let prob = if pc.known { 1.0 } else { hold_prob(pool.n, pc.count, pool.draws + 1) };
        cand.push((worth_def(pc.d, engine_w), prob));
    }
    cand.sort_by(|a, b| b.0.partial_cmp(&a.0).unwrap_or(std::cmp::Ordering::Equal));
    let (mut par, mut none_better) = (0.0, 1.0);
    for (v, pr) in cand {
        par += none_better * pr * v;
        none_better *= 1.0 - pr;
    }
    par
}

fn targeted(d: &CardDef) -> bool {
    info(d).answers.iter().any(|a| !a.wipe)
}

/// The game after move a, effect choices by the greedy rules (None if the move fails).
fn after(g: &Game, a: &Action) -> Option<Game> {
    let mut h = g.clone_with([greedy::quick(), greedy::quick()]);
    h.do_action(a).ok()?;
    Some(h)
}

fn is_char(g: &Game, u: Uid) -> bool {
    g.c(u).d.ctype == CardType::Character
}

// ------------------------------------------------------------------ the pieces as move nudges

/// What the pieces need to know about the position, once per decision.
pub struct Ctx {
    cfg: DeepCfg,
    pool: Option<Pool>,
    edge: f64,
    /// the opponent's turns to 20 at its effective rate
    t_op: f64,
    /// how much patience the position affords: 0 when they are two turns from winning, 1 from five turns out
    patience: f64,
}

impl Ctx {
    pub fn new(g: &Game, p: u8, cfg: DeepCfg) -> Ctx {
        let o = Game::opp(p);
        let pool = if cfg.hand != 0.0 || cfg.par != 0.0 { Some(Pool::new(g, p)) } else { None };
        let edge = if cfg.role != 0.0 || cfg.par != 0.0 { role_edge(g, p) } else { 0.0 };
        let t_op = eff_clock(g, o);
        Ctx { cfg, pool, edge, t_op, patience: ((t_op - 2.0) / 3.0).clamp(0.0, 1.0) }
    }

    /// The price of spending the answer `card` on the best character it removes in h (the game after the move).
    fn below_par(&self, g: &Game, p: u8, card: Uid, h: &Game) -> f64 {
        let Some(pool) = &self.pool else { return 0.0 };
        let o = Game::opp(p);
        let ew = self.cfg.engine;
        let lost: Vec<Uid> = g.chars(o).into_iter().filter(|&u| h.c(u).zone != Zone::Play).collect();
        if lost.is_empty() {
            return 0.0;
        }
        let now = lost.iter().map(|&u| worth(g, u, ew)).fold(0.0, f64::max) + 0.5 * (lost.len() as f64 - 1.0);
        let par = par_of(pool, &info(g.c(card).d).answers, g.chars(p).len() as i32, ew);
        // more answers in hand: each one is less precious; the control side waits longer
        let held = g.pl(p).hand.iter().filter(|&&u| u != card && targeted(g.c(u).d)).count();
        let spare = if held >= 1 { 0.6 } else { 1.0 };
        ((par - now).max(0.0) * self.patience * spare * (1.0 + 0.5 * self.edge)).min(4.0)
    }
}

/// The pieces' nudges for the legal moves, in nats.
pub fn logits(g: &Game, p: u8, actions: &[Action], cfg: &DeepCfg) -> Vec<f64> {
    let ctx = Ctx::new(g, p, *cfg);
    let o = Game::opp(p);
    let me_lore = g.pl(p).lore;
    let (_, safe_op0) = rates(g, o);
    let my_n = g.chars(p).len();
    let their_n = g.chars(o).len();
    // our characters a wipe they could hold would take
    let mut wipe_p = 0.0f64;
    let mut in_reach = 0usize;
    if cfg.hand != 0.0 {
        if let Some(pool) = &ctx.pool {
            for u in g.chars(p) {
                let (_, w) = pool.kill_prob(g, u);
                if w > 0.0 {
                    in_reach += 1;
                    wipe_p = wipe_p.max(w);
                }
            }
        }
    }
    let mut out = Vec::with_capacity(actions.len());
    for a in actions {
        let mut s = 0.0f64;
        match a {
            Action::Quest(u) => {
                let u = *u;
                let lv = ab::lore_value(g, u);
                if lv > 0 && me_lore + lv < WIN_LORE {
                    let pinned = fd::threatened(g, u, 0);
                    if cfg.hand != 0.0 {
                        // they can probably remove it whether it quests or not: bank the lore
                        if let Some(pool) = &ctx.pool {
                            let (k, _) = pool.kill_prob(g, u);
                            s += cfg.hand * lv as f64 * k * if pinned { 1.0 } else { 0.4 };
                        }
                    }
                    if cfg.role != 0.0 {
                        if ctx.edge > 0.0 && pinned {
                            s -= cfg.role * ctx.edge * 0.5 * lv as f64;
                        } else if ctx.edge < 0.0 {
                            s += cfg.role * -ctx.edge * 0.3 * lv as f64;
                        }
                    }
                }
            }
            Action::Challenge(att, tgt) => {
                let (att, tgt) = (*att, *tgt);
                if is_char(g, tgt) {
                    let k = fd::kills(g, att, tgt, 0, true);
                    let back = (ab::challenge_damage(g, tgt, false) - ab::resist(g, att)).max(0);
                    let dies = back >= remaining(g, att);
                    if cfg.safe != 0.0 && dies {
                        // the questers only this attacker pins go free
                        let freed: i32 = g
                            .chars(o)
                            .into_iter()
                            .filter(|&v| v != tgt && quester(g, v) && fd::threats(g, v, 0) == [att])
                            .map(|v| ab::lore_value(g, v))
                            .sum();
                        s -= cfg.safe * (1.0 - PINNED_SHARE) * freed as f64;
                    }
                    if cfg.engine != 0.0 && k {
                        s += cfg.engine * 0.5 * engine(g.c(tgt).d);
                    }
                    if cfg.role != 0.0 {
                        let lt = ab::lore_value(g, tgt);
                        if ctx.edge > 0.0 && k && !dies {
                            s += cfg.role * ctx.edge * 0.5 * (1.0 + lt as f64);
                        } else if ctx.edge < 0.0 && g.is_dry(att) && quester(g, att) {
                            s -= cfg.role * -ctx.edge * 0.3 * ab::lore_value(g, att) as f64;
                        }
                    }
                }
            }
            Action::Play(u) | Action::Shift(u, ..) | Action::Sing(u, _) => {
                let u = *u;
                let d = g.c(u).d;
                let body = d.ctype == CardType::Character;
                let answer = cfg.par != 0.0 && ctx.patience > 0.0 && targeted(d);
                let pins = cfg.safe != 0.0 && body && safe_op0 > 0;
                let h = if answer || pins { after(g, a) } else { None };
                if let Some(h) = &h {
                    if answer {
                        s -= cfg.par * ctx.below_par(g, p, u, h);
                    }
                    if pins {
                        // their questers this character pins from next turn
                        let (_, safe_op1) = rates(h, o);
                        let pinned = (safe_op0 - safe_op1).max(0) as f64;
                        s += cfg.safe * (1.0 - PINNED_SHARE) * pinned * if ctx.t_op <= 6.0 { 1.0 } else { 0.5 };
                    }
                }
                if cfg.hand != 0.0 && body && matches!(a, Action::Play(_)) && in_reach >= 3 && my_n > their_n {
                    // one more body into a wipe they probably hold
                    if let Some(pool) = &ctx.pool {
                        let fresh_in_reach = pool.cards.iter().any(|pc| {
                            pool.castable(pc.d) && info(pc.d).answers.iter().any(|x| x.wipe && reaches_def(&Answer { damaged_only: false, ..x.clone() }, d, pool.their_chars))
                        });
                        if fresh_in_reach {
                            let over = ((in_reach as f64 - 2.0) / 2.0).min(1.0);
                            s -= cfg.hand * wipe_p * over * (1.0 + 0.5 * d.lore as f64);
                        }
                    }
                }
            }
            _ => {}
        }
        out.push(s);
    }
    out
}

/// The inks left after keeping answers above par out of the inkwell (unchanged if that would leave none).
pub fn filter_inks(g: &Game, p: u8, inks: Vec<Action>, cfg: &DeepCfg) -> Vec<Action> {
    if cfg.par == 0.0 || inks.len() < 2 {
        return inks;
    }
    let ctx = Ctx::new(g, p, *cfg);
    let Some(pool) = &ctx.pool else { return inks };
    if ctx.patience == 0.0 {
        return inks;
    }
    let ink_now = g.pl(p).inkwell.len() as i32;
    let my_chars = g.chars(p).len() as i32;
    let keep: Vec<Action> = inks
        .iter()
        .filter(|a| {
            let Action::Ink(u) = a else { return true };
            let d = g.c(*u).d;
            // castable within two turns, and likely to meet a target worth a 2-lore character
            !(targeted(d) && d.cost <= ink_now + 2 && par_of(pool, &info(d).answers, my_chars.max(2), cfg.engine) >= PAR_KEEP)
        })
        .cloned()
        .collect();
    if keep.is_empty() {
        inks
    } else {
        keep
    }
}

/// An answer whose par is at least this (a 2-lore character it will probably meet) is not inked.
const PAR_KEEP: f64 = 5.0;

// ------------------------------------------------------------------ counters (how often the nudges change the move)

use std::sync::atomic::{AtomicU64, Ordering};
static SEEN: AtomicU64 = AtomicU64::new(0);
static CHANGED: AtomicU64 = AtomicU64::new(0);

/// Count one decision of a deep bot, and whether the nudges changed its top move.
pub fn count(changed: bool) {
    SEEN.fetch_add(1, Ordering::Relaxed);
    if changed {
        CHANGED.fetch_add(1, Ordering::Relaxed);
    }
}

/// (decisions with any piece on, decisions where the nudges changed the top move) in this process.
pub fn counts() -> (u64, u64) {
    (SEEN.load(Ordering::Relaxed), CHANGED.load(Ordering::Relaxed))
}

// ------------------------------------------------------------------ the pieces as a position score

/// The pieces as a position score for p, in lore (the search adds `leaf_deep` x this to its leaf's win logit).
pub fn position(g: &Game, p: u8, cfg: &DeepCfg) -> f64 {
    let o = Game::opp(p);
    let mut s = 0.0;
    if cfg.safe != 0.0 {
        // correct the race clock for pinned questers on both sides
        let (fm, sm) = rates(g, p);
        let (fo, so) = rates(g, o);
        let (lm, lo) = (g.pl(p).lore, g.pl(o).lore);
        let eff = clock_of(lo, eff_rate(fo, so)) - clock_of(lm, eff_rate(fm, sm));
        let full = clock_of(lo, fo as f64) - clock_of(lm, fm as f64);
        s += cfg.safe * fd::CLOCK * (eff - full).clamp(-2.0, 2.0);
    }
    if cfg.hand != 0.0 || cfg.par != 0.0 {
        let pool = Pool::new(g, p);
        if cfg.hand != 0.0 {
            let mut exposed: Vec<f64> = vec![];
            for u in g.chars(p) {
                let (k, w) = pool.kill_prob(g, u);
                let v = worth(g, u, cfg.engine);
                // a single answer takes one character: charge the most valuable one in reach, not all of them
                exposed.push((k - w).max(0.0) * v);
                s -= cfg.hand * 0.5 * w * v;
            }
            s -= cfg.hand * 0.5 * exposed.into_iter().fold(0.0, f64::max);
        }
        if cfg.par != 0.0 {
            let my_chars = g.chars(p).len() as i32;
            let mut held = 0.0;
            for &u in g.pl(p).hand.iter() {
                let d = g.c(u).d;
                if targeted(d) {
                    held += par_of(&pool, &info(d).answers, my_chars.max(2), cfg.engine).min(4.0);
                }
            }
            s += cfg.par * 0.25 * held.min(8.0);
        }
    }
    s
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn reads_answers_from_text() {
        let a = parse_answers("Deal 2 damage to chosen character.");
        assert_eq!(a.len(), 1);
        assert_eq!((a[0].dmg, a[0].wipe), (2, false));
        let a = parse_answers("Deal damage to chosen character equal to the number of characters you have in play.");
        assert_eq!(a[0].dmg, -1);
        let a = parse_answers("Banish chosen character with 2 {S} or less.");
        assert_eq!((a[0].dmg, a[0].max_str), (99, Some(2)));
        let a = parse_answers("Banish chosen character of yours to banish chosen character.");
        assert_eq!(a.len(), 1);
        let a = parse_answers("Put 1 damage counter on each opposing character.");
        assert_eq!((a[0].dmg, a[0].wipe), (1, true));
        let a = parse_answers("Banish all opposing damaged characters.");
        assert_eq!((a[0].dmg, a[0].wipe, a[0].damaged_only), (99, true, true));
        let a = parse_answers("Return chosen character with cost 2 or less to their player's hand.");
        assert_eq!((a[0].bounce, a[0].max_cost), (true, Some(2)));
        assert!(parse_answers("Banish chosen item.").is_empty());
        assert!(parse_answers("Each opposing character gets -2 {S} this turn.").is_empty());
        assert!(parse_answers("Deal 1 damage to chosen character of yours.").is_empty());
    }

    #[test]
    fn hold_prob_is_hypergeometric() {
        assert_eq!(hold_prob(50, 0, 7), 0.0);
        assert!((hold_prob(10, 1, 5) - 0.5).abs() < 1e-12);
        assert_eq!(hold_prob(5, 3, 3), 1.0);
    }

    #[test]
    fn cfg_names() {
        assert_eq!(DeepCfg::parse(""), Some(DeepCfg::all()));
        assert_eq!(DeepCfg::parse("hand;par=0.5"), Some(DeepCfg { hand: 1.0, par: 0.5, ..Default::default() }));
        assert_eq!(DeepCfg::parse("nope"), None);
    }
}

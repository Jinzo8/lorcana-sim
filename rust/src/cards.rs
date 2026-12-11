//! Card definitions, loaded from data/cards.json (exported from the Python card database by
//! tools/gen_cards.py, so stats and text never drift from lorcana/cards.py). Abilities are ported by hand in
//! abilities.rs (hand-written cards) and generic.rs (cards whose abilities are parsed from their text).

use std::collections::HashMap;
use std::sync::OnceLock;

use serde::Deserialize;

pub use crate::ids::*;

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum CardType {
    Character = 0,
    Action = 1,
    Item = 2,
    Location = 3,
}

pub const INK_AMBER: u8 = 1 << 0;
pub const INK_AMETHYST: u8 = 1 << 1;
pub const INK_EMERALD: u8 = 1 << 2;
pub const INK_RUBY: u8 = 1 << 3;
pub const INK_SAPPHIRE: u8 = 1 << 4;
pub const INK_STEEL: u8 = 1 << 5;
pub const COLOR_NAMES: [&str; 6] = ["amber", "amethyst", "emerald", "ruby", "sapphire", "steel"];

#[derive(Debug)]
pub struct CardDef {
    pub idx: u16,
    pub id: &'static str,
    pub name: &'static str,
    pub version: &'static str,
    /// The name split on " & " (dual-named characters count as each name).
    pub name_parts: Vec<&'static str>,
    /// Names this card can shift onto (Python: shift_names or the name split on " & ").
    pub shift_names: Vec<&'static str>,
    pub ctype: CardType,
    pub colors: u8,
    pub color_list: Vec<&'static str>,
    pub classes: u64,
    pub class_list: Vec<&'static str>,
    pub cost: i32,
    pub inkable: bool,
    pub strength: i32,
    pub willpower: i32,
    pub lore: i32,
    pub song: bool,
    pub shift: Option<i32>,
    pub singer: Option<i32>,
    pub sing_together: Option<i32>,
    pub support: bool,
    pub resist: i32,
    pub bodyguard: bool,
    pub evasive: bool,
    pub alert: bool,
    pub rush: bool,
    pub ward: bool,
    pub reckless: bool,
    pub challenger: i32,
    pub boost: Option<i32>,
    pub cant_challenge: bool,
    pub adventurous: bool,
    pub may_enter_exerted: bool,
    pub move_cost: Option<i32>,
    pub vanish: bool,
    pub shift_any: bool,
    pub shift_class: Option<&'static str>,
    pub duo_shift: bool,
    pub combo_shift: bool,
    pub temp_shift: bool,
    pub abilities: Vec<&'static str>,
    pub handwritten: bool,
    pub legacy: bool,
    pub text: &'static str,
}

impl CardDef {
    /// Has classification `cls` (an index from ids.rs).
    #[inline]
    pub fn has_cls(&self, cls: u16) -> bool {
        self.classes & (1u64 << cls) != 0
    }
    /// Python CardDef.has_class(name): a classification, or an ink colour ("your other Ruby characters").
    pub fn has_class(&self, name: &str) -> bool {
        self.class_list.iter().any(|c| *c == name) || {
            let low = name.to_ascii_lowercase();
            self.color_list.iter().any(|c| *c == low)
        }
    }
    #[inline]
    pub fn has_color(&self, ink: u8) -> bool {
        self.colors & ink != 0
    }
    #[inline]
    pub fn is_char(&self) -> bool {
        self.ctype == CardType::Character
    }
    #[inline]
    pub fn is(&self, t: CardType) -> bool {
        self.ctype == t
    }
    /// Named `name`, or one of its names for a dual-named character ("Lilo & Stitch").
    pub fn named(&self, name: &str) -> bool {
        self.name == name || self.name_parts.iter().any(|n| *n == name)
    }
    pub fn full_name(&self) -> String {
        self.full().to_string()
    }
    /// full_name without the allocation: "Name - Version" (or the name), built once per card.
    pub fn full(&self) -> &'static str {
        static T: OnceLock<Vec<&'static str>> = OnceLock::new();
        static X: std::sync::Mutex<Vec<(u16, &'static str)>> = std::sync::Mutex::new(Vec::new());
        let make = |d: &CardDef| -> &'static str {
            if d.version.is_empty() {
                d.name
            } else {
                leak(format!("{} - {}", d.name, d.version))
            }
        };
        let t = T.get_or_init(|| db().cards.iter().map(make).collect());
        if let Some(&f) = t.get(self.idx as usize) {
            return f;
        }
        let mut x = X.lock().unwrap();
        if let Some(&(_, f)) = x.iter().find(|e| e.0 == self.idx) {
            return f;
        }
        let f = make(self);
        x.push((self.idx, f));
        f
    }
    /// Python d.type as a string.
    pub fn type_str(&self) -> &'static str {
        match self.ctype {
            CardType::Character => "character",
            CardType::Action => "action",
            CardType::Item => "item",
            CardType::Location => "location",
        }
    }
}

#[derive(Deserialize)]
struct RawCard {
    id: String,
    name: String,
    version: String,
    #[serde(rename = "type")]
    ctype: String,
    colors: Vec<String>,
    cost: i32,
    inkable: bool,
    s: i32,
    w: i32,
    l: i32,
    cls: Vec<String>,
    song: bool,
    shift: Option<i32>,
    shift_names: Vec<String>,
    singer: Option<i32>,
    sing_together: Option<i32>,
    support: bool,
    resist: i32,
    bodyguard: bool,
    evasive: bool,
    alert: bool,
    rush: bool,
    ward: bool,
    reckless: bool,
    challenger: i32,
    boost: Option<i32>,
    cant_challenge: bool,
    adventurous: bool,
    may_enter_exerted: bool,
    move_cost: Option<i32>,
    vanish: bool,
    shift_any: bool,
    shift_class: Option<String>,
    duo_shift: bool,
    combo_shift: bool,
    temp_shift: bool,
    abilities: Vec<String>,
    handwritten: bool,
    legacy: bool,
    text: String,
}

#[derive(Deserialize)]
struct RawDb {
    classes: Vec<String>,
    cards: Vec<RawCard>,
    aliases: HashMap<String, String>,
    decks: HashMap<String, Vec<String>>,
    deck_order: Vec<String>,
    py_order: Vec<String>,
}

pub struct Db {
    pub cards: Vec<CardDef>,
    pub classes: Vec<&'static str>,
    by_id: HashMap<&'static str, u16>,
    aliases: HashMap<String, String>,
    pub decks: HashMap<String, Vec<String>>,
    /// Python DECKS (the named decks), in their dict order
    pub deck_order: Vec<String>,
    /// Python CARDS order (canonical ids): lookups that take the first card with a name follow it
    pub py_order: Vec<&'static CardDef>,
}

fn leak(s: String) -> &'static str {
    Box::leak(s.into_boxed_str())
}

static DB: OnceLock<Db> = OnceLock::new();
static JSON: &str = include_str!("../data/cards.json");

pub fn db() -> &'static Db {
    DB.get_or_init(|| {
        let raw: RawDb = serde_json::from_str(JSON).expect("data/cards.json");
        let classes: Vec<&'static str> = raw.classes.into_iter().map(leak).collect();
        let mut cards = Vec::with_capacity(raw.cards.len());
        for (i, r) in raw.cards.into_iter().enumerate() {
            let name = leak(r.name);
            let mut cl = 0u64;
            let class_list: Vec<&'static str> = r
                .cls
                .iter()
                .map(|c| {
                    let k = classes.iter().position(|x| x == c).unwrap();
                    cl |= 1u64 << k;
                    classes[k]
                })
                .collect();
            let color_list: Vec<&'static str> = r
                .colors
                .iter()
                .map(|c| *COLOR_NAMES.iter().find(|x| *x == c).expect("ink colour"))
                .collect();
            let colors = color_list.iter().fold(0u8, |a, c| {
                a | 1 << COLOR_NAMES.iter().position(|x| x == c).unwrap()
            });
            cards.push(CardDef {
                idx: i as u16,
                id: leak(r.id),
                name,
                version: leak(r.version),
                name_parts: name.split(" & ").collect(),
                shift_names: r.shift_names.into_iter().map(leak).collect(),
                ctype: match r.ctype.as_str() {
                    "character" => CardType::Character,
                    "action" => CardType::Action,
                    "item" => CardType::Item,
                    "location" => CardType::Location,
                    t => panic!("card type {t}"),
                },
                colors,
                color_list,
                classes: cl,
                class_list,
                cost: r.cost,
                inkable: r.inkable,
                strength: r.s,
                willpower: r.w,
                lore: r.l,
                song: r.song,
                shift: r.shift,
                singer: r.singer,
                sing_together: r.sing_together,
                support: r.support,
                resist: r.resist,
                bodyguard: r.bodyguard,
                evasive: r.evasive,
                alert: r.alert,
                rush: r.rush,
                ward: r.ward,
                reckless: r.reckless,
                challenger: r.challenger,
                boost: r.boost,
                cant_challenge: r.cant_challenge,
                adventurous: r.adventurous,
                may_enter_exerted: r.may_enter_exerted,
                move_cost: r.move_cost,
                vanish: r.vanish,
                shift_any: r.shift_any,
                shift_class: r.shift_class.map(leak),
                duo_shift: r.duo_shift,
                combo_shift: r.combo_shift,
                temp_shift: r.temp_shift,
                abilities: r.abilities.into_iter().map(leak).collect(),
                handwritten: r.handwritten,
                legacy: r.legacy,
                text: leak(r.text),
            });
        }
        let by_id: HashMap<&'static str, u16> = cards.iter().map(|c| (c.id, c.idx)).collect();
        let py_order_idx: Vec<u16> = raw.py_order.iter().map(|i| by_id[i.as_str()]).collect();
        let mut d = Db {
            cards,
            classes,
            by_id,
            aliases: raw.aliases,
            decks: raw.decks,
            deck_order: raw.deck_order,
            py_order: Vec::new(),
        };
        // the Db lives in a static from here on, so these references are 'static
        let base: &'static [CardDef] = unsafe { std::slice::from_raw_parts(d.cards.as_ptr(), d.cards.len()) };
        d.py_order = py_order_idx.iter().map(|&i| &base[i as usize]).collect();
        d
    })
}

/// Card definitions added while running (stand-ins for cards the sim doesn't know: replay/advisor.rs). Their
/// indexes follow the database's.
static EXTRA: std::sync::RwLock<Vec<&'static CardDef>> = std::sync::RwLock::new(Vec::new());

#[inline]
pub fn card(idx: u16) -> &'static CardDef {
    let d = db();
    match d.cards.get(idx as usize) {
        Some(c) => c,
        None => EXTRA.read().unwrap()[idx as usize - d.cards.len()],
    }
}

/// Register a new card definition; `make` gets its index. The definition is never freed.
pub fn register_extra(make: impl FnOnce(u16) -> CardDef) -> &'static CardDef {
    let mut x = EXTRA.write().unwrap();
    let idx = db().cards.len() + x.len();
    assert!(idx < u16::MAX as usize, "too many extra cards");
    let d: &'static CardDef = Box::leak(Box::new(make(idx as u16)));
    x.push(d);
    d
}

/// Python ALIASES.get(id): the id another printing maps to. Like Python it takes one step only: a few old
/// printings map to another alias (1-147 -> 9-237, whose card is 9-151).
pub fn alias_of(id: &str) -> Option<&'static str> {
    db().aliases.get(id).map(|s| s.as_str())
}

/// Python cards.canon + card(): the definition for any printing's id.
pub fn by_id(id: &str) -> Option<&'static CardDef> {
    let d = db();
    let mut id = id;
    // Python CARDS has every printing's id as a key; a few old printings alias another alias (1-147 -> 9-237)
    for _ in 0..4 {
        if let Some(&i) = d.by_id.get(id) {
            return Some(&d.cards[i as usize]);
        }
        id = d.aliases.get(id)?.as_str();
    }
    None
}

/// A named deck (DECKS / EXTRA_DECKS / REVIEW_DECKS names, or "py:CONSTANT") as card indexes, or an inline list
/// "ids:<id>*<n>,<id>*<n>,..." (same format as parity/py_trace.py).
pub fn deck(name: &str) -> Option<Vec<u16>> {
    if let Some(spec) = name.strip_prefix("ids:") {
        let mut out = Vec::new();
        for part in spec.split(',') {
            let (id, n) = part.split_once('*').unwrap_or((part, "1"));
            let idx = by_id(id)?.idx;
            out.extend(std::iter::repeat(idx).take(n.parse().ok()?));
        }
        return Some(out);
    }
    db().decks.get(name).map(|ids| {
        ids.iter()
            .map(|i| by_id(i).expect("deck card").idx)
            .collect()
    })
}

/// lorcana/decks.py PROVEN_DECKS (same order): unmodified tournament lists with a recorded finish. The default deck
/// pool of the league and search_league bins since 2026-12-10. The two Emerald/Ruby lists (emerald-ruby-portugal,
/// emerald-ruby-sky) are out until the bots pilot the deck better (Hayden, 2026-12-10); name them to play them.
pub const PROVEN_DECKS: [&str; 9] = [
    "amber-steel-worlds", "circle-of-life-worlds", "detectives-worlds", "princess-aggro-worlds",
    "emerald-amethyst-red", "amethyst-steel-ccq",
    "amethyst-ruby-glasgow", "emerald-steel-mexico", "amber-amethyst-glasgow",
];

/// The pool before 2026-12-10: Python decks.DECKS, in dict order.
pub const CLASSIC_DECKS: [&str; 8] = [
    "porfiry", "porfiry-v1", "amber-steel-worlds", "circle-of-life-worlds", "detectives-worlds",
    "princess-aggro-worlds", "emerald-ruby-worlds", "emerald-amethyst-red",
];

/// lorcana/decks.py deck_pool: "" or "proven" = PROVEN_DECKS, "classic" = CLASSIC_DECKS, else comma-separated names.
/// Rust only: "s14" = every named deck with a set 14 card (the set 14 format's decks), sorted by name.
pub fn deck_pool(spec: &str) -> Vec<String> {
    match spec {
        "" | "proven" => PROVEN_DECKS.iter().map(|s| s.to_string()).collect(),
        "classic" => CLASSIC_DECKS.iter().map(|s| s.to_string()).collect(),
        "s14" => {
            let mut v: Vec<String> = db()
                .decks
                .iter()
                .filter(|(n, ids)| !n.starts_with("py:") && ids.iter().any(|i| i.starts_with("14-")))
                .map(|(n, _)| n.clone())
                .collect();
            v.sort();
            v
        }
        _ => spec.split(',').filter(|x| !x.is_empty()).map(String::from).collect(),
    }
}

/// Index of a classification name (ids.rs CLS_* constants are the same numbers).
pub fn class_index(name: &str) -> Option<u16> {
    db().classes
        .iter()
        .position(|c| *c == name)
        .map(|i| i as u16)
}

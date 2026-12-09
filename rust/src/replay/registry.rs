//! The card lookups the duels.ink tools change while they run (Python: lorcana.cards CARDS / REPRINTS / ALIASES,
//! advisor/state.py STANDINS and advisor/duels.py _FULL). A replay can name a printing the sim doesn't list (it
//! becomes an alias of the card with the same name) or a card the sim doesn't know at all (a stand-in CardDef is
//! registered for it). Like Python's module globals, these persist across replays in one run.

use std::cell::RefCell;
use std::collections::HashMap;

use crate::cards::{self, CardDef, CardType, COLOR_NAMES};

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Standin {
    /// no stats at all: a 3-cost 2/3/1 guess
    Unknown,
    /// real stats from the game, none of its abilities
    Vanilla,
}

#[derive(Default)]
struct Reg {
    reprints: HashMap<String, String>,
    aliases: HashMap<String, String>,
    /// CARDS entries added at runtime (stand-ins), by id; `order` keeps their first insertion order
    cards: HashMap<String, &'static CardDef>,
    order: Vec<String>,
    standins: HashMap<String, Standin>,
    full: Option<HashMap<String, String>>,
}

thread_local! {
    /// bumped whenever CARDS / REPRINTS change (to_state's output can depend on them)
    static GEN: std::cell::Cell<u64> = const { std::cell::Cell::new(0) };
    static REG: RefCell<Reg> = RefCell::new(Reg {
        reprints: [("3-18", "9-21"), ("4-132", "9-134")].iter().map(|(a, b)| (a.to_string(), b.to_string())).collect(),
        ..Default::default()
    });
}

/// A number that changes whenever the card lookups do.
pub fn generation() -> u64 {
    GEN.with(|g| g.get())
}

fn bump() {
    GEN.with(|g| g.set(g.get() + 1));
}

/// `cid in CARDS`
pub fn in_cards(cid: &str) -> bool {
    REG.with(|r| r.borrow().cards.contains_key(cid)) || cards::by_id(cid).is_some()
}

/// CARDS[cid]
pub fn get(cid: &str) -> Option<&'static CardDef> {
    REG.with(|r| r.borrow().cards.get(cid).copied()).or_else(|| cards::by_id(cid))
}

pub fn in_reprints(cid: &str) -> bool {
    REG.with(|r| r.borrow().reprints.contains_key(cid))
}

/// advisor.state.canonical: REPRINTS.get(cid, cid)
pub fn canonical(cid: &str) -> String {
    REG.with(|r| r.borrow().reprints.get(cid).cloned()).unwrap_or_else(|| cid.to_string())
}

/// lorcana.cards.canon: ALIASES.get(cid, cid)
pub fn canon(cid: &str) -> String {
    if let Some(a) = cards::alias_of(cid) {
        return a.to_string();
    }
    REG.with(|r| r.borrow().aliases.get(cid).cloned()).unwrap_or_else(|| cid.to_string())
}

/// tools/human_games.py canon: canon(canonical(cid))
pub fn hg_canon(cid: &str) -> String {
    canon(&canonical(cid))
}

pub fn standin(cid: &str) -> Option<Standin> {
    REG.with(|r| r.borrow().standins.get(cid).copied())
}

/// Every CARDS entry in Python's order: the database's, then the ones added at runtime.
fn for_each_card(mut f: impl FnMut(&str, &'static CardDef) -> bool) {
    for d in cards::db().py_order.iter() {
        if !f(d.id, d) {
            return;
        }
    }
    let extra: Vec<(String, &'static CardDef)> =
        REG.with(|r| { let r = r.borrow(); r.order.iter().map(|k| (k.clone(), r.cards[k])).collect() });
    for (k, d) in extra {
        if !f(&k, d) {
            return;
        }
    }
}

/// advisor/duels.py alias_by_name: a printing the sim doesn't list whose full name matches a card it knows becomes
/// a reprint of it. Returns the known id.
pub fn alias_by_name(cid: &str, name: &str) -> Option<String> {
    let need = REG.with(|r| r.borrow().full.is_none());
    if need {
        let mut full: HashMap<String, String> = HashMap::new();
        for_each_card(|k, d| {
            full.entry(d.full_name().to_lowercase()).or_insert_with(|| k.to_string());
            true
        });
        REG.with(|r| r.borrow_mut().full = Some(full));
    }
    let key = name.trim().to_lowercase();
    REG.with(|r| {
        let mut r = r.borrow_mut();
        let known = r.full.as_ref().unwrap().get(&key).cloned()?;
        if known == cid {
            return None;
        }
        let rep = r.reprints.get(&known).cloned().unwrap_or_else(|| known.clone());
        // no bump(): to_state's output is the same before and after (it adds no stats for the card either way)
        r.reprints.insert(cid.to_string(), rep);
        if cards::alias_of(cid).is_none() && !r.aliases.contains_key(cid) {
            let a = cards::alias_of(&known)
                .map(|s| s.to_string())
                .or_else(|| r.aliases.get(&known).cloned())
                .unwrap_or_else(|| known.clone());
            r.aliases.insert(cid.to_string(), a);
        }
        Some(known)
    })
}

/// The stats advisor/state.py gives a stand-in (CardDef keyword arguments).
#[derive(Clone, Debug, Default)]
pub struct Stats {
    pub name: String,
    pub version: String,
    pub ctype: String,
    pub colors: Vec<String>,
    pub cost: i32,
    pub inkable: bool,
    pub strength: i32,
    pub willpower: i32,
    pub lore: i32,
    pub classifications: Vec<String>,
    pub song: bool,
    pub shift: Option<i32>,
    pub evasive: bool,
    pub bodyguard: bool,
    pub rush: bool,
    pub ward: bool,
    pub resist: i32,
    pub challenger: i32,
    pub support: bool,
    pub reckless: bool,
    pub singer: Option<i32>,
    pub text: String,
}

fn leak(s: &str) -> &'static str {
    crate::state::intern(s)
}

/// Register CARDS[cid] = CardDef(**stats) and record its stand-in kind (None: not a stand-in).
pub fn register(cid: &str, s: &Stats, kind: Option<Standin>) -> &'static CardDef {
    let name = leak(&s.name);
    let color_list: Vec<&'static str> = s.colors.iter().map(|c| leak(c)).collect();
    let colors = color_list
        .iter()
        .fold(0u8, |a, c| a | COLOR_NAMES.iter().position(|x| x == c).map_or(0, |i| 1 << i));
    let class_list: Vec<&'static str> = s.classifications.iter().map(|c| leak(c)).collect();
    let classes = class_list
        .iter()
        .fold(0u64, |a, c| a | cards::class_index(c).map_or(0, |i| 1u64 << i));
    let d = cards::register_extra(|idx| CardDef {
        idx,
        id: leak(cid),
        name,
        version: leak(&s.version),
        name_parts: name.split(" & ").collect(),
        shift_names: name.split(" & ").collect(),
        ctype: match s.ctype.as_str() {
            "action" => CardType::Action,
            "item" => CardType::Item,
            "location" => CardType::Location,
            _ => CardType::Character,
        },
        colors,
        color_list,
        classes,
        class_list,
        cost: s.cost,
        inkable: s.inkable,
        strength: s.strength,
        willpower: s.willpower,
        lore: s.lore,
        song: s.song,
        shift: s.shift,
        singer: s.singer,
        sing_together: None,
        support: s.support,
        resist: s.resist,
        bodyguard: s.bodyguard,
        evasive: s.evasive,
        alert: false,
        rush: s.rush,
        ward: s.ward,
        reckless: s.reckless,
        challenger: s.challenger,
        boost: None,
        cant_challenge: false,
        adventurous: false,
        may_enter_exerted: false,
        move_cost: None,
        vanish: false,
        shift_any: false,
        shift_class: None,
        duo_shift: false,
        combo_shift: false,
        temp_shift: false,
        abilities: Vec::new(),
        // Python CardDef's default: the engine treats it as a hand-written card with no hand-written abilities
        handwritten: true,
        legacy: false,
        text: leak(&s.text),
    });
    REG.with(|r| {
        let mut r = r.borrow_mut();
        if r.cards.insert(cid.to_string(), d).is_none() {
            r.order.push(cid.to_string());
        }
        if let Some(k) = kind {
            r.standins.insert(cid.to_string(), k);
        }
    });
    bump();
    d
}

/// advisor/state.py _by_name: the first card with this full name, else with this base name, else "name:<name>".
pub fn by_name(name: &str) -> String {
    let key = name.trim().to_lowercase();
    let mut out = None;
    for_each_card(|k, d| {
        if d.full_name().to_lowercase() == key {
            out = Some(k.to_string());
            return false;
        }
        true
    });
    if out.is_none() {
        for_each_card(|k, d| {
            if d.name.to_lowercase() == key {
                out = Some(k.to_string());
                return false;
            }
            true
        });
    }
    out.unwrap_or_else(|| format!("name:{name}"))
}

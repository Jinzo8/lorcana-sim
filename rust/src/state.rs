//! Game state types: cards in a game, players, small Python-dict-like containers.

use std::collections::HashSet;
use std::sync::{Mutex, OnceLock};

use crate::cards::CardDef;

/// A short list of card uids kept inline (Game::chars).
pub type Uids = smallvec::SmallVec<[Uid; 16]>;
pub type Uid = u8;
/// Python uses -1 for "no location" (CardInst.at).
pub const NO_LOC: i16 = -1;

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub struct GameOver;
pub type Res<T = ()> = Result<T, GameOver>;

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Zone {
    Deck,
    Hand,
    Play,
    Inkwell,
    Discard,
    Under,
    Resolving,
}

impl Zone {
    pub fn py(self) -> &'static str {
        match self {
            Zone::Deck => "deck",
            Zone::Hand => "hand",
            Zone::Play => "play",
            Zone::Inkwell => "inkwell",
            Zone::Discard => "discard",
            Zone::Under => "under",
            Zone::Resolving => "resolving",
        }
    }
}

/// Interns a dynamic key ("kw:" + keyword, "cant_" + what, ...) so containers can hold &'static str.
pub fn intern(s: &str) -> &'static str {
    static SET: OnceLock<Mutex<HashSet<&'static str>>> = OnceLock::new();
    let mut set = SET
        .get_or_init(|| Mutex::new(HashSet::new()))
        .lock()
        .unwrap();
    if let Some(k) = set.get(s) {
        return k;
    }
    let k: &'static str = Box::leak(s.to_string().into_boxed_str());
    set.insert(k);
    k
}

/// A str -> int dict with Python semantics (insertion order, a key set to 0 is still present, so a dict
/// holding only zeros is still truthy). Used for CardInst.tmp and PlayerState.type_discounts/played_types.
#[derive(Clone, Default, Debug, PartialEq)]
pub struct KMap(pub Vec<(&'static str, i32)>);

impl KMap {
    #[inline]
    pub fn get(&self, k: &str) -> i32 {
        for (a, v) in self.0.iter() {
            if *a == k {
                return *v;
            }
        }
        0
    }
    #[inline]
    pub fn has(&self, k: &str) -> bool {
        self.0.iter().any(|(a, _)| *a == k)
    }
    pub fn set(&mut self, k: &'static str, v: i32) {
        for (a, x) in self.0.iter_mut() {
            if *a == k {
                *x = v;
                return;
            }
        }
        self.0.push((k, v));
    }
    /// d[k] = d.get(k, 0) + n
    pub fn add(&mut self, k: &'static str, n: i32) {
        let v = self.get(k);
        self.set(k, v + n);
    }
    pub fn pop(&mut self, k: &str) -> Option<i32> {
        let i = self.0.iter().position(|(a, _)| *a == k)?;
        Some(self.0.remove(i).1)
    }
    #[inline]
    pub fn is_empty(&self) -> bool {
        self.0.is_empty()
    }
    #[inline]
    pub fn len(&self) -> usize {
        self.0.len()
    }
    pub fn clear(&mut self) {
        self.0.clear();
    }
}

/// A set of string keys or (string, int) pairs (Python: CardInst.used, which holds "boost", "once:...",
/// ("moved_from", uid), ...). Plain string keys use the value 0.
#[derive(Clone, Default, Debug, PartialEq)]
pub struct KSet(pub Vec<(&'static str, i32)>);

impl KSet {
    #[inline]
    pub fn has(&self, k: &str) -> bool {
        self.0.iter().any(|(a, v)| *a == k && *v == 0)
    }
    #[inline]
    pub fn has_pair(&self, k: &str, n: i32) -> bool {
        self.0.iter().any(|(a, v)| *a == k && *v == n)
    }
    pub fn add(&mut self, k: &'static str) {
        self.add_pair(k, 0)
    }
    pub fn add_pair(&mut self, k: &'static str, n: i32) {
        if !self.has_pair(k, n) {
            self.0.push((k, n));
        }
    }
    pub fn clear(&mut self) {
        self.0.clear();
    }
}

/// (key, amount, expires at the start of this player's turn). Python CardInst.mods; some keys hold a uid in the
/// amount slot (("link", uid, -9)), and "until" can be -9 (never by turn).
#[derive(Clone, Copy, Debug, PartialEq)]
pub struct Mod {
    pub key: &'static str,
    pub amount: i32,
    pub until: i8,
}

pub struct CardInst {
    pub d: &'static CardDef,
    pub owner: u8,
    pub zone: Zone,
    pub exerted: bool,
    pub damage: i32,
    pub entered_turn: i32,
    pub under: Vec<Uid>,
    pub tmp: KMap,
    pub used: KSet,
    pub mods: Vec<Mod>,
    pub at: i16,
}

/// Clone of an empty Vec without the call into the allocator's clone path: lookahead copies a whole game
/// (120 cards, four lists each, nearly all empty) many times per search rollout.
#[inline]
fn clone_vec<T: Clone>(v: &Vec<T>) -> Vec<T> {
    if v.is_empty() {
        Vec::new()
    } else {
        v.clone()
    }
}

impl Clone for CardInst {
    #[inline]
    fn clone(&self) -> Self {
        CardInst {
            d: self.d,
            owner: self.owner,
            zone: self.zone,
            exerted: self.exerted,
            damage: self.damage,
            entered_turn: self.entered_turn,
            under: clone_vec(&self.under),
            tmp: KMap(clone_vec(&self.tmp.0)),
            used: KSet(clone_vec(&self.used.0)),
            mods: clone_vec(&self.mods),
            at: self.at,
        }
    }
}

/// `cards.clone()` for a whole game's cards, faster: one bulk copy, then a real clone only of the lists that own
/// an allocation (a card's lists are nearly always empty). Same result as `.clone()`.
pub fn clone_cards(src: &[CardInst]) -> Vec<CardInst> {
    let n = src.len();
    let mut v: Vec<CardInst> = Vec::with_capacity(n);
    // SAFETY: the bytes of every card are copied, then each list that owns heap memory (capacity > 0) is replaced,
    // with ptr::write so that nothing is dropped, by its own clone; a list with no capacity owns nothing, so its
    // bitwise copy is a valid empty Vec. All other fields are Copy (`d` is a &'static).
    unsafe {
        std::ptr::copy_nonoverlapping(src.as_ptr(), v.as_mut_ptr(), n);
        let dst = v.as_mut_ptr();
        for (i, c) in src.iter().enumerate() {
            let d = dst.add(i);
            if c.under.capacity() != 0 {
                std::ptr::addr_of_mut!((*d).under).write(clone_vec(&c.under));
            }
            if c.tmp.0.capacity() != 0 {
                std::ptr::addr_of_mut!((*d).tmp).write(KMap(clone_vec(&c.tmp.0)));
            }
            if c.used.0.capacity() != 0 {
                std::ptr::addr_of_mut!((*d).used).write(KSet(clone_vec(&c.used.0)));
            }
            if c.mods.capacity() != 0 {
                std::ptr::addr_of_mut!((*d).mods).write(clone_vec(&c.mods));
            }
        }
        v.set_len(n);
    }
    v
}

impl CardInst {
    #[inline]
    pub fn def_idx(&self) -> u16 {
        self.d.idx
    }
    pub fn mods_sum(&self, key: &str) -> i32 {
        self.mods
            .iter()
            .filter(|m| m.key == key)
            .map(|m| m.amount)
            .sum()
    }
    pub fn has_mod(&self, key: &str) -> bool {
        self.mods.iter().any(|m| m.key == key)
    }
}

/// A set of uids (games hold at most 256 cards: Uid is a u8).
#[derive(Clone, Copy, Default, Debug, PartialEq, Eq)]
pub struct UidSet(pub [u128; 2]);
impl UidSet {
    #[inline]
    pub fn add(&mut self, u: Uid) {
        self.0[(u >> 7) as usize] |= 1u128 << (u & 127);
    }
    #[inline]
    pub fn remove(&mut self, u: Uid) {
        self.0[(u >> 7) as usize] &= !(1u128 << (u & 127));
    }
    #[inline]
    pub fn contains(&self, u: Uid) -> bool {
        self.0[(u >> 7) as usize] & (1u128 << (u & 127)) != 0
    }
}

#[derive(Clone)]
pub struct PlayerState {
    pub idx: u8,
    pub lore: i32,
    pub deck: Vec<Uid>,
    pub hand: Vec<Uid>,
    pub play: Vec<Uid>,
    pub inkwell: Vec<Uid>,
    pub discard: Vec<Uid>,
    pub discounts: Vec<i32>,
    /// (N, classes): "next Princess or Queen character costs N less"
    pub class_discounts: Vec<(i32, Vec<&'static str>)>,
    pub chars_played: i32,
    pub inked: bool,
    pub turns_taken: i32,
    pub missed_ink: i32,
    pub ink_drops: i32,
    pub no_actions_until: i8,
    pub no_challenges_until: i8,
    pub discarded_turn: i32,
    pub hand_discarded_turn: i32,
    pub known_hand: UidSet,
    /// The bottom of this player's deck as both players know it, in deck order (last = bottom card): cards they
    /// saw go there (tucked from play, put back from the discard, revealed and bottomed), with `HIDDEN` standing
    /// for a facedown card put below one of those. Starts with a known card. Emptied when the deck is shuffled.
    /// Rust only: the search's redeals keep them there (bot/search.rs `pin_bottom`).
    pub known_bottom: Vec<Uid>,
    /// The same for the top of the deck (a card put there from play or the discard), top card first.
    pub known_top: Vec<Uid>,
    pub unspent_last: i32,
    pub revealed_ink: UidSet,
    pub ink_log: Vec<(i32, u16, usize)>,
    pub skipped_ink_last: bool,
    pub mulligan_n: i32,
    pub turn_stats: Vec<(i32, i32, i32, i32)>,
    pub played_types: KMap,
    pub type_discounts: KMap,
    pub quested_turn: i32,
    pub challenged_turn: i32,
}

impl PlayerState {
    pub fn new(idx: u8) -> Self {
        PlayerState {
            idx,
            lore: 0,
            deck: vec![],
            hand: vec![],
            play: vec![],
            inkwell: vec![],
            discard: vec![],
            discounts: vec![],
            class_discounts: vec![],
            chars_played: 0,
            inked: false,
            turns_taken: 0,
            missed_ink: 0,
            ink_drops: 0,
            no_actions_until: -1,
            no_challenges_until: -1,
            discarded_turn: 0,
            hand_discarded_turn: 0,
            known_hand: UidSet::default(),
            known_bottom: vec![],
            known_top: vec![],
            unspent_last: 0,
            revealed_ink: UidSet::default(),
            ink_log: vec![],
            skipped_ink_last: false,
            mulligan_n: -1,
            turn_stats: vec![],
            played_types: KMap::default(),
            type_discounts: KMap::default(),
            quested_turn: 0,
            challenged_turn: 0,
        }
    }
    pub fn zone(&self, z: Zone) -> Option<&Vec<Uid>> {
        match z {
            Zone::Deck => Some(&self.deck),
            Zone::Hand => Some(&self.hand),
            Zone::Play => Some(&self.play),
            Zone::Inkwell => Some(&self.inkwell),
            Zone::Discard => Some(&self.discard),
            _ => None,
        }
    }
    pub fn zone_mut(&mut self, z: Zone) -> Option<&mut Vec<Uid>> {
        match z {
            Zone::Deck => Some(&mut self.deck),
            Zone::Hand => Some(&mut self.hand),
            Zone::Play => Some(&mut self.play),
            Zone::Inkwell => Some(&mut self.inkwell),
            Zone::Discard => Some(&mut self.discard),
            _ => None,
        }
    }
}

/// A facedown card in `PlayerState::known_bottom`.
pub const HIDDEN: Uid = Uid::MAX;

impl PlayerState {
    /// Card u is leaving the deck or moving inside it: drop what was known about its place. Call before the
    /// deck list changes where possible (a card already taken off the top needs no more than this).
    pub fn forget_place(&mut self, u: Uid) {
        if !self.known_top.is_empty() {
            self.known_top.retain(|&x| x != u);
        }
        if self.known_bottom.is_empty() {
            return;
        }
        if let Some(i) = self.known_bottom.iter().position(|&x| x == u) {
            self.known_bottom.remove(i);
        } else if let Some(i) = self.deck.iter().position(|&x| x == u) {
            let (n, k) = (self.deck.len(), self.known_bottom.len());
            if i + k >= n {
                self.known_bottom.remove(i + k - n);
            }
        }
        let lead = self.known_bottom.iter().take_while(|&&x| x == HIDDEN).count();
        self.known_bottom.drain(..lead);
    }

    /// A card was just put on the bottom of the deck: `seen` if both players know which.
    pub fn bottomed(&mut self, u: Uid, seen: bool) {
        if seen {
            self.known_bottom.push(u);
        } else if !self.known_bottom.is_empty() {
            self.known_bottom.push(HIDDEN);
        }
    }
}

#[inline]
pub fn remove_val(v: &mut Vec<Uid>, u: Uid) -> bool {
    if let Some(i) = v.iter().position(|&x| x == u) {
        v.remove(i);
        true
    } else {
        false
    }
}

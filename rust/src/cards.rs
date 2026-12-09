//! Card definitions. The table itself is generated from the Python card data (see tools/gen_cards.py),
//! so stats never drift from lorcana/cards.py; abilities are ported by hand in abilities.rs.

pub use crate::cards_gen::*;

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum CardType {
    Character,
    Action,
    Item,
    Location,
}

#[derive(Debug)]
pub struct CardDef {
    pub idx: u16,
    pub id: &'static str,
    pub name: &'static str,
    pub version: &'static str,
    /// The name split on " & " (dual-named characters count as each name).
    pub name_parts: &'static [&'static str],
    /// Names this card can shift onto (defaults to its own name parts).
    pub shift_names: &'static [&'static str],
    pub ctype: CardType,
    pub colors: u8,
    pub classes: u32,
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
}

impl CardDef {
    #[inline]
    pub fn has_class(&self, cls: u32) -> bool {
        self.classes & cls != 0
    }
    #[inline]
    pub fn has_color(&self, ink: u8) -> bool {
        self.colors & ink != 0
    }
    #[inline]
    pub fn is_char(&self) -> bool {
        self.ctype == CardType::Character
    }
    /// Named `name`, or one of its names for a dual-named character ("Lilo & Stitch").
    pub fn named(&self, name: &str) -> bool {
        self.name == name || self.name_parts.iter().any(|n| *n == name)
    }
    pub fn full_name(&self) -> String {
        if self.version.is_empty() {
            self.name.to_string()
        } else {
            format!("{} - {}", self.name, self.version)
        }
    }
}

pub fn card(idx: u16) -> &'static CardDef {
    &CARDS[idx as usize]
}

pub fn by_id(id: &str) -> Option<&'static CardDef> {
    CARDS.iter().find(|c| c.id == id)
}

pub fn deck(name: &str) -> Option<&'static [u16]> {
    DECKS.iter().find(|d| d.0 == name).map(|d| d.1)
}

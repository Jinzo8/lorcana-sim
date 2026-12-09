//! Abilities parsed from card text and the custom Core cards: a port of lorcana/generic.py (+ custom*.py).
//!
//! PHASE 1 SKELETON: the ability table is empty, so every card behaves as hand-written/vanilla here.
//! The entry points and the engine-facing helpers already follow generic.py.

use crate::game::Game;
use crate::state::{CardInst, Res, Uid, Zone};

/// Trigger / event context (Python: the ctx dict).
#[derive(Clone, Debug, Default)]
pub struct Ctx {
    pub prev: Vec<Uid>,
    pub controller: Option<u8>,
    pub player: Option<u8>,
    pub in_challenge: bool,
    pub at: Option<i16>,
    pub by: Option<Uid>,
    pub source: Option<Uid>,
    pub amount: Option<i32>,
    pub song: Option<Uid>,
    pub together: bool,
    pub target: Option<Uid>,
    pub loc: Option<Uid>,
    pub cost: Option<i32>,
    pub kind: Option<&'static str>,
    pub shifted: bool,
    pub self_type: Option<&'static str>,
    pub played: Option<Uid>,
    pub user: Option<Uid>,
    pub paid: Option<i32>,
    pub did: Option<bool>,
    pub may: bool,
    pub picked: Vec<Uid>,
}

impl Ctx {
    /// {"prev": prev, "player": p}: the shape of most engine events
    pub fn ev(prev: Vec<Uid>, p: u8) -> Ctx {
        Ctx {
            prev,
            player: Some(p),
            ..Default::default()
        }
    }
}

/// Extra argument of an aura flag check (Python passes the attacker uid or the asking player).
#[derive(Clone, Copy, Debug)]
pub enum AuraCtx {
    Attacker(Uid),
    Player(u8),
}

/// Static flags of a card (Python CardAbilities.flags).
pub struct Flags(pub Vec<(&'static str, Option<i32>)>);
impl Flags {
    pub fn has(&self, k: &str) -> bool {
        self.0.iter().any(|x| x.0 == k)
    }
    pub fn int(&self, k: &str) -> Option<i32> {
        self.0.iter().find(|x| x.0 == k).and_then(|x| x.1)
    }
}

pub fn has_aura(_idx: u16) -> bool {
    false
}
pub fn has_ev(_idx: u16) -> bool {
    false
}
pub fn has_trigger(_idx: u16, _trig: &str) -> bool {
    false
}
pub fn flags(_idx: u16) -> Option<&'static Flags> {
    None
}
pub fn shift_onto_any(_idx: u16) -> bool {
    false
}
pub fn also_named(_idx: u16) -> Option<&'static str> {
    None
}

pub fn fire(_g: &mut Game, _uid: Uid, _trig: &str, _ctx: Ctx) -> Res {
    Ok(())
}
pub fn emit(_g: &mut Game, _ev: &str, _ctx: Ctx) -> Res {
    Ok(())
}
pub fn aura_flag(g: &Game, _u: Uid, _name: &str, _ctx: Option<AuraCtx>) -> bool {
    if !g.has_auras() {
        return false;
    }
    false
}
pub fn on_play(_g: &mut Game, _uid: Uid, _shifted: bool) -> Res {
    Ok(())
}
pub fn after_play_any(_g: &mut Game, _uid: Uid) -> Res {
    Ok(())
}
pub fn on_quest(_g: &mut Game, _uid: Uid) -> Res {
    Ok(())
}
pub fn on_challenge(_g: &mut Game, _att: Uid, _dfn: Uid) -> Res {
    Ok(())
}
pub fn on_boost(_g: &mut Game, _uid: Uid) -> Res {
    Ok(())
}
pub fn on_banished(_g: &mut Game, _uid: Uid, _in_challenge: bool, _by: Option<Uid>) -> Res {
    Ok(())
}
pub fn your_banished(_g: &mut Game, _uid: Uid) -> Res {
    Ok(())
}
pub fn start_of_turn(_g: &mut Game, _p: u8) -> Res {
    Ok(())
}
pub fn end_of_turn(_g: &mut Game, _p: u8) -> Res {
    Ok(())
}
pub fn activated_actions(_g: &Game, _p: u8, _acts: &mut Vec<crate::game::Action>) {}
pub fn use_activated(_g: &mut Game, _u: Uid, _i: usize) -> Res {
    Ok(())
}

pub fn static_total(g: &Game, _u: Uid, _key: &str) -> i32 {
    if !g.has_auras() {
        return 0;
    }
    0
}

/// tmp[key] + the matching mods
pub fn temp_total(c: &CardInst, key: &str) -> i32 {
    let mut n = if c.tmp.is_empty() { 0 } else { c.tmp.get(key) };
    if !c.mods.is_empty() {
        n += c.mods_sum(key);
    }
    n
}

/// Does u currently have keyword kw (lower case) from its card, a temporary effect, or an aura?
pub fn granted(g: &Game, u: Uid, kw: &str) -> bool {
    let c = g.c(u);
    let base = match kw {
        "support" => c.d.support,
        "alert" => c.d.alert,
        "evasive" => c.d.evasive,
        "rush" => c.d.rush,
        "ward" => c.d.ward,
        "bodyguard" => c.d.bodyguard,
        "reckless" => c.d.reckless,
        "vanish" => c.d.vanish,
        "resist" => c.d.resist != 0,
        "challenger" => c.d.challenger != 0,
        "singer" => c.d.singer.is_some(),
        _ => false,
    };
    if base {
        return true;
    }
    let key = format!("kw:{kw}");
    if temp_total(c, &key) > 0 {
        return true;
    }
    static_total(g, u, &key) > 0
}

/// Static flags like 'cant_challenge' from the card's own text, or temporary 'cant_*' effects.
pub fn flag(g: &Game, u: Uid, name: &str) -> bool {
    let c = g.c(u);
    if !c.tmp.is_empty() && c.tmp.get(name) != 0 {
        return true;
    }
    if !c.mods.is_empty() && c.has_mod(name) {
        return true;
    }
    false
}

pub fn play_ok(_g: &Game, _p: u8, _u: Uid) -> bool {
    true
}
pub fn shift_cost(_g: &Game, _u: Uid, base: Option<i32>) -> Option<i32> {
    base
}
pub fn move_mod(_g: &Game, _u: Uid, _loc: Uid) -> i32 {
    0
}
pub fn cost_mod(_g: &Game, _p: u8, _uid: Uid) -> i32 {
    0
}

/// The cards under u (Shift, Boost) go to the zone u is going to (CR 5.1.1.7).
pub fn leave_play(g: &mut Game, u: Uid, zone: Zone, exerted: bool) -> Res {
    let under = std::mem::take(&mut g.cm(u).under);
    for x in under {
        g.move_to(x, zone)?;
        if zone == Zone::Inkwell {
            g.cm(x).exerted = exerted;
        }
    }
    Ok(())
}

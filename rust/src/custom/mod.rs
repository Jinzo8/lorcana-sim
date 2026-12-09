//! Ports of the Python callables inside generic abilities: lorcana/custom.py, custom_cards1-5.py (named
//! functions and lambdas). data/abilities.json refers to them by key ("custom_cards1._bruno" for a named
//! function, "<card id>:<path>" for a lambda); `lookup` resolves the keys when the ability table loads.
//! tools/gen_abilities.py --sources lists every key with its Python source.

use std::collections::HashMap;
use std::sync::OnceLock;

use crate::game::Game;
use crate::generic::{AuraCtx, Ctx};
use crate::state::{Res, Uid};

pub mod c0;
pub mod c1;
pub mod c2;
pub mod c3;
pub mod c4;
pub mod c5;
pub mod kit;

/// A ported Python callable, by the role it plays in the ability data.
#[derive(Clone, Copy)]
pub enum Native {
    /// ("py", fn): fn(g, src, p, ctx)
    Effect(fn(&mut Game, Uid, u8, &mut Ctx) -> Res),
    /// ("fn", fn): fn(g, src, ctx) -> bool
    Cond(fn(&Game, Uid, &Ctx) -> bool),
    /// ("stat_fn", key, fn): fn(g, src, u) -> amount
    Stat(fn(&Game, Uid, Uid) -> i32),
    /// ("aflag", name, fn): fn(g, src, u, ctx) -> bool
    AFlag(fn(&Game, Uid, Uid, Option<AuraCtx>) -> bool),
    /// cost["can"]: fn(g, u) -> bool
    Can(fn(&Game, Uid) -> bool),
    /// cost["pay"]: fn(g, u) -> value stored in ctx["paid"]
    Pay(fn(&mut Game, Uid) -> Res<i32>),
    /// cost["other_exert"]: fn(g, src, x) -> bool
    Users(fn(&Game, Uid, Uid) -> bool),
    /// ("play_if", fn): fn(g, u, p) -> bool
    PlayIf(fn(&Game, Uid, u8) -> bool),
    /// ("shift_fn", fn): fn(g, u, base) -> cost or None
    ShiftFn(fn(&Game, Uid, Option<i32>) -> Option<i32>),
    /// ("move_fn", fn): fn(g, src, u, loc) -> change
    MoveFn(fn(&Game, Uid, Uid, Uid) -> i32),
    /// ("cost_fn", fn): fn(g, src, uid, p) -> change
    CostFn(fn(&Game, Uid, Uid, u8) -> i32),
    /// ("cost_self", fn): fn(g, uid, p) -> change
    CostSelf(fn(&Game, Uid, u8) -> i32),
}

pub type Entry = (&'static str, Native);

fn registry() -> &'static HashMap<&'static str, Native> {
    static R: OnceLock<HashMap<&'static str, Native>> = OnceLock::new();
    R.get_or_init(|| {
        let mut m = HashMap::new();
        for table in [c0::FNS, c1::FNS, c2::FNS, c3::FNS, c4::FNS, c5::FNS] {
            for (k, f) in table.iter() {
                assert!(m.insert(*k, *f).is_none(), "duplicate custom fn key {k}");
            }
        }
        m
    })
}

pub fn lookup(key: &str) -> Option<Native> {
    registry().get(key).copied()
}

impl std::fmt::Debug for Native {
    fn fmt(&self, f: &mut std::fmt::Formatter<'_>) -> std::fmt::Result {
        write!(f, "Native")
    }
}

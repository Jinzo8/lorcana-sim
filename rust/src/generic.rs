//! Abilities parsed from card text and the custom Core cards: a port of lorcana/generic.py. The ability data is
//! exported from Python (tools/gen_abilities.py -> data/abilities.json) and read here as `Val` trees, the same
//! tuples and dicts generic.py walks; Python callables inside it are ported in custom/*.rs.
//! Function names and order follow generic.py.

use std::sync::OnceLock;

use crate::abilities as ab;
use crate::cards::{card, db, CardDef, CardType};
use crate::custom::Native;
use crate::game::{Action, Game};
use crate::policy::{AskInfo, Choice, Modes};
use crate::state::{intern, CardInst, KMap, Mod, Res, Uid, Zone, NO_LOC};
use crate::val::Val;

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
    /// keys custom code stores in ctx
    pub extra: KMap,
}

impl Ctx {
    /// {"prev": prev, "player": p}: the shape of most engine events
    pub fn ev(prev: Vec<Uid>, p: u8) -> Ctx {
        Ctx { prev, player: Some(p), ..Default::default() }
    }
}

/// Extra argument of an aura flag check (Python passes the attacker uid or the asking player).
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum AuraCtx {
    Attacker(Uid),
    Player(u8),
}

pub struct Ability {
    pub name: &'static str,
    pub trigger: Val,
    pub effects: Val,
    pub cond: Val,
    pub once: bool,
    pub may: bool,
    pub cost: Val,
    pub text: &'static str,
    pub partial: bool,
    /// "once:" + text[:24]
    pub once_key: &'static str,
}

pub struct CardAbilities {
    pub by_trigger: Vec<(&'static str, Vec<Ability>)>,
    pub statics: Vec<Val>,
    pub activated: Vec<Ability>,
    /// static flags: name -> value (None, a condition tuple, a name or a number)
    pub flags: Vec<(&'static str, Val)>,
    pub unparsed: Vec<&'static str>,
}

impl CardAbilities {
    pub fn trig(&self, t: &str) -> &[Ability] {
        self.by_trigger.iter().find(|x| x.0 == t).map(|x| x.1.as_slice()).unwrap_or(&[])
    }
    pub fn has_trig(&self, t: &str) -> bool {
        self.by_trigger.iter().any(|x| x.0 == t)
    }
    pub fn flag(&self, k: &str) -> Option<&Val> {
        self.flags.iter().find(|x| x.0 == k).map(|x| &x.1)
    }
}

/// Engine-facing view of a card's static flags.
pub struct Flags<'a>(&'a CardAbilities);
impl Flags<'_> {
    pub fn has(&self, k: &str) -> bool {
        self.0.flag(k).is_some()
    }
    pub fn int(&self, k: &str) -> Option<i32> {
        self.0.flag(k).and_then(|v| v.opt_int())
    }
}

struct Table {
    abil: Vec<Option<CardAbilities>>,
    aura: Vec<bool>,
    ev: Vec<bool>,
}

static JSON: &str = include_str!("../data/abilities.json");

fn ability(v: &serde_json::Value) -> Ability {
    let text: &'static str = intern(v["text"].as_str().unwrap_or(""));
    let once_key = intern(&format!("once:{}", text.chars().take(24).collect::<String>()));
    Ability {
        name: intern(v["name"].as_str().unwrap_or("")),
        trigger: Val::from_json(&v["trigger"]),
        effects: Val::from_json(&v["effects"]),
        cond: Val::from_json(&v["cond"]),
        once: v["once"].as_bool().unwrap_or(false),
        may: v["may"].as_bool().unwrap_or(false),
        cost: Val::from_json(&v["cost"]),
        text,
        partial: v["partial"].as_bool().unwrap_or(false),
        once_key,
    }
}

fn table() -> &'static Table {
    static T: OnceLock<Table> = OnceLock::new();
    T.get_or_init(|| {
        let raw: serde_json::Map<String, serde_json::Value> = serde_json::from_str(JSON).expect("data/abilities.json");
        let n = db().cards.len();
        let mut abil: Vec<Option<CardAbilities>> = (0..n).map(|_| None).collect();
        for (id, a) in raw.iter() {
            let Some(d) = crate::cards::by_id(id) else { continue };
            let by_trigger = a["by_trigger"]
                .as_object()
                .unwrap()
                .iter()
                .map(|(t, l)| (intern(t), l.as_array().unwrap().iter().map(ability).collect()))
                .collect();
            let statics = a["statics"].as_array().unwrap().iter().map(Val::from_json).collect();
            let activated = a["activated"].as_array().unwrap().iter().map(ability).collect();
            let flags = a["flags"].as_object().unwrap().iter().map(|(k, v)| (intern(k), Val::from_json(v))).collect();
            let unparsed = a["unparsed"].as_array().unwrap().iter().map(|s| intern(s.as_str().unwrap())).collect();
            abil[d.idx as usize] = Some(CardAbilities { by_trigger, statics, activated, flags, unparsed });
        }
        let aura = abil.iter().map(|a| a.as_ref().map_or(false, |a| !a.statics.is_empty())).collect();
        let ev = abil
            .iter()
            .map(|a| a.as_ref().map_or(false, |a| a.by_trigger.iter().any(|(k, _)| k.starts_with("ev:"))))
            .collect();
        Table { abil, aura, ev }
    })
}

/// Parsed abilities of a card (None for hand-written cards and vanilla cards).
#[inline]
pub fn abil(idx: u16) -> Option<&'static CardAbilities> {
    table().abil.get(idx as usize).and_then(|a| a.as_ref())
}

/// Keys of custom functions referenced by the ability data that are not ported yet.
pub fn missing_fns() -> Vec<(&'static str, &'static str)> {
    fn walk(v: &Val, id: &'static str, out: &mut Vec<(&'static str, &'static str)>) {
        match v {
            Val::Fn(k, None) => out.push((id, k)),
            Val::List(l) => l.iter().for_each(|x| walk(x, id, out)),
            Val::Dict(l) => l.iter().for_each(|x| walk(&x.1, id, out)),
            Val::Run(r) => walk(r, id, out),
            _ => {}
        }
    }
    let mut out = Vec::new();
    for (i, a) in table().abil.iter().enumerate() {
        let Some(a) = a else { continue };
        let id = card(i as u16).id;
        for (_, l) in a.by_trigger.iter() {
            for x in l {
                walk(&x.effects, id, &mut out);
                walk(&x.cond, id, &mut out);
                walk(&x.cost, id, &mut out);
            }
        }
        for x in a.activated.iter() {
            walk(&x.effects, id, &mut out);
            walk(&x.cond, id, &mut out);
            walk(&x.cost, id, &mut out);
        }
        a.statics.iter().for_each(|s| walk(s, id, &mut out));
        a.flags.iter().for_each(|f| walk(&f.1, id, &mut out));
    }
    out.sort();
    out.dedup();
    out
}

pub fn has_aura(idx: u16) -> bool {
    table().aura.get(idx as usize).copied().unwrap_or(false)
}
pub fn has_ev(idx: u16) -> bool {
    table().ev.get(idx as usize).copied().unwrap_or(false)
}
pub fn has_trigger(idx: u16, trig: &str) -> bool {
    abil(idx).map_or(false, |a| a.has_trig(trig))
}
pub fn flags(idx: u16) -> Option<Flags<'static>> {
    abil(idx).filter(|a| !a.flags.is_empty()).map(Flags)
}
pub fn shift_onto_any(idx: u16) -> bool {
    abil(idx).map_or(false, |a| a.flag("shift_onto_any").is_some())
}
pub fn also_named(idx: u16) -> Option<&'static str> {
    abil(idx).and_then(|a| a.flag("also_named")).and_then(|v| v.opt_str())
}

// =========================================================================== conditions
pub fn cond_ok(g: &Game, src: Uid, cond: &Val, ctx: Option<&Ctx>) -> bool {
    if cond.is_none() {
        return true;
    }
    let c = g.c(src);
    let p = c.owner;
    let o = Game::opp(p);
    let pl = g.pl(p);
    let k = cond.at(0).str();
    let a = |i| cond.at(i);
    match k {
        "fn" => match a(1).native() {
            Native::Cond(f) => f(g, src, ctx.unwrap_or(&Ctx::default())),
            _ => panic!("cond fn role"),
        },
        "and" => cond_ok(g, src, a(1), ctx) && cond_ok(g, src, a(2), ctx),
        "not" => !cond_ok(g, src, a(1), ctx),
        "named" => {
            let (name, n, other) = (a(1).str(), a(2).int(), a(3).truthy());
            pl.play.iter().filter(|&&u| (u != src || !other) && named(g.c(u).d, name)).count() as i32 >= n
        }
        "cls" => {
            let (cls, n, other) = (a(1).str(), a(2).int(), a(3).truthy());
            g.chars(p).iter().filter(|&&u| (u != src || !other) && ab::has_class(g, u, cls)).count() as i32 >= n
        }
        "count" => {
            let (n, other) = (a(1).int(), a(2).truthy());
            g.chars(p).iter().filter(|&&u| u != src || !other).count() as i32 >= n
        }
        "kw_in_play" => g.chars(p).iter().any(|&u| granted(g, u, a(1).str())),
        "type_in_play" => {
            let n = if cond.len() > 2 { a(2).int() } else { 1 };
            pl.play.iter().filter(|&&u| g.c(u).d.type_str() == a(1).str()).count() as i32 >= n
        }
        "opp_more_lore" => g.pl(o).lore > pl.lore,
        "opp_more_cards" => g.pl(o).hand.len() > pl.hand.len(),
        "opp_more_ink" => g.pl(o).inkwell.len() > pl.inkwell.len(),
        "hand_max" => pl.hand.len() as i32 <= a(1).int(),
        "hand_min" => pl.hand.len() as i32 >= a(1).int(),
        "self_exerted" => c.exerted,
        "self_undamaged" => c.damage == 0,
        "self_damaged" => c.damage > 0,
        "self_str_min" => ab::strength(g, src, false) >= a(1).int(),
        "my_turn" => g.active == p,
        "opp_turn" => g.active != p,
        "played_this_turn" => {
            let t = a(1).str();
            let own = ctx.map_or(false, |x| x.self_type == Some(t));
            g.active == p && pl.played_types.get(t) > if own { 1 } else { 0 }
        }
        "played_cls_this_turn" => g.active == p && pl.played_types.get(&format!("cls:{}", a(1).str())) > 0,
        "has_under" => !c.under.is_empty(),
        "char_here" => g.chars(p).iter().any(|&u| g.c(u).at == src as i16),
        "shifted" => ctx.map_or(false, |x| x.shifted),
        "at_location" => c.at >= 0,
        "discarded_min" => pl.discarded_turn >= a(1).int(),
        "underdog" => p != g.first && pl.turns_taken <= 1 && g.active == p,
        "opp_has" => g.chars(o).iter().any(|&u| match_simple(g, u, a(1))),
        "own_has" => g.chars(p).iter().any(|&u| u != src && match_simple(g, u, a(1))),
        "opp_count" => g.chars(o).iter().filter(|&&u| match_simple(g, u, a(1))).count() as i32 >= a(2).int(),
        "any_in_play" => {
            let pool = if a(2).truthy() { g.chars(o).into_vec() } else { g.all_chars() };
            pool.iter().any(|&u| match_simple(g, u, a(1)))
        }
        "banished_this_turn" => match a(1).opt_str() {
            None => g.banished_turn > 0,
            Some(x) => g.banished_ids.iter().any(|&i| named(card(i), x) || card(i).class_list.contains(&x)),
        },
        "discard_has" => {
            let (typ, cls, n) = (a(1), a(2), a(3).int());
            pl.discard
                .iter()
                .filter(|&&u| type_ok(g.c(u).d, typ.opt_str()) && (cls.is_none() || g.c(u).d.has_class(cls.str())))
                .count() as i32
                >= n
        }
        "discard_named" => pl.discard.iter().any(|&u| named(g.c(u).d, a(1).str())),
        "being_challenged" => g.challenge_ctx.map_or(false, |x| x.1 == src),
        "opp_lore_max" => g.pl(o).lore <= a(1).int(),
        "opp_lore_min" => g.pl(o).lore >= a(1).int(),
        "lore_min" => pl.lore >= a(1).int(),
        "ink_min" => pl.inkwell.len() as i32 >= a(1).int(),
        "challenged_this_turn" => pl.challenged_turn > 0,
        "quested_this_turn" => pl.quested_turn > 0,
        "ink_drop" => pl.ink_drops > 0,
        "own_under" => pl.play.iter().any(|&u| !g.c(u).under.is_empty()),
        "discard_min" => pl.discard.len() as i32 >= a(1).int(),
        "ink_all_exerted" => pl.inkwell.iter().all(|&u| g.c(u).exerted),
        _ => false,
    }
}

/// Python _named: name, one of a dual name, or the full name.
pub fn named(d: &CardDef, name: &str) -> bool {
    d.name == name || d.name_parts.iter().any(|n| *n == name) || d.full() == name
}

pub fn type_ok(d: &CardDef, typ: Option<&str>) -> bool {
    match typ {
        None | Some("card") => true,
        Some("song") => d.song,
        Some(t) => d.type_str() == t,
    }
}

fn match_simple(g: &Game, u: Uid, f: &Val) -> bool {
    let c = g.c(u);
    if f.get("exerted").truthy() && !c.exerted {
        return false;
    }
    if f.get("ready").truthy() && c.exerted {
        return false;
    }
    if f.get("damaged").truthy() && c.damage == 0 {
        return false;
    }
    let cls = f.get("cls");
    if cls.truthy() && !cls.list().iter().any(|x| ab::has_class(g, u, x.str())) {
        return false;
    }
    let sm = f.get("stat_min");
    if sm.truthy() {
        let (stat, n) = (sm.at(0).str(), sm.at(1).int());
        let v = match stat {
            "str" => ab::strength(g, u, false),
            "wp" => ab::willpower(g, u),
            _ => ab::lore_value(g, u),
        };
        if v < n {
            return false;
        }
    }
    true
}

// =========================================================================== targets
/// Cards matching a target spec, from player p's point of view.
pub fn candidates(g: &Game, p: u8, spec: &Val, src: Uid, ctx: &Ctx) -> Vec<Uid> {
    let sc = spec.get("scope").str();
    if sc == "self" {
        return if g.c(src).zone == Zone::Play { vec![src] } else { vec![] };
    }
    if sc == "prev" {
        return ctx.prev.iter().copied().filter(|&u| g.c(u).zone == Zone::Play).collect();
    }
    let types = spec.get("types");
    let any_card = types.contains_str("card");
    let side = spec.get("side").str();
    let players: Vec<u8> = match side {
        "own" => vec![p],
        "opp" => vec![Game::opp(p)],
        _ => vec![p, Game::opp(p)],
    };
    let mut out = Vec::new();
    for q in players {
        for &u in g.pl(q).play.iter() {
            let c = g.c(u);
            let d = c.d;
            let tok = if types.truthy() { types.contains_str(d.type_str()) } else { d.is_char() };
            if !tok && !any_card {
                continue;
            }
            if spec.get("other").truthy() && u == src {
                continue;
            }
            if spec.get("exerted").truthy() && !c.exerted {
                continue;
            }
            if spec.get("ready").truthy() && c.exerted {
                continue;
            }
            if spec.get("damaged").truthy() && c.damage == 0 {
                continue;
            }
            if spec.get("undamaged").truthy() && c.damage > 0 {
                continue;
            }
            let cls = spec.get("cls");
            if cls.truthy() && !cls.list().iter().any(|x| ab::has_class(g, u, x.str())) {
                continue;
            }
            let nm = spec.get("name");
            if nm.truthy() && !named(d, nm.str()) {
                continue;
            }
            if spec.has("str_max") && ab::strength(g, u, false) > spec.get("str_max").int() {
                continue;
            }
            if spec.has("str_min") && ab::strength(g, u, false) < spec.get("str_min").int() {
                continue;
            }
            if spec.has("cost_max") && d.cost > spec.get("cost_max").int() {
                continue;
            }
            if spec.has("cost_min") && d.cost < spec.get("cost_min").int() {
                continue;
            }
            let kw = spec.get("kw");
            if kw.truthy() && !granted(g, u, kw.str()) {
                continue;
            }
            if spec.get("has_under").truthy() && c.under.is_empty() {
                continue;
            }
            if spec.get("here").truthy() && c.at != src as i16 {
                continue;
            }
            out.push(u);
        }
    }
    if sc == "chosen" {
        out = ab::choosable(g, p, out);
    }
    out
}

/// 'Opponents must choose this character for actions and abilities if able.'
pub fn must_choose(g: &Game, p: u8, opts: Vec<Uid>) -> Vec<Uid> {
    if g.has_auras() && !opts.is_empty() {
        let forced: Vec<Uid> =
            opts.iter().copied().filter(|&u| aura_flag(g, u, "must_choose", Some(AuraCtx::Player(p)))).collect();
        if !forced.is_empty() {
            return forced;
        }
    }
    opts
}

/// Ask p to pick up to n targets.
pub fn pick(g: &mut Game, p: u8, kind: &'static str, opts: Vec<Uid>, may: bool, n: i32, info: &AskInfo) -> Res<Vec<Uid>> {
    let mut out = Vec::new();
    let mut opts = must_choose(g, p, opts);
    let mut asks: Vec<usize> = Vec::new();
    for i in 0..n {
        if opts.is_empty() {
            break;
        }
        let mut inf = info.clone();
        inf.may = may || i > 0;
        inf.max = Some(n - i);
        let mut x = g.ask_card_i(p, kind, &opts, &inf);
        if let Some(a) = g.last_ask(p) {
            asks.push(a);
        }
        if x.is_none() {
            if !(may || i > 0) && !opts.is_empty() {
                x = Some(opts[0]);
            } else {
                break;
            }
        }
        let x = x.unwrap();
        out.push(x);
        crate::state::remove_val(&mut opts, x);
        if !asks.is_empty() {
            g.options_shrunk(p, &asks, opts.len());
        }
        if g.has_evs() {
            emit(g, "chosen", Ctx { prev: vec![x], player: Some(p), kind: Some(kind), ..Default::default() })?;
        }
    }
    Ok(out)
}

// =========================================================================== effects
/// Resolve ability ab of card src.
pub fn run(g: &mut Game, src: Uid, ab: &'static Ability, ctx: &Ctx) -> Res {
    let idx = g.c(src).d.idx;
    crate::stats::around(g, idx, crate::stats::Hook::Trigger, |g| run_0(g, src, ab, ctx))
}

fn run_0(g: &mut Game, src: Uid, ab: &'static Ability, ctx: &Ctx) -> Res {
    let mut ctx = ctx.clone();
    let p = ctx.controller.unwrap_or(g.c(src).owner);
    if ab.once {
        if g.c(src).used.has(ab.once_key) {
            return Ok(());
        }
        g.cm(src).used.add(ab.once_key);
    }
    if !ab.cond.is_none() && !cond_ok(g, src, &ab.cond, Some(&ctx)) {
        return Ok(());
    }
    let cost = &ab.cost;
    if cost.get("optional").truthy() {
        let ink = cost.get("ink").int();
        if ink != 0 {
            if g.ink_available(p) < ink
                || g.ask_yes_no(p, "may_pay", &AskInfo { amount: Some(ink), uid: Some(src), effects: Some(&ab.effects), ctx: Some(&ctx), ..Default::default() })
                    == Some(false)
            {
                return Ok(());
            }
            g.pay_ink(p, ink)?;
        }
        if cost.get("discard").truthy() {
            if g.pl(p).hand.is_empty()
                || g.ask_yes_no(p, "may_discard_for", &AskInfo { uid: Some(src), effects: Some(&ab.effects), ctx: Some(&ctx), ..Default::default() }) == Some(false)
            {
                return Ok(());
            }
            let hand = g.pl(p).hand.clone();
            let x = ab::py_or_first(g.ask_card(p, "discard_own", &hand, false), &hand);
            g.move_to(x, Zone::Discard)?;
        }
    }
    run_effects(g, src, p, &ab.effects, &mut ctx)
}

pub fn run_effects(g: &mut Game, src: Uid, p: u8, effects: &Val, ctx: &mut Ctx) -> Res {
    for e in effects.list() {
        if g.ended {
            return Ok(());
        }
        if g.track_calls {
            // Python _effect: g.cur_call = (src, p, e, ctx) while the effect runs
            let was = g.cur_call.replace(std::rc::Rc::new(CurCall { src, p, e: e.clone(), ctx: ctx.clone() }));
            let r = effect(g, src, p, e, ctx);
            g.cur_call = was;
            r?;
        } else {
            effect(g, src, p, e, ctx)?;
        }
    }
    Ok(())
}

/// Python g.cur_call: (src, player, effect, ctx) of the generic effect being resolved. The ctx is as it was when
/// the effect started (Python keeps a reference to the live dict; no effect changes it before its own choice).
#[derive(Clone, Debug)]
pub struct CurCall {
    pub src: Uid,
    pub p: u8,
    pub e: Val,
    pub ctx: Ctx,
}

/// generic._effect1: run one effect (no `cur_call` bookkeeping), for a bot replaying the effect on a copy
pub fn effect1(g: &mut Game, src: Uid, p: u8, e: &Val, ctx: &mut Ctx) -> Res {
    effect(g, src, p, e, ctx)
}

fn players_for(who: &str, p: u8, o: u8) -> Vec<u8> {
    match who {
        "you" => vec![p],
        "opp" => vec![o],
        _ => vec![p, o],
    }
}

fn effect(g: &mut Game, src: Uid, p: u8, e: &Val, ctx: &mut Ctx) -> Res {
    let k = e.at(0).str();
    let o = Game::opp(p);
    let a = |i| e.at(i);
    match k {
        "py" => match a(1) {
            Val::Run(effs) => run_effects(g, src, p, effs, ctx)?,
            f => match f.native() {
                Native::Effect(f) => f(g, src, p, ctx)?,
                _ => panic!("py effect role"),
            },
        },
        "ifelse" => {
            let branch = if cond_ok(g, src, a(1), Some(ctx)) { a(2) } else { a(3) };
            run_effects(g, src, p, branch, ctx)?;
        }
        "may" => {
            if g.ask_yes_no(p, "may_effect", &AskInfo { uid: Some(src), effects: Some(a(1)), ctx: Some(&*ctx), ..Default::default() }) == Some(false) {
                ctx.did = Some(false);
                return Ok(());
            }
            ctx.did = Some(true);
            let was = ctx.may;
            ctx.may = true;
            run_effects(g, src, p, a(1), ctx)?;
            ctx.may = was;
        }
        "if" => {
            if cond_ok(g, src, a(1), Some(ctx)) {
                run_effects(g, src, p, a(2), ctx)?;
            }
        }
        "ifdo" => {
            if ctx.did.unwrap_or(true) {
                run_effects(g, src, p, a(1), ctx)?;
            }
        }
        "choose" => {
            let modes = a(1);
            let opts: Vec<Choice> = (0..modes.len() as i32).map(Choice::Int).collect();
            let i = g.ask(p, "choose_mode", &opts, &AskInfo { src: Some(src), modes: Some(Modes::Generic(modes)), ..Default::default() });
            run_effects(g, src, p, modes.at(i.unwrap_or(0)), ctx)?;
        }
        "self_to_hand" => {
            if g.c(src).zone == Zone::Discard {
                g.move_to(src, Zone::Hand)?;
            }
        }
        "boost_free" => {
            let opts: Vec<Uid> = g.pl(p).play.iter().copied().filter(|&u| g.c(u).d.boost.is_some()).collect();
            if !opts.is_empty() && !g.pl(p).deck.is_empty() {
                if let Some(x) = g.ask_card_i(p, "buff", &opts, &AskInfo { may: true, effect: Some("boost_free"), ..Default::default() }) {
                    g.put_under(x)?;
                }
            }
        }
        "discard_hand" => {
            for x in g.pl(p).hand.clone() {
                g.move_to(x, Zone::Discard)?;
            }
        }
        "discard_random" => {
            for _ in 0..a(1).int() {
                if !g.pl(p).hand.is_empty() {
                    let hand = g.pl(p).hand.clone();
                    let x = *g.rng.choice(&hand);
                    g.move_to(x, Zone::Discard)?;
                }
            }
        }
        "mill" => {
            for _ in 0..a(1).int() {
                if let Some(&x) = g.pl(p).deck.first() {
                    g.move_to(x, Zone::Discard)?;
                }
            }
        }
        "draw" => {
            let (who, n) = (a(1).str(), a(2).int().max(0) as usize);
            if who == "each" {
                for q in [p, o] {
                    g.draw(q, n)?;
                }
            } else {
                g.draw(p, n)?;
            }
        }
        "lore" => {
            let (who, n) = (a(1).str(), a(2).int());
            for q in players_for(who, p, o) {
                if n > 0 {
                    g.gain_lore(q, n);
                } else {
                    let l = g.pl(q).lore;
                    g.plm(q).lore = (l + n).max(0);
                }
            }
            g.state_check()?;
        }
        "ink_top" => g.ink_top_of_deck(p, a(1).truthy())?,
        "ink_drop" => {
            g.get_drop(p, a(2).int())?;
            if a(1).is_str("each") {
                g.get_drop(o, a(2).int())?;
            }
        }
        "ink_self" => {
            if matches!(g.c(src).zone, Zone::Play | Zone::Resolving | Zone::Discard | Zone::Hand) {
                leave_play(g, src, Zone::Inkwell, true)?;
                g.move_to(src, Zone::Inkwell)?;
                g.cm(src).exerted = true;
            }
        }
        "ink_from_hand" => {
            let t = a(1).opt_str();
            let opts: Vec<Uid> =
                g.pl(p).hand.iter().copied().filter(|&u| t.is_none() || Some(g.c(u).d.type_str()) == t).collect();
            if !opts.is_empty() {
                if let Some(x) = g.ask_card(p, "ink_from_hand", &opts, true) {
                    g.move_to(x, Zone::Inkwell)?;
                    if e.len() < 3 || a(2).truthy() {
                        g.cm(x).exerted = true;
                    }
                }
            }
        }
        "ink_target" => {
            let kind = if a(1).get("side").is_str("own") { "ink_own" } else { "debuff" };
            for u in targets(g, p, a(1), src, ctx, kind, AskInfo { effect: Some("ink_target"), ..Default::default() })? {
                leave_play(g, u, Zone::Inkwell, true)?;
                g.move_to(u, Zone::Inkwell)?;
                g.cm(u).exerted = e.len() < 3 || a(2).truthy();
            }
        }
        "must_quest" => {
            for u in candidates(g, p, a(1), src, ctx) {
                g.cm(u).mods.push(Mod { key: "must_quest", amount: 1, until: p as i8 });
            }
        }
        "discard" => {
            let (who, n) = (a(1).str(), a(2).int());
            let qs = match who {
                "opp" => vec![o],
                "you" => vec![p],
                _ => vec![p, o],
            };
            for q in qs {
                for _ in 0..n {
                    let h = g.pl(q).hand.clone();
                    if h.is_empty() {
                        break;
                    }
                    let x = ab::py_or_first(g.ask_card(q, "discard_own", &h, false), &h);
                    g.move_to(x, Zone::Discard)?;
                }
            }
        }
        "opp_banishes" => {
            let opts = g.chars(o);
            if !opts.is_empty() {
                let x = match g.ask_card(o, "banish_own", &opts, false) {
                    Some(x) if x != 0 => x, // PY_QUIRK: `or min(...)`
                    _ => *opts.iter().min_by_key(|&&u| g.c(u).d.cost).unwrap(),
                };
                g.banish(x)?;
            }
        }
        "opp_exerts" => {
            let opts: Vec<Uid> = g.chars(o).into_iter().filter(|&u| !g.c(u).exerted).collect();
            if !opts.is_empty() {
                let x = ab::py_or_first(g.ask_card(o, "exert_own", &opts, false), &opts);
                g.cm(x).exerted = true;
            }
        }
        "discount" => {
            let n = a(1).int();
            if a(2).truthy() {
                let cls: Vec<&'static str> = a(2).str().split(" or ").map(|c| intern(c.trim())).collect();
                g.plm(p).class_discounts.push((n, cls));
            } else {
                g.plm(p).discounts.push(n);
            }
        }
        "discount_type" => {
            let t = a(2).str();
            g.plm(p).type_discounts.add(t, a(1).int());
        }
        "look" => look(g, p, a(1).int() as usize, a(2), a(3).int())?,
        "look_ink" => {
            // How Far I'll Go: one of the top n into your hand, the rest into your inkwell facedown
            let top: Vec<Uid> = g.pl(p).deck.iter().take(a(1).int() as usize).copied().collect();
            if !top.is_empty() {
                let x = g.ask_card(p, "look_take", &top, false).unwrap_or(top[0]);
                g.move_to(x, Zone::Hand)?;
                for &u in top.iter().filter(|&&u| u != x) {
                    g.move_to(u, Zone::Inkwell)?;
                    g.cm(u).exerted = a(2).truthy();
                }
            }
        }
        "loot_per" => {
            // Tramp - Street-Smart Dog: draw a card for each ..., then choose and discard that many
            let n = count_for_each(g, src, a(1).str()).max(0) as usize;
            if n > 0 {
                g.draw(p, n)?;
                for _ in 0..n {
                    let h = g.pl(p).hand.clone();
                    if h.is_empty() {
                        break;
                    }
                    let x = ab::py_or_first(g.ask_card(p, "discard_own", &h, false), &h);
                    g.move_to(x, Zone::Discard)?;
                }
            }
        }
        "scry" => {
            let top: Vec<Uid> = g.pl(p).deck.iter().take(a(1).int() as usize).copied().collect();
            if !top.is_empty() {
                let keep = g.ask_card(p, "scry_top", &top, true);
                let rest: Vec<Uid> = top.into_iter().filter(|&u| Some(u) != keep).collect();
                g.put_bottom(p, &rest);
            }
        }
        "reveal_hand" => {
            for u in g.pl(o).hand.clone() {
                g.plm(o).known_hand.add(u);
            }
        }
        "from_discard" => {
            let (f, n) = (a(1), a(2).int());
            for _ in 0..n {
                let opts: Vec<Uid> = g.pl(p).discard.iter().copied().filter(|&u| card_ok(g.c(u).d, f)).collect();
                if opts.is_empty() {
                    break;
                }
                match g.ask_card(p, "return_to_hand", &opts, true) {
                    None => break,
                    Some(x) => g.move_to(x, Zone::Hand)?,
                }
            }
        }
        "play_free" => {
            let (zone, f) = (a(1).str(), a(2));
            let pool = if zone == "discard" { g.pl(p).discard.clone() } else { g.pl(p).hand.clone() };
            let opts: Vec<Uid> = pool.into_iter().filter(|&u| u != src && card_ok(g.c(u).d, f)).collect();
            if !opts.is_empty() {
                let kind = if zone == "discard" { "play_from_discard" } else { "play_free" };
                if let Some(x) = g.ask_card(p, kind, &opts, true) {
                    g.play_for_free(p, x)?;
                    ctx.prev = vec![x];
                }
            }
        }
        "damage" => {
            let (spec, n) = (a(1), a(2).int());
            let ts = targets(g, p, spec, src, ctx, "damage", AskInfo { amount: Some(n), effect: Some("damage"), ..Default::default() })?;
            let ignore = if e.len() > 3 { a(3).truthy() } else { false };
            for &u in ts.iter() {
                g.deal_damage(u, n, Some(src), ignore)?;
            }
            ctx.prev = ts;
            g.state_check()?;
        }
        "put_damage" => {
            let n = a(2).int();
            let ts = targets(g, p, a(1), src, ctx, "damage", AskInfo { amount: Some(n), effect: Some("put_damage"), ..Default::default() })?;
            for &u in ts.iter() {
                g.put_damage(u, n);
            }
            ctx.prev = ts;
            g.state_check()?;
        }
        "banish" => {
            let ts = targets(g, p, a(1), src, ctx, "banish", AskInfo::default())?;
            ctx.did = Some(!ts.is_empty());
            g.banish_together(&ts)?;
            ctx.prev = ts;
        }
        "bounce" => {
            let kind = if a(1).get("side").is_str("own") { "bounce_own" } else { "bounce" };
            let ts = targets(g, p, a(1), src, ctx, kind, AskInfo::default())?;
            ctx.did = Some(!ts.is_empty());
            for &u in ts.iter() {
                leave_play(g, u, Zone::Hand, true)?;
                g.move_to(u, Zone::Hand)?;
            }
            ctx.prev = ts;
        }
        "tuck" => {
            let ts = targets(g, p, a(1), src, ctx, "banish", AskInfo { effect: Some("tuck"), ..Default::default() })?;
            for &u in ts.iter() {
                let owner = g.c(u).owner;
                leave_play(g, u, Zone::Deck, true)?;
                g.move_to(u, Zone::Deck)?;
                g.put_bottom(owner, &[u]);
            }
            ctx.prev = ts;
        }
        "heal" => {
            let n = a(2).int();
            let ts = targets(g, p, a(1), src, ctx, "heal", AskInfo { amount: Some(n), ..Default::default() })?;
            let mut healed = 0;
            for &u in ts.iter() {
                let before = g.c(u).damage;
                g.heal(u, n)?;
                healed += before - g.c(u).damage;
            }
            ctx.did = Some(healed > 0);
            ctx.prev = ts;
        }
        "exert" => {
            let ts = targets(g, p, a(1), src, ctx, "debuff", AskInfo { exert: true, effect: Some("exert"), ..Default::default() })?;
            for &u in ts.iter() {
                if !g.c(u).exerted {
                    g.cm(u).exerted = true;
                    if g.has_evs() {
                        let owner = g.c(u).owner;
                        emit(g, "exert", Ctx::ev(vec![u], owner))?;
                    }
                }
            }
            ctx.prev = ts;
        }
        "ready" => {
            let ts = targets(g, p, a(1), src, ctx, "ready_target", AskInfo::default())?;
            for &u in ts.iter() {
                g.cm(u).exerted = false;
            }
            ctx.prev = ts;
        }
        "move_damage" => {
            let n0 = a(3).int();
            let aa = targets(g, p, a(1), src, ctx, "heal", AskInfo { amount: Some(n0), effect: Some("move_damage_from"), ..Default::default() })?;
            if !aa.is_empty() {
                let n = n0.min(g.c(aa[0]).damage);
                let bb = targets(g, p, a(2), src, ctx, "damage", AskInfo { amount: Some(n), effect: Some("move_damage_to"), ..Default::default() })?;
                if !bb.is_empty() && n != 0 {
                    g.heal(aa[0], n)?;
                    g.put_damage(bb[0], n);
                    g.state_check()?;
                }
            }
        }
        "mods" => {
            let (spec, changes, dur) = (a(1), a(2), a(3));
            let good = changes.list().iter().all(|ch| {
                (ch.at(0).is_str("grant") && !ch.at(1).is_str("reckless")) || (ch.at(0).is_str("mod") && ch.at(2).int() > 0)
            });
            let info = AskInfo {
                effect: Some("mods"),
                changes: Some(changes),
                polarity: Some(crate::decision::changes_polarity(changes)),
                ..Default::default()
            };
            let ts = targets(g, p, spec, src, ctx, if good { "buff" } else { "debuff" }, info)?;
            for &u in ts.iter() {
                apply_changes(g, u, changes, dur.str(), p);
            }
            ctx.prev = ts;
        }
        "cant" => {
            let ts = targets(g, p, a(1), src, ctx, "debuff", AskInfo { cant: Some(a(2)), effect: Some("cant"), ..Default::default() })?;
            for &u in ts.iter() {
                for w in a(2).list() {
                    let key = intern(&format!("cant_{}", w.str()));
                    if a(3).is_str("turn") {
                        g.cm(u).tmp.set(key, 1);
                    } else {
                        g.cm(u).mods.push(Mod { key, amount: 1, until: p as i8 });
                    }
                }
            }
            ctx.prev = ts;
        }
        _ => {}
    }
    Ok(())
}

pub fn targets(g: &mut Game, p: u8, spec: &Val, src: Uid, ctx: &mut Ctx, kind: &'static str, info: AskInfo) -> Res<Vec<Uid>> {
    let mut opts = candidates(g, p, spec, src, ctx);
    if spec.get("scope").is_str("chosen") {
        if spec.get("other").truthy() && !ctx.picked.is_empty() {
            opts.retain(|u| !ctx.picked.contains(u));
        }
        let upto = spec.get("upto");
        let may = upto.truthy() || ctx.may;
        let n = if spec.has("upto") { upto.int() } else { 1 };
        let out = pick(g, p, kind, opts, may, n, &info)?;
        ctx.picked.extend(out.iter().copied());
        return Ok(out);
    }
    Ok(opts)
}

pub fn apply_changes(g: &mut Game, u: Uid, changes: &Val, dur: &str, p: u8) {
    for ch in changes.list() {
        let (key, n) = if ch.at(0).is_str("mod") {
            (ch.at(1).str(), ch.at(2).int())
        } else {
            (intern(&format!("kw:{}", ch.at(1).str())), ch.at(2).int())
        };
        let c = g.cm(u);
        if dur == "turn" {
            c.tmp.add(key, n);
        } else {
            c.mods.push(Mod { key, amount: n, until: p as i8 });
        }
    }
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

pub fn card_ok(d: &CardDef, f: &Val) -> bool {
    if !f.truthy() {
        return true;
    }
    let alts = f.get("any");
    if alts.truthy() {
        let mut ok = false;
        for a in alts.list() {
            let t = a.get("type").opt_str();
            if !matches!(t, None | Some("card")) && !type_ok(d, t) {
                continue;
            }
            let cls = a.get("cls");
            if cls.truthy() && !d.has_class(cls.str()) && !(cls.is_str("Song") && d.song) {
                continue;
            }
            let nm = a.get("name");
            if nm.truthy() && !named(d, nm.str()) {
                continue;
            }
            ok = true;
            break;
        }
        if !ok {
            return false;
        }
    }
    if f.has("cost_max") && d.cost > f.get("cost_max").int() {
        return false;
    }
    if f.has("cost_min") && d.cost < f.get("cost_min").int() {
        return false;
    }
    true
}

fn look(g: &mut Game, p: u8, n: usize, f: &Val, take: i32) -> Res {
    let top: Vec<Uid> = g.pl(p).deck.iter().take(n).copied().collect();
    let mut taken: Vec<Uid> = Vec::new();
    for _ in 0..take {
        let opts: Vec<Uid> = top.iter().copied().filter(|u| !taken.contains(u) && card_ok(g.c(*u).d, f)).collect();
        if opts.is_empty() {
            break;
        }
        match g.ask_card_i(p, "look_take", &opts, &AskInfo { allow_none: Some(true), ..Default::default() }) {
            None => break,
            Some(x) => taken.push(x),
        }
    }
    for &u in taken.iter() {
        g.move_to(u, Zone::Hand)?;
    }
    let rest: Vec<Uid> = top.into_iter().filter(|u| !taken.contains(u)).collect();
    g.put_bottom(p, &rest);
    Ok(())
}

// =========================================================================== events
/// Engine event: run every 'ev:<ev>' ability of cards in play.
pub fn emit(g: &mut Game, ev: &str, ctx: Ctx) -> Res {
    bagged(g, |g| {
        let key = format!("ev:{ev}");
        for q in [g.active, 1 - g.active] {
            for u in g.pl(q).play.clone() {
                let c = g.c(u);
                if g.ev_ids.contains(&c.d.idx) && c.zone == Zone::Play {
                    for a in abil(c.d.idx).unwrap().trig(&key) {
                        if a.trigger.len() < 2 || ev_ok(g, u, a.trigger.at(1), &ctx) {
                            trigger(g, u, a, &ctx)?;
                        }
                    }
                }
            }
        }
        Ok(())
    })
}

/// Filter of a parsed event trigger: "self" (the event is about this card), "here" (a character moved to this
/// location), "own" / "opp" (the event's player, or the controller of the card it is about).
fn ev_ok(g: &Game, u: Uid, who: &Val, ctx: &Ctx) -> bool {
    if who.is_str("self") {
        return ctx.prev.contains(&u);
    }
    if who.is_str("here") {
        return ctx.loc == Some(u);
    }
    let owner = g.c(u).owner;
    let pl = ctx.player.or_else(|| ctx.prev.first().map(|&x| g.c(x).owner));
    if who.is_str("own") {
        return pl == Some(owner);
    }
    if who.is_str("opp") {
        return pl.is_some_and(|x| x != owner);
    }
    true
}

/// Continuous rule effects from cards in play: statics ("aflag", name, fn(g, src, u, ctx) -> bool).
/// Per card def: the names of its "aflag" statics (`aura_flag` skips cards without the name asked for).
pub(crate) fn aflag_names(idx: u16) -> &'static [&'static str] {
    static T: OnceLock<Vec<Vec<&'static str>>> = OnceLock::new();
    let t = T.get_or_init(|| {
        (0..db().cards.len())
            .map(|i| {
                abil(i as u16)
                    .map(|a| &a.statics[..])
                    .unwrap_or(&[])
                    .iter()
                    .filter(|st| st.at(0).is_str("aflag"))
                    .map(|st| st.at(1).str())
                    .collect()
            })
            .collect()
    });
    t.get(idx as usize).map(|v| &v[..]).unwrap_or(&[])
}

pub fn aura_flag(g: &Game, u: Uid, name: &str, ctx: Option<AuraCtx>) -> bool {
    if !g.has_auras() || !g.aura_flags.contains(&name) {
        return false;
    }
    for q in 0..2u8 {
        for &s in g.pl(q).play.iter() {
            let sd = g.c(s).d.idx;
            if g.aura_ids.contains(&sd) && aflag_names(sd).contains(&name) {
                for st in abil(sd).unwrap().statics.iter() {
                    if st.at(0).is_str("aflag") && st.at(1).is_str(name) {
                        if let Native::AFlag(f) = st.at(2).native() {
                            if f(g, s, u, ctx) {
                                return true;
                            }
                        }
                    }
                }
            }
        }
    }
    false
}


// =========================================================================== the bag
// Triggered abilities raised by one event wait in the bag (CR 6.2.3) and are resolved after it: the active player
// resolves all of theirs first, choosing the order when they have more than one (ask kind "order", options the
// entries' ids), then the other player. Triggers raised while the bag resolves join it, so the active player again
// picks among everything waiting. "If" conditions are checked when an ability resolves (run -> cond_ok), and a
// game state check follows every resolution (CR 1.8). Actions and activated abilities resolve at once; only these
// trigger hooks use the bag. Hand-written cards in abilities.rs fire their own triggers outside the bag.

/// engine globals an ability may read when it resolves; kept as they were when it triggered (Python _BAG_STATE)
#[derive(Clone, Debug)]
pub struct BagState {
    banish_info: crate::game::BanishInfo,
    challenge_ctx: Option<(Uid, Uid)>,
    banish_batch: Vec<Uid>,
    singers: Vec<Uid>,
}

impl BagState {
    fn take(g: &Game) -> BagState {
        BagState {
            banish_info: g.banish_info.clone(),
            challenge_ctx: g.challenge_ctx,
            banish_batch: g.banish_batch.clone(),
            singers: g.singers.clone(),
        }
    }
    fn put(self, g: &mut Game) {
        g.banish_info = self.banish_info;
        g.challenge_ctx = self.challenge_ctx;
        g.banish_batch = self.banish_batch;
        g.singers = self.singers;
    }
}

#[derive(Clone)]
pub struct BagEntry {
    pub id: i32,
    pub controller: u8,
    pub source: Uid,
    pub ability: &'static Ability,
    pub ctx: Ctx,
    state: BagState,
}

/// A triggered ability of card u: into the bag while one is open, else resolved at once.
pub fn trigger(g: &mut Game, u: Uid, ab: &'static Ability, ctx: &Ctx) -> Res {
    if g.bag.is_none() {
        return run(g, u, ab, ctx);
    }
    let p = ctx.controller.unwrap_or(g.c(u).owner);
    g.bag_seq += 1;
    let e = BagEntry { id: g.bag_seq, controller: p, source: u, ability: ab, ctx: ctx.clone(), state: BagState::take(g) };
    g.bag.as_mut().unwrap().push(e);
    Ok(())
}

/// Python `with bag_scope(g):` (and the @_bagged hooks): the triggers `f` raises wait in the bag, and are resolved
/// when the outermost scope closes.
pub fn bagged<T>(g: &mut Game, f: impl FnOnce(&mut Game) -> Res<T>) -> Res<T> {
    let outer = g.bag.is_none();
    if outer {
        g.bag = Some(vec![]);
    }
    let r = f(g);
    if !outer {
        return r;
    }
    let r = match r {
        Ok(x) => resolve_bag(g).map(|_| x),
        Err(e) => Err(e),
    };
    g.bag = None;
    r
}

fn resolve_bag(g: &mut Game) -> Res {
    loop {
        if g.ended {
            return Ok(());
        }
        let bag = g.bag.as_ref().unwrap();
        if bag.is_empty() {
            return Ok(());
        }
        let a = g.active;
        let mut group: Vec<usize> = (0..bag.len()).filter(|&i| bag[i].controller == a).collect();
        if group.is_empty() {
            group = (0..bag.len()).filter(|&i| bag[i].controller != a).collect();
        }
        let pick = if group.len() > 1 {
            let p = bag[group[0]].controller;
            let opts: Vec<Choice> = group.iter().map(|&i| Choice::Int(bag[i].id)).collect();
            // default: the order the engine raised them in (what the sim always did)
            let info = AskInfo { default: Some(Some(opts[0])), ..Default::default() };
            let j = g.ask(p, "order", &opts, &info).unwrap_or(0);
            group[j]
        } else {
            group[0]
        };
        let e = g.bag.as_mut().unwrap().remove(pick);
        resolve_entry(g, e)?;
    }
}

fn resolve_entry(g: &mut Game, e: BagEntry) -> Res {
    let saved = BagState::take(g);
    e.state.put(g);
    let r = run(g, e.source, e.ability, &e.ctx);
    saved.put(g);
    r?;
    if !g.ended {
        g.state_check()?;
    }
    Ok(())
}

// =========================================================================== hooks
pub fn fire(g: &mut Game, uid: Uid, trig: &str, ctx: Ctx) -> Res {
    let Some(a) = abil(g.c(uid).d.idx) else { return Ok(()) };
    bagged(g, |g| {
        for x in a.trig(trig) {
            trigger(g, uid, x, &ctx)?;
        }
        Ok(())
    })
}

pub fn on_play(g: &mut Game, uid: Uid, shifted: bool) -> Res {
    bagged(g, |g| on_play_1(g, uid, shifted))
}

fn on_play_1(g: &mut Game, uid: Uid, shifted: bool) -> Res {
    let d = g.c(uid).d;
    let Some(a) = abil(d.idx) else { return Ok(()) };
    if d.is(CardType::Action) {
        let ctx = Ctx { self_type: Some(if d.song { "song" } else { "action" }), ..Default::default() };
        for x in a.trig("action") {
            run(g, uid, x, &ctx)?; // an action resolves at once
        }
    } else {
        let ctx = Ctx { shifted, self_type: Some(d.type_str()), ..Default::default() };
        for x in a.trig("play") {
            trigger(g, uid, x, &ctx)?;
        }
    }
    Ok(())
}

/// 'Whenever you play a ...' triggers on the player's other cards.
pub fn after_play_any(g: &mut Game, uid: Uid) -> Res {
    bagged(g, |g| after_play_any_1(g, uid))
}

fn after_play_any_1(g: &mut Game, uid: Uid) -> Res {
    let p = g.c(uid).owner;
    let d = g.c(uid).d;
    for u in g.pl(Game::opp(p)).play.clone() {
        if let Some(a) = abil(g.c(u).d.idx) {
            for x in a.trig("opp_play") {
                if type_ok(d, x.trigger.at(1).opt_str()) {
                    trigger(g, u, x, &Ctx { played: Some(uid), ..Default::default() })?;
                }
            }
        }
    }
    for u in g.pl(p).play.clone() {
        if u == uid {
            continue;
        }
        let Some(a) = abil(g.c(u).d.idx) else { continue };
        for x in a.trig("you_play") {
            let (typ, cls) = (x.trigger.at(1).opt_str(), x.trigger.at(2));
            if !type_ok(d, typ) {
                continue;
            }
            if cls.truthy() && !d.has_class(cls.str()) {
                continue;
            }
            let prev = if g.c(uid).zone == Zone::Play { vec![uid] } else { vec![] };
            trigger(g, u, x, &Ctx { prev, played: Some(uid), ..Default::default() })?;
        }
    }
    Ok(())
}

pub fn on_quest(g: &mut Game, uid: Uid) -> Res {
    bagged(g, |g| on_quest_1(g, uid))
}

fn on_quest_1(g: &mut Game, uid: Uid) -> Res {
    fire(g, uid, "quest", Ctx::default())?;
    on_quest_here(g, uid)?;
    let p = g.c(uid).owner;
    for u in g.pl(p).play.clone() {
        let Some(a) = abil(g.c(u).d.idx) else { continue };
        for x in a.trig("your_quests") {
            let (cls, other) = (x.trigger.at(1), x.trigger.at(2).truthy());
            if other && u == uid {
                continue;
            }
            if cls.truthy() && !ab::has_class(g, uid, cls.str()) {
                continue;
            }
            trigger(g, u, x, &Ctx { prev: vec![uid], ..Default::default() })?;
        }
    }
    Ok(())
}

fn fire_others(g: &mut Game, p: u8, trig: &str, ctx: &Ctx, check: &dyn Fn(&Game, Uid, &Ability) -> bool) -> Res {
    bagged(g, |g| fire_others_1(g, p, trig, ctx, check))
}

fn fire_others_1(g: &mut Game, p: u8, trig: &str, ctx: &Ctx, check: &dyn Fn(&Game, Uid, &Ability) -> bool) -> Res {
    for u in g.pl(p).play.clone() {
        let Some(a) = abil(g.c(u).d.idx) else { continue };
        for x in a.trig(trig) {
            if !check(g, u, x) {
                continue;
            }
            trigger(g, u, x, ctx)?;
        }
    }
    Ok(())
}

fn cls_ok(subject: Uid) -> impl Fn(&Game, Uid, &Ability) -> bool {
    move |g, _u, x| x.trigger.len() < 2 || !x.trigger.at(1).truthy() || ab::has_class(g, subject, x.trigger.at(1).str())
}

fn always(_g: &Game, _u: Uid, _x: &Ability) -> bool {
    true
}

pub fn on_challenge(g: &mut Game, att: Uid, dfn: Uid) -> Res {
    bagged(g, |g| on_challenge_1(g, att, dfn))
}

fn on_challenge_1(g: &mut Game, att: Uid, dfn: Uid) -> Res {
    fire(g, att, "challenges", Ctx { prev: vec![dfn], ..Default::default() })?;
    let owner = g.c(att).owner;
    fire_others(g, owner, "your_challenges", &Ctx { prev: vec![dfn], ..Default::default() }, &cls_ok(att))?;
    fire(g, dfn, "challenged", Ctx { prev: vec![att], ..Default::default() })
}

/// A card was put under uid.
pub fn on_boost(g: &mut Game, uid: Uid) -> Res {
    bagged(g, |g| on_boost_1(g, uid))
}

fn on_boost_1(g: &mut Game, uid: Uid) -> Res {
    fire(g, uid, "boosted", Ctx::default())?;
    let owner = g.c(uid).owner;
    fire_others(g, owner, "you_boost", &Ctx { prev: vec![uid], ..Default::default() }, &always)
}

pub fn on_quest_here(g: &mut Game, uid: Uid) -> Res {
    bagged(g, |g| on_quest_here_1(g, uid))
}

fn on_quest_here_1(g: &mut Game, uid: Uid) -> Res {
    let loc = g.c(uid).at;
    if loc >= 0 && g.c(loc as Uid).zone == Zone::Play {
        fire(g, loc as Uid, "here_quests", Ctx { prev: vec![uid], ..Default::default() })?;
    }
    Ok(())
}

/// uid has just been banished (it is in the discard now).
pub fn on_banished(g: &mut Game, uid: Uid, in_challenge: bool, by: Option<Uid>) -> Res {
    bagged(g, |g| on_banished_1(g, uid, in_challenge, by))
}

fn on_banished_1(g: &mut Game, uid: Uid, in_challenge: bool, by: Option<Uid>) -> Res {
    let owner = g.c(uid).owner;
    let d = g.c(uid).d;
    if let Some(a) = abil(d.idx) {
        let cctx = Ctx { controller: Some(owner), ..Default::default() };
        for x in a.trig("banished") {
            trigger(g, uid, x, &cctx)?;
        }
        if in_challenge {
            for x in a.trig("banished_challenge") {
                trigger(g, uid, x, &cctx)?;
            }
            if g.challenge_ctx.map_or(false, |c| c.1 == uid) {
                for x in a.trig("banished_challenged") {
                    trigger(g, uid, x, &cctx)?;
                }
            }
        }
    }
    // the challenger still "banishes another character" when it is banished by the same damage
    if let Some(by) = by {
        if in_challenge && (g.c(by).zone == Zone::Play || g.banish_batch.contains(&by)) {
            fire(g, by, "banishes", Ctx { prev: vec![uid], ..Default::default() })?;
            let bo = g.c(by).owner;
            fire_others(g, bo, "your_banishes", &Ctx { prev: vec![uid], ..Default::default() }, &cls_ok(by))?;
        }
    }
    if d.is_char() {
        let pctx = Ctx { prev: vec![uid], ..Default::default() };
        fire_others(g, Game::opp(owner), "opp_banished", &pctx, &always)?;
        for q in [owner, Game::opp(owner)] {
            fire_others(g, q, "any_banished", &pctx, &always)?;
        }
        if in_challenge {
            let check = move |_g: &Game, u: Uid, x: &Ability| {
                u != uid && (!x.trigger.at(1).truthy() || d.has_class(x.trigger.at(1).str()))
            };
            fire_others(g, owner, "your_banished_ch", &pctx, &check)?;
        }
        your_banished(g, uid)?;
        if in_challenge {
            for u in g.pl(Game::opp(owner)).play.clone() {
                if let Some(a2) = abil(g.c(u).d.idx) {
                    for x in a2.trig("opp_banished_challenge") {
                        trigger(g, u, x, &pctx)?;
                    }
                }
            }
        }
    }
    Ok(())
}

/// Does this "whenever one of your characters is banished" ability also trigger for its own card? Yes unless it
/// says "your other characters". Read from the ability text: tests/rules.rs lists every such card with the
/// answer its printed text gives, so a new card (or one whose text is only an ability name) gets looked at.
pub fn sees_own_banish(ab: &Ability) -> bool {
    !format!(" {} ", ab.text.to_lowercase()).contains(" other ")
}

/// Character uid was just banished: its owner's "whenever one of your characters is banished" abilities.
pub fn your_banished(g: &mut Game, uid: Uid) -> Res {
    bagged(g, |g| your_banished_1(g, uid))
}

fn your_banished_1(g: &mut Game, uid: Uid) -> Res {
    let owner = g.c(uid).owner;
    let pctx = Ctx { prev: vec![uid], ..Default::default() };
    for u in g.pl(owner).play.clone() {
        if let Some(a2) = abil(g.c(u).d.idx) {
            for x in a2.trig("your_banished") {
                trigger(g, u, x, &pctx)?;
            }
        }
    }
    // an ability that triggers as its card leaves play sees its own event (and its batch-mates')
    let batch = g.banish_batch.clone();
    let mut gone: Vec<Uid> = vec![uid];
    if batch.contains(&uid) {
        gone.extend(batch.iter().copied().filter(|&x| x != uid));
    }
    for u in gone {
        let x = g.c(u);
        if x.owner != owner || x.zone == Zone::Play {
            continue;
        }
        if let Some(a2) = abil(x.d.idx) {
            for ab2 in a2.trig("your_banished") {
                if sees_own_banish(ab2) {
                    trigger(g, u, ab2, &pctx)?;
                }
            }
        }
    }
    Ok(())
}

pub fn start_of_turn(g: &mut Game, p: u8) -> Res {
    bagged(g, |g| start_of_turn_1(g, p))
}

fn start_of_turn_1(g: &mut Game, p: u8) -> Res {
    for u in g.pl(p).play.clone() {
        fire(g, u, "start", Ctx::default())?;
    }
    Ok(())
}

/// 'At the end of your turn' triggers of p's cards, with a game state check after each one resolves.
pub fn end_of_turn(g: &mut Game, p: u8) -> Res {
    bagged(g, |g| end_of_turn_1(g, p))
}

fn end_of_turn_1(g: &mut Game, p: u8) -> Res {
    for u in g.pl(p).play.clone() {
        if g.c(u).zone != Zone::Play {
            continue;
        }
        fire(g, u, "end", Ctx::default())?;
        g.state_check()?;
    }
    Ok(())
}

pub fn activated_actions(g: &Game, p: u8, acts: &mut Vec<Action>) {
    let ink = g.ink_available(p);
    for &u in g.pl(p).play.iter() {
        let c = g.c(u);
        let Some(a) = abil(c.d.idx) else { continue };
        if a.activated.is_empty() {
            continue;
        }
        for (i, x) in a.activated.iter().enumerate() {
            let cost = &x.cost;
            if cost.get("other_exert").truthy() {
                if users(g, u, cost.get("other_exert")).is_empty() {
                    continue;
                }
            } else if cost.get("exert").truthy() {
                if c.exerted {
                    continue;
                }
                if c.d.is_char() && !g.is_dry(u) {
                    continue;
                }
            }
            if cost.get("ink").int() > ink {
                continue;
            }
            if cost.get("discard").truthy() && g.pl(p).hand.is_empty() {
                continue;
            }
            if cost.get("needs_char").truthy() && g.chars(p).is_empty() {
                continue;
            }
            let can = cost.get("can");
            if can.truthy() {
                if let Native::Can(f) = can.native() {
                    if !f(g, u) {
                        continue;
                    }
                }
            }
            if x.once && c.used.has(intern(&format!("once:{}", x.text.chars().take(24).collect::<String>()))) {
                continue;
            }
            if !cost.get("exert").truthy()
                && !cost.get("other_exert").truthy()
                && !cost.get("ink").truthy()
                && c.used.has_pair("act", i as i32)
            {
                continue; // free abilities with no exert: once per turn to keep the search finite
            }
            if cost.get("ink").truthy() && c.tmp.get(acts_key(i)) >= 4 {
                continue; // ink-cost abilities repeat while ink lasts (cap 4 a turn, a safety net)
            }
            acts.push(Action::GenAbility(u, i));
        }
    }
}

fn acts_key(i: usize) -> &'static str {
    const K: [&str; 8] = ["acts0", "acts1", "acts2", "acts3", "acts4", "acts5", "acts6", "acts7"];
    K.get(i).copied().unwrap_or_else(|| intern(&format!("acts{i}")))
}

/// Ready, dry characters that may use a '{E} - ...' ability granted by src.
fn users(g: &Game, src: Uid, pred: &Val) -> Vec<Uid> {
    let p = g.c(src).owner;
    let Native::Users(f) = pred.native() else { panic!("other_exert role") };
    g.pl(p)
        .play
        .iter()
        .copied()
        .filter(|&x| {
            let c = g.c(x);
            !c.exerted
                && matches!(c.d.ctype, CardType::Character | CardType::Item)
                && (!c.d.is_char() || g.is_dry(x))
                && f(g, src, x)
        })
        .collect()
}

pub fn use_activated(g: &mut Game, u: Uid, i: usize) -> Res {
    let idx = g.c(u).d.idx;
    crate::stats::around(g, idx, crate::stats::Hook::Activated, |g| use_activated_0(g, u, i))
}

fn use_activated_0(g: &mut Game, u: Uid, i: usize) -> Res {
    let p = g.c(u).owner;
    let x = &abil(g.c(u).d.idx).unwrap().activated[i];
    let cost = &x.cost;
    let mut user = None;
    if cost.get("other_exert").truthy() {
        let us = users(g, u, cost.get("other_exert"));
        let pick = ab::py_or_first(g.ask_card(p, "exert_own", &us, false), &us);
        g.cm(pick).exerted = true;
        user = Some(pick);
    } else if cost.get("exert").truthy() {
        g.cm(u).exerted = true;
    } else {
        g.cm(u).used.add_pair("act", i as i32);
    }
    let ink = cost.get("ink").int();
    if ink != 0 {
        g.pay_ink(p, ink)?;
        g.cm(u).tmp.add(acts_key(i), 1);
    }
    if cost.get("discard").truthy() {
        let hand = g.pl(p).hand.clone();
        let y = ab::py_or_first(g.ask_card(p, "discard_own", &hand, false), &hand);
        g.move_to(y, Zone::Discard)?;
    }
    let mut ctx = Ctx { controller: Some(p), user, ..Default::default() };
    let pay = cost.get("pay");
    if pay.truthy() {
        if let Native::Pay(f) = pay.native() {
            ctx.paid = Some(f(g, u)?);
        }
    }
    if cost.get("banish_self").truthy() {
        g.banish(u)?;
    }
    run(g, u, x, &ctx)
}

// =========================================================================== statics
fn who_ok(g: &Game, src: Uid, who: &Val, u: Uid) -> bool {
    if who.get("scope").is_str("self") {
        return u == src;
    }
    let s = g.c(src);
    let c = g.c(u);
    let side = who.get("side").str();
    if side == "own" && c.owner != s.owner {
        return false;
    }
    if side == "opp" && c.owner == s.owner {
        return false;
    }
    if who.get("other").truthy() && u == src {
        return false;
    }
    let types = who.get("types");
    let tok = if types.truthy() { types.contains_str(c.d.type_str()) } else { c.d.is_char() };
    if !tok {
        return false;
    }
    if who.get("here").truthy() && c.at != src as i16 {
        return false;
    }
    let cls = who.get("cls");
    if cls.truthy() && !cls.list().iter().any(|x| c.d.has_class(x.str())) {
        return false;
    }
    if who.get("exerted").truthy() && !c.exerted {
        return false;
    }
    if who.get("damaged").truthy() && c.damage == 0 {
        return false;
    }
    let nm = who.get("name");
    if nm.truthy() && !named(c.d, nm.str()) {
        return false;
    }
    if who.has("str_min") && ab::strength(g, u, false) < who.get("str_min").int() {
        return false;
    }
    true
}

/// Sum of static (aura) bonuses for card u: key is 'str'/'wp'/'lore'/'sing' or 'kw:<keyword>'.
/// Per card def: the keys its statics can add to in `static_total` ("aura" changes, "stat_fn", "aura_per").
/// A card whose list lacks the key adds nothing to it, so `static_total` skips it without walking its statics.
pub(crate) fn static_keys(idx: u16) -> &'static [String] {
    static T: OnceLock<Vec<Vec<String>>> = OnceLock::new();
    let t = T.get_or_init(|| {
        (0..db().cards.len())
            .map(|i| {
                let mut keys: Vec<String> = Vec::new();
                let mut add = |k: String| {
                    if !keys.contains(&k) {
                        keys.push(k)
                    }
                };
                for st in abil(i as u16).map(|a| &a.statics[..]).unwrap_or(&[]) {
                    match st.at(0).str() {
                        "aura" => {
                            for ch in st.at(2).list() {
                                add(if ch.at(0).is_str("mod") { ch.at(1).str().to_string() } else { format!("kw:{}", ch.at(1).str()) });
                            }
                        }
                        "stat_fn" => add(st.at(1).str().to_string()),
                        "aura_per" => add(st.at(2).str().to_string()),
                        _ => {}
                    }
                }
                keys
            })
            .collect()
    });
    t.get(idx as usize).map(|v| &v[..]).unwrap_or(&[])
}

pub fn static_total(g: &Game, u: Uid, key: &str) -> i32 {
    if !g.has_auras() || !g.aura_keys.iter().any(|k| *k == key) {
        return 0;
    }
    let mut total = 0;
    for q in 0..2u8 {
        for &s in g.pl(q).play.iter() {
            let sd = g.c(s).d.idx;
            if !static_keys(sd).iter().any(|k| k == key) || !g.aura_ids.contains(&sd) {
                continue;
            }
            for st in abil(sd).unwrap().statics.iter() {
                match st.at(0).str() {
                    "aura" => {
                        let (who, changes, cond) = (st.at(1), st.at(2), st.at(3));
                        let mut hit = None;
                        for ch in changes.list() {
                            let k_ok = if ch.at(0).is_str("mod") {
                                ch.at(1).str() == key
                            } else {
                                key.strip_prefix("kw:") == Some(ch.at(1).str())
                            };
                            if k_ok {
                                hit = Some(ch.at(2).int());
                                break;
                            }
                        }
                        let Some(h) = hit else { continue };
                        if !who_ok(g, s, who, u) {
                            continue;
                        }
                        if !cond.is_none() && !cond_ok(g, s, cond, None) {
                            continue;
                        }
                        total += h;
                    }
                    "stat_fn" => {
                        if st.at(1).str() == key {
                            if let Native::Stat(f) = st.at(2).native() {
                                total += f(g, s, u);
                            }
                        }
                    }
                    "aura_per" => {
                        if s == u && st.at(2).str() == key {
                            if !st.at(5).is_none() && !cond_ok(g, s, st.at(5), None) {
                                continue;
                            }
                            total += st.at(3).int() * count_for_each(g, s, st.at(4).str());
                        }
                    }
                    _ => {}
                }
            }
        }
    }
    total
}

fn count_for_each(g: &Game, s: Uid, what: &str) -> i32 {
    let c = g.c(s);
    let p = c.owner;
    let w = what.trim_end_matches('.');
    let pl = g.pl(p);
    let n = if w.starts_with("card under") {
        c.under.len()
    } else if w.starts_with("other character you have in play") {
        g.chars(p).len().saturating_sub(1)
    } else if w.starts_with("character you have in play") {
        g.chars(p).len()
    } else if w.starts_with("damage on") {
        return c.damage;
    } else if w.starts_with("card in your hand") {
        pl.hand.len()
    } else if w.starts_with("item you have in play") {
        pl.play.iter().filter(|&&u| g.c(u).d.is(CardType::Item)).count()
    } else if w.starts_with("location you have in play") {
        pl.play.iter().filter(|&&u| g.c(u).d.is(CardType::Location)).count()
    } else if w.starts_with("opposing character") {
        g.chars(Game::opp(p)).len()
    } else if w.starts_with("card in opponents' hands") {
        g.pl(Game::opp(p)).hand.len()
    } else if w.starts_with("card in your discard") {
        pl.discard.len()
    } else if w.starts_with("exerted character you have in play") {
        g.chars(p).iter().filter(|&&u| g.c(u).exerted).count()
    } else {
        0
    };
    n as i32
}

/// tmp[key] + the matching mods
pub fn temp_total(c: &CardInst, key: &str) -> i32 {
    let mut n = if c.tmp.is_empty() { 0 } else { c.tmp.get(key) };
    if !c.mods.is_empty() {
        n += c.mods_sum(key);
    }
    n
}

/// `prefix` + `kw` ("kw:evasive", "no_kw:ward"), without building a String for the keywords the engine checks
/// on every move (keyword checks run inside every search rollout).
pub fn kw_key(prefix: &'static str, kw: &str) -> std::borrow::Cow<'static, str> {
    macro_rules! keys {
        ($($k:literal),*) => {
            match (prefix, kw) {
                $(("kw:", $k) => return concat!("kw:", $k).into(), ("no_kw:", $k) => return concat!("no_kw:", $k).into(),)*
                _ => {}
            }
        };
    }
    keys!("support", "alert", "evasive", "rush", "ward", "bodyguard", "reckless", "vanish", "resist", "challenger", "singer");
    format!("{prefix}{kw}").into()
}

/// Does u currently have keyword kw (lower case) from its card, a temporary effect, or an aura?
pub fn granted(g: &Game, u: Uid, kw: &str) -> bool {
    let c = g.c(u);
    let d = c.d;
    let base = match kw {
        "support" => d.support,
        "alert" => d.alert,
        "evasive" => d.evasive,
        "rush" => d.rush,
        "ward" => d.ward,
        "bodyguard" => d.bodyguard,
        "reckless" => d.reckless,
        "vanish" => d.vanish,
        "resist" => d.resist != 0,
        "challenger" => d.challenger != 0,
        "singer" => d.singer.is_some_and(|x| x != 0),
        _ => false,
    };
    if base {
        return true;
    }
    let key = kw_key("kw:", kw);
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
    let Some(a) = abil(c.d.idx) else { return false };
    let Some(cond) = a.flag(name) else { return false };
    if name == "cant_ready"
        && g.has_auras()
        && c.d.abilities.iter().any(|x| x.starts_with("STONE BY DAY"))
        && aura_flag(g, u, "no_stone", None)
    {
        return false;
    }
    match cond {
        Val::List(_) => cond_ok(g, u, cond, None),
        _ => true,
    }
}

/// Play restrictions: statics ("play_if", fn(g, u, p)) on the card, ("cant_play" aura flags) of cards in play.
pub fn play_ok(g: &Game, p: u8, u: Uid) -> bool {
    if let Some(a) = abil(g.c(u).d.idx) {
        for st in a.statics.iter() {
            if st.at(0).is_str("play_if") {
                if let Native::PlayIf(f) = st.at(1).native() {
                    if !f(g, u, p) {
                        return false;
                    }
                }
            }
        }
    }
    !aura_flag(g, u, "cant_play", Some(AuraCtx::Player(p)))
}

/// Shift cost of u in hand: statics ("shift_fn", fn(g, u, base) -> cost or None) on u itself.
pub fn shift_cost(g: &Game, u: Uid, base: Option<i32>) -> Option<i32> {
    if let Some(a) = abil(g.c(u).d.idx) {
        for st in a.statics.iter() {
            if st.at(0).is_str("shift_fn") {
                if let Native::ShiftFn(f) = st.at(1).native() {
                    return f(g, u, base);
                }
            }
        }
    }
    base
}

/// Change to the ink cost of moving u to loc: statics ("move_fn", fn(g, src, u, loc) -> change).
pub fn move_mod(g: &Game, u: Uid, loc: Uid) -> i32 {
    let mut n = 0;
    for q in 0..2u8 {
        for &s in g.pl(q).play.iter() {
            let sd = g.c(s).d.idx;
            if g.aura_ids.contains(&sd) {
                for st in abil(sd).unwrap().statics.iter() {
                    if st.at(0).is_str("move_fn") {
                        if let Native::MoveFn(f) = st.at(1).native() {
                            n += f(g, s, u, loc);
                        }
                    }
                }
            }
        }
    }
    n
}

pub fn cost_mod(g: &Game, p: u8, uid: Uid) -> i32 {
    let a = abil(g.c(uid).d.idx);
    let mut n = 0;
    if g.has_auras() {
        for q in 0..2u8 {
            for &s in g.pl(q).play.iter() {
                let sd = g.c(s).d.idx;
                if g.aura_ids.contains(&sd) {
                    for st in abil(sd).unwrap().statics.iter() {
                        if st.at(0).is_str("cost_fn") {
                            if let Native::CostFn(f) = st.at(1).native() {
                                n += f(g, s, uid, p);
                            }
                        }
                    }
                }
            }
        }
    }
    if let Some(a) = a {
        for st in a.statics.iter() {
            match st.at(0).str() {
                "cost" => {
                    if st.at(2).is_none() || cond_ok(g, uid, st.at(2), None) {
                        n -= st.at(1).int();
                    }
                }
                "cost_self" => {
                    if let Native::CostSelf(f) = st.at(1).native() {
                        n += f(g, uid, p);
                    }
                }
                "cost_per" => {
                    let w = st.at(2);
                    let (where_, mut typ, mut cls) = (w.at(0).str(), w.at(1).opt_str(), w.at(2).opt_str());
                    let pl = g.pl(p);
                    let pool = if where_ == "discard" { &pl.discard } else { &pl.play };
                    if let Some(c) = cls {
                        if matches!(c, "action" | "item" | "character" | "location") {
                            typ = Some(c);
                            cls = None;
                        }
                    }
                    let cnt = pool
                        .iter()
                        .filter(|&&u| type_ok(g.c(u).d, typ) && cls.map_or(true, |c| g.c(u).d.has_class(c)))
                        .count() as i32;
                    n -= st.at(1).int() * cnt;
                }
                _ => {}
            }
        }
    }
    n
}

#[allow(dead_code)]
fn _unused() -> i16 {
    NO_LOC
}

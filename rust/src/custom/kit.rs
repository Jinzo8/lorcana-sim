//! Port of lorcana/custom_kit.py: small helpers the custom card abilities share. Same names and semantics.

use crate::abilities as ab;
use crate::cards::{CardDef, CardType};
use crate::game::Game;
use crate::generic::{self as gn, Ctx};
use crate::policy::{AskInfo, Choice};
use crate::state::{Res, Uid, Zone};

pub fn owner(g: &Game, u: Uid) -> u8 {
    g.c(u).owner
}

pub fn chars_where(g: &Game, p: u8, pred: impl Fn(&Game, Uid) -> bool) -> Vec<Uid> {
    g.chars(p).into_iter().filter(|&u| pred(g, u)).collect()
}

pub fn in_play(g: &Game, u: Uid) -> bool {
    g.c(u).zone == Zone::Play
}

/// ctx["prev"][0] or None
pub fn prev(ctx: &Ctx) -> Option<Uid> {
    ctx.prev.first().copied()
}

pub fn mine(g: &Game, src: Uid, u: Option<Uid>) -> bool {
    matches!(u, Some(u) if g.c(u).owner == g.c(src).owner)
}

/// p chooses one of opts (Ward respected for opposing cards); None if none / declined.
pub fn choose(g: &mut Game, p: u8, opts: Vec<Uid>, kind: &'static str, may: bool) -> Res<Option<Uid>> {
    choose_i(g, p, opts, kind, AskInfo { may, ..Default::default() })
}

pub fn choose_i(g: &mut Game, p: u8, opts: Vec<Uid>, kind: &'static str, info: AskInfo) -> Res<Option<Uid>> {
    let in_play: Vec<Uid> = opts.into_iter().filter(|&u| g.c(u).zone == Zone::Play).collect();
    let opts = gn::must_choose(g, p, ab::choosable(g, p, in_play));
    if opts.is_empty() {
        return Ok(None);
    }
    let may = info.may;
    let mut x = g.ask_card_i(p, kind, &opts, &info);
    if x.is_none() && !may {
        x = Some(opts[0]);
    }
    if let Some(x) = x {
        if g.has_evs() {
            gn::emit(g, "chosen", Ctx { prev: vec![x], player: Some(p), kind: Some(kind), ..Default::default() })?;
        }
    }
    Ok(x)
}

#[derive(Clone, Copy, PartialEq, Eq)]
pub enum Side {
    Opp,
    Own,
    Any,
}

pub fn choose_char(
    g: &mut Game,
    p: u8,
    side: Side,
    pred: impl Fn(&Game, Uid) -> bool,
    kind: Option<&'static str>,
    may: bool,
    src: Option<Uid>,
    other: bool,
) -> Res<Option<Uid>> {
    let pool = match side {
        Side::Opp => g.chars(Game::opp(p)),
        Side::Own => g.chars(p),
        Side::Any => {
            let mut v = g.chars(p);
            v.extend(g.chars(Game::opp(p)));
            v
        }
    };
    let pool: Vec<Uid> = pool.into_iter().filter(|&u| pred(g, u) && !(other && Some(u) == src)).collect();
    let kind = kind.unwrap_or(match side {
        Side::Own => "buff",
        _ => "debuff",
    });
    choose(g, p, pool, kind, may)
}

/// choose_char with no predicate
pub fn choose_any(g: &mut Game, p: u8, side: Side, may: bool) -> Res<Option<Uid>> {
    choose_char(g, p, side, |_, _| true, None, may, None, false)
}

/// ask(p, "may_effect", [True, False], uid=src, effects=what) is not False
pub fn may(g: &mut Game, p: u8, src: Uid) -> bool {
    g.ask_yes_no(p, "may_effect", &AskInfo { uid: Some(src), ..Default::default() }) != Some(false)
}

pub fn may_pay(g: &mut Game, p: u8, src: Uid, n: i32) -> Res<bool> {
    if g.ink_available(p) < n {
        return Ok(false);
    }
    if g.ask_yes_no(p, "may_pay", &AskInfo { amount: Some(n), uid: Some(src), ..Default::default() }) == Some(false) {
        return Ok(false);
    }
    g.pay_ink(p, n)?;
    Ok(true)
}

pub fn tmp(g: &mut Game, u: Uid, key: &'static str, n: i32) {
    g.cm(u).tmp.add(key, n);
}

/// Effect on u until the start of player p's next turn.
pub fn until(g: &mut Game, u: Uid, key: &'static str, n: i32, p: u8) {
    g.cm(u).mods.push(crate::state::Mod { key, amount: n, until: p as i8 });
}

pub fn draw(g: &mut Game, p: u8, n: usize) -> Res {
    g.draw(p, n)
}

pub fn lore(g: &mut Game, p: u8, n: i32) {
    g.gain_lore(p, n);
}

pub fn lose(g: &mut Game, p: u8, n: i32) {
    let pl = g.plm(p);
    pl.lore = (pl.lore - n).max(0);
}

pub fn ink_top(g: &mut Game, p: u8, exerted: bool) -> Res {
    g.ink_top_of_deck(p, exerted)
}

pub fn to_ink(g: &mut Game, u: Uid, exerted: bool) -> Res {
    g.move_to(u, Zone::Inkwell)?;
    g.cm(u).exerted = exerted;
    Ok(())
}

pub fn reveal_top(g: &Game, p: u8) -> Option<Uid> {
    g.pl(p).deck.first().copied()
}

pub fn to_hand(g: &mut Game, u: Uid) -> Res {
    if g.c(u).zone == Zone::Play {
        gn::leave_play(g, u, Zone::Hand, true)?;
    }
    g.move_to(u, Zone::Hand)
}

pub fn to_bottom(g: &mut Game, u: Uid) -> Res {
    if g.c(u).zone == Zone::Play {
        gn::leave_play(g, u, Zone::Deck, true)?;
    }
    if g.c(u).zone != Zone::Deck {
        g.move_to(u, Zone::Deck)?;
    }
    let o = g.c(u).owner;
    g.put_bottom(o, &[u]);
    Ok(())
}

pub fn shuffle_into_deck(g: &mut Game, u: Uid) -> Res {
    if g.c(u).zone == Zone::Play {
        gn::leave_play(g, u, Zone::Deck, true)?;
    }
    g.move_to(u, Zone::Deck)?;
    let o = g.c(u).owner as usize;
    let Game { rng, players, .. } = g;
    rng.shuffle(&mut players[o].deck);
            players[o].known_bottom.clear();
            players[o].known_top.clear();
    Ok(())
}

/// p picks a card from player who's discard (default p's own) matching pred.
pub fn discard_pick(
    g: &mut Game,
    p: u8,
    pred: impl Fn(&CardDef) -> bool,
    kind: &'static str,
    may: bool,
    who: Option<u8>,
) -> Option<Uid> {
    let who = who.unwrap_or(p);
    let opts: Vec<Uid> = g.pl(who).discard.iter().copied().filter(|&u| pred(g.c(u).d)).collect();
    if opts.is_empty() {
        return None;
    }
    let x = g.ask_card(p, kind, &opts, may);
    if x.is_some() {
        x
    } else if may {
        None
    } else {
        Some(opts[0])
    }
}

pub fn discard_to_hand(g: &mut Game, p: u8, pred: impl Fn(&CardDef) -> bool) -> Res<Option<Uid>> {
    let x = discard_pick(g, p, pred, "return_to_hand", true, None);
    if let Some(x) = x {
        g.move_to(x, Zone::Hand)?;
    }
    Ok(x)
}

/// p chooses and discards n cards (matching pred). Returns the discarded cards.
pub fn discard_own(g: &mut Game, p: u8, n: usize, pred: impl Fn(&CardDef) -> bool) -> Res<Vec<Uid>> {
    let mut out = vec![];
    for _ in 0..n {
        let hand: Vec<Uid> = g.pl(p).hand.iter().copied().filter(|&u| pred(g.c(u).d)).collect();
        if hand.is_empty() {
            break;
        }
        let x = ab::py_or_first(g.ask_card(p, "discard_own", &hand, false), &hand);
        g.move_to(x, Zone::Discard)?;
        out.push(x);
    }
    Ok(out)
}

/// Chosen opponent reveals their hand and discards a card matching pred of p's choice.
pub fn opp_reveals_discards(g: &mut Game, p: u8, pred: impl Fn(&CardDef) -> bool) -> Res<Option<Uid>> {
    let o = Game::opp(p);
    let opts: Vec<Uid> = g.pl(o).hand.iter().copied().filter(|&u| pred(g.c(u).d)).collect();
    let hand = g.pl(o).hand.clone();
    for u in hand {
        g.plm(o).known_hand.add(u);
    }
    if !opts.is_empty() {
        let x = ab::py_or_first(g.ask_card(p, "discard_from_opponent", &opts, false), &opts);
        g.move_to(x, Zone::Discard)?;
        return Ok(Some(x));
    }
    Ok(None)
}

pub fn play_free(g: &mut Game, p: u8, u: Option<Uid>) -> Res<bool> {
    let Some(u) = u else { return Ok(false) };
    let z = g.c(u).zone;
    if matches!(z, Zone::Hand | Zone::Discard | Zone::Deck | Zone::Under | Zone::Inkwell) {
        if z == Zone::Deck {
            g.plm(p).forget_place(u);
            crate::state::remove_val(&mut g.plm(p).deck, u);
            g.cm(u).zone = Zone::Hand;
            g.plm(p).hand.push(u);
        }
        if g.c(u).zone == Zone::Under {
            let play = g.pl(p).play.clone();
            for x in play {
                if g.c(x).under.contains(&u) {
                    g.cm(x).under.retain(|&y| y != u);
                }
            }
            g.cm(u).zone = Zone::Hand;
            g.plm(p).hand.push(u);
        }
        g.play_for_free(p, u)?;
        return Ok(true);
    }
    Ok(false)
}

pub fn best_free(g: &mut Game, p: u8, opts: &[Uid], may: bool) -> Option<Uid> {
    if opts.is_empty() {
        return None;
    }
    g.ask_card(p, "play_free", opts, may)
}

pub fn ready(g: &mut Game, u: Uid) {
    if g.c(u).zone == Zone::Play {
        g.cm(u).exerted = false;
    }
}

pub fn exert(g: &mut Game, u: Uid) -> Res {
    if g.c(u).zone == Zone::Play && !g.c(u).exerted {
        g.cm(u).exerted = true;
        if g.has_evs() {
            let o = g.c(u).owner;
            gn::emit(g, "exert", Ctx::ev(vec![u], o))?;
        }
    }
    Ok(())
}

/// u can't 'quest'/'challenge'/'ready'/'be_challenged' this turn (or until p's next turn).
pub fn cant(g: &mut Game, u: Uid, what: &str, until_p: Option<u8>) {
    let key = crate::state::intern(&format!("cant_{what}"));
    match until_p {
        None => g.cm(u).tmp.set(key, 1),
        Some(p) => g.cm(u).mods.push(crate::state::Mod { key, amount: 1, until: p as i8 }),
    }
}

pub fn damage(g: &mut Game, u: Uid, n: i32, src: Option<Uid>) -> Res<i32> {
    g.deal_damage(u, n, src, false)
}

pub fn banish(g: &mut Game, u: Uid) -> Res {
    g.banish(u)
}

pub fn move_to_loc(g: &mut Game, u: Uid, loc: Uid) -> Res {
    if g.c(u).zone == Zone::Play && g.c(loc).zone == Zone::Play && g.c(u).owner == g.c(loc).owner {
        g.cm(u).at = loc as i16;
        if g.has_evs() {
            let o = g.c(u).owner;
            gn::emit(g, "moved", Ctx { prev: vec![u], loc: Some(loc), player: Some(o), ..Default::default() })?;
        }
    }
    Ok(())
}

pub fn locations(g: &Game, p: u8) -> Vec<Uid> {
    g.pl(p).play.iter().copied().filter(|&u| g.c(u).d.ctype == CardType::Location).collect()
}

pub fn items(g: &Game, p: u8) -> Vec<Uid> {
    g.pl(p).play.iter().copied().filter(|&u| g.c(u).d.ctype == CardType::Item).collect()
}

/// Python max(): the first of the largest
pub fn max_by<T: Copy, K: PartialOrd>(v: &[T], key: impl Fn(T) -> K) -> Option<T> {
    let mut best: Option<(T, K)> = None;
    for &x in v {
        let k = key(x);
        match &best {
            Some((_, bk)) if !(k > *bk) => {}
            _ => best = Some((x, k)),
        }
    }
    best.map(|b| b.0)
}

/// Python min(): the first of the smallest
pub fn min_by<T: Copy, K: PartialOrd>(v: &[T], key: impl Fn(T) -> K) -> Option<T> {
    let mut best: Option<(T, K)> = None;
    for &x in v {
        let k = key(x);
        match &best {
            Some((_, bk)) if !(k < *bk) => {}
            _ => best = Some((x, k)),
        }
    }
    best.map(|b| b.0)
}

/// Python list.sort(key=...) (stable) for float keys
pub fn sort_by_f(v: &mut [Uid], key: impl Fn(Uid) -> f64) {
    v.sort_by(|&a, &b| key(a).partial_cmp(&key(b)).unwrap());
}

/// The location a "move ... to a location" effect uses: asked (default: the one with the most lore).
pub fn best_location(g: &mut Game, p: u8) -> Option<Uid> {
    let locs = locations(g, p);
    let dflt = max_by(&locs, |x| g.c(x).d.lore)?;
    decide(g, p, "which_location", &locs, Some(dflt), false, AskInfo::default())
}

/// custom_kit.decide: a choice a hand-written card used to make by a fixed rule, asked as a typed decision
/// (roadmap step 2). `default` is that rule's answer: policies without typed_decisions() get it without being
/// asked, and the greedy bots answer with it too. Returns one of opts, or None only when `may` and declined.
/// A forced pick goes to a policy's prefer() hook first, when it has one (Policy::has_prefer).
pub fn decide(g: &mut Game, p: u8, kind: &'static str, opts: &[Uid], default: Option<Uid>, may: bool, info: AskInfo) -> Option<Uid> {
    if opts.is_empty() {
        return None;
    }
    if opts.len() == 1 && !may {
        return Some(opts[0]);
    }
    let default = if default.is_none() && !may { Some(opts[0]) } else { default };
    if !may && g.has_prefer(p) {
        // a policy with Game.prefer's hook answers it directly
        return Some(g.prefer(p, kind, opts, default.unwrap()));
    }
    let info = AskInfo { may, default: Some(default.map(Choice::Card)), ..info };
    let x = g.ask_card_i(p, kind, opts, &info);
    if x.is_none() && !may {
        return default;
    }
    x
}

/// custom_kit.decide over card names ("name a card"): options and default are names.
pub fn decide_name(g: &mut Game, p: u8, kind: &'static str, opts: &[&'static str], default: &'static str, info: AskInfo) -> &'static str {
    if opts.len() == 1 {
        return opts[0];
    }
    let ch: Vec<Choice> = opts.iter().map(|&s| Choice::Str(s)).collect();
    let info = AskInfo { default: Some(Some(Choice::Str(default))), ..info };
    match g.ask(p, kind, &ch, &info) {
        Some(i) => opts[i],
        None => default,
    }
}

/// custom_kit.decide_yes: a yes/no a hand-written card used to answer by a fixed rule (see decide). A policy with
/// a decide() hook (the replay check) answers it directly.
pub fn decide_yes(g: &mut Game, p: u8, kind: &'static str, default: bool, info: AskInfo) -> bool {
    if g.has_decide(p) {
        return g.decide(p, kind, default, info.uid);
    }
    let info = AskInfo { may: false, default: Some(Some(Choice::Bool(default))), ..info };
    g.ask_yes_no(p, kind, &info) == Some(true)
}

pub fn at(g: &Game, u: Uid) -> Option<Uid> {
    let a = g.c(u).at;
    if a >= 0 && g.c(a as Uid).zone == Zone::Play {
        Some(a as Uid)
    } else {
        None
    }
}

pub fn here(g: &Game, loc: Uid) -> Vec<Uid> {
    let mut v = vec![];
    for q in 0..2 {
        for u in g.chars(q) {
            if g.c(u).at == loc as i16 {
                v.push(u);
            }
        }
    }
    v
}

pub fn named(d: &CardDef, name: &str) -> bool {
    d.name == name || d.name.split(" & ").any(|x| x == name)
}

pub fn has_cls(g: &Game, u: Uid, cls: &str) -> bool {
    ab::has_class(g, u, cls)
}

pub fn is_type(d: &CardDef, t: &str) -> bool {
    if t == "song" {
        return d.song;
    }
    d.type_str() == t
}

pub fn my_turn(g: &Game, p: u8) -> bool {
    g.active == p
}

/// ai.char_value(g, u) with the default weights
pub fn char_val(g: &Game, u: Uid) -> f64 {
    let c = g.c(u);
    let d = c.d;
    let remaining = (ab::willpower(g, u) - c.damage).max(0);
    (1.6 + 2.0 * 0.0) * ab::lore_value(g, u) as f64
        + 0.35 * d.strength as f64
        + 0.3 * remaining as f64
        + 0.25 * d.cost as f64
}

/// ai.card_value_in_hand
pub fn card_value_in_hand(g: &Game, u: Uid) -> f64 {
    0.6 + 0.1 * g.c(u).d.cost as f64
}

pub fn strength(g: &Game, u: Uid) -> i32 {
    ab::strength(g, u, false)
}

pub fn willpower(g: &Game, u: Uid) -> i32 {
    ab::willpower(g, u)
}

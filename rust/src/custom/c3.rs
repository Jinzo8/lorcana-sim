//! Port of lorcana/custom_cards3.py (Core sets 11-12).

use super::kit::*;
use super::{Entry, Native::*};
use crate::abilities as ab;
use crate::cards::{card, CardType};
use crate::game::Game;
use crate::generic::{self as gn, AuraCtx, Ctx};
use crate::policy::AskInfo;
use crate::state::{remove_val, Mod, Res, Uid, Zone};

fn is_char(g: &Game, u: Uid) -> bool {
    g.c(u).d.ctype == CardType::Character
}

fn scry1(g: &mut Game, _s: Uid, p: u8, _c: &mut Ctx) -> Res {
    if let Some(top) = reveal_top(g, p) {
        if g.c(top).d.cost > g.pl(p).inkwell.len() as i32 + 2 {
            to_bottom(g, top)?;
        }
    }
    Ok(())
}

fn fx(g: &Game, p: u8, name: &str) -> bool {
    g.turn_fx.iter().any(|&(q, n)| q == p && n == name)
}

fn own_char_healed(g: &Game, p: u8, c: &Ctx) -> bool {
    matches!(prev(c), Some(u) if g.c(u).owner == p && is_char(g, u))
}

fn paid_le2(p: u8, c: &Ctx) -> bool {
    c.player == Some(p) && c.cost.unwrap_or(99) <= 2
}

fn item_banished_my_turn(g: &Game, p: u8, c: &Ctx) -> bool {
    matches!(prev(c), Some(u) if my_turn(g, p) && g.c(u).d.ctype == CardType::Item)
}

// 11-159 Mickey Mouse - Bob Cratchit
fn giving_heart(g: &mut Game, s: Uid, p: u8, _c: &mut Ctx) -> Res {
    let under = match &g.banish_info {
        Some(bi) if bi.0 == s && !bi.1.is_empty() => bi.1.clone(),
        _ => return Ok(()),
    };
    let opts: Vec<Uid> = g.pl(p).play.iter().copied().filter(|&u| u != s).collect();
    if opts.is_empty() {
        return Ok(());
    }
    let dflt = max_by(&opts, |u| (is_char(g, u), g.c(u).d.cost));
    let info = AskInfo { uid: Some(s), effect: Some("put_under"), ..Default::default() };
    let t = decide(g, p, "pick_own", &opts, dflt, false, info).unwrap();
    for x in under {
        if g.c(x).zone == Zone::Discard {
            remove_val(&mut g.plm(p).discard, x);
            g.cm(x).zone = Zone::Under;
            g.cm(t).under.push(x);
        }
    }
    Ok(())
}

// 11-160 Scrooge McDuck - Miserly Ebenezer
fn bah_humbug(g: &mut Game, _s: Uid, p: u8, c: &mut Ctx) -> Res {
    if c.player == Some(p) && my_turn(g, p) {
        if let Some(t) = choose_any(g, p, Side::Opp, false)? {
            tmp(g, t, "str", -1);
        }
    }
    Ok(())
}

// 11-161 Chief Tui
fn and_then(g: &mut Game, s: Uid, p: u8, c: &mut Ctx) -> Res {
    if c.player == Some(p) && my_turn(g, p) && !g.c(s).used.has("once:andthen") {
        g.cm(s).used.add("once:andthen");
        scry1(g, s, p, c)?;
    }
    Ok(())
}

// 11-162 Visiting Christmas Past
fn visiting_past(g: &mut Game, _s: Uid, p: u8, _c: &mut Ctx) -> Res {
    for u in g.pl(p).play.clone() {
        let under = std::mem::take(&mut g.cm(u).under);
        for x in under {
            to_ink(g, x, true)?;
        }
    }
    Ok(())
}

// 11-165 Wipe Out!
fn wipe_out(g: &mut Game, _s: Uid, p: u8, _c: &mut Ctx) -> Res {
    let o = Game::opp(p);
    let opts: Vec<Uid> = g
        .pl(o)
        .play
        .iter()
        .copied()
        .filter(|&u| (is_char(g, u) && ab::has_bodyguard(g, u)) || g.c(u).d.ctype == CardType::Item)
        .collect();
    if let Some(t) = choose(g, p, opts, "banish_target", false)? {
        gn::leave_play(g, t, Zone::Inkwell, true)?;
        to_ink(g, t, true)?;
    }
    Ok(())
}

// 11-168 Darkwing's Chair Set
fn sudden_spin(g: &mut Game, _s: Uid, p: u8, _c: &mut Ctx) -> Res {
    let opts: Vec<Uid> = g.chars(p).into_iter().filter(|&u| g.c(u).damage != 0).collect();
    if let Some(t) = choose(g, p, opts, "heal", false)? {
        let n = if named(g.c(t).d, "Darkwing Duck") { 4 } else { 2 };
        g.heal(t, n)?;
    }
    Ok(())
}

// 11-177 Launchpad
fn what_did_you_need(g: &mut Game, _s: Uid, p: u8, _c: &mut Ctx) -> Res {
    draw(g, p, 1)?;
    if !g.chars(p).iter().any(|&u| named(g.c(u).d, "Darkwing Duck")) {
        discard_own(g, p, 1, |_| true)?;
    }
    Ok(())
}

// 11-187 Angela
fn shadow_power(g: &mut Game, _s: Uid, p: u8, _c: &mut Ctx) -> Res {
    if let Some(t) = choose_any(g, p, Side::Own, true)? {
        until(g, t, "kw:challenger", 2, p);
        until(g, t, "kw:resist", 2, p);
    }
    Ok(())
}

// 11-188 Darkwing Duck - Darkwarrior
fn insta_armor(g: &mut Game, s: Uid, p: u8, c: &mut Ctx) -> Res {
    if item_banished_my_turn(g, p, c) {
        until(g, s, "kw:resist", 1, p);
    }
    Ok(())
}

// 11-192 Darkwing Duck - Cool Under Pressure
fn take_that(g: &mut Game, s: Uid, p: u8, c: &mut Ctx) -> Res {
    if !item_banished_my_turn(g, p, c) {
        return Ok(());
    }
    let opts: Vec<Uid> = g
        .chars(Game::opp(p))
        .into_iter()
        .filter(|&u| willpower(g, u) - g.c(u).damage <= 2 - ab::resist(g, u))
        .collect();
    if !opts.is_empty() && may_pay(g, p, s, 1)? {
        let info = AskInfo { amount: Some(2), ..Default::default() };
        if let Some(t) = choose_i(g, p, opts, "damage", info)? {
            damage(g, t, 2, Some(s))?;
        }
    }
    Ok(())
}

// 11-196 Keep the Ancient Ways
fn keep_ancient_ways(g: &mut Game, _s: Uid, p: u8, _c: &mut Ctx) -> Res {
    let o = Game::opp(p);
    g.locks.push((o, p, "action"));
    g.locks.push((o, p, "item"));
    Ok(())
}

// 11-198 Let's Get Dangerous
fn lets_get_dangerous(g: &mut Game, _s: Uid, p: u8, _c: &mut Ctx) -> Res {
    for q in [p, Game::opp(p)] {
        {
            let Game { rng, players, .. } = &mut *g;
            rng.shuffle(&mut players[q as usize].deck);
            players[q as usize].known_bottom.clear();
            players[q as usize].known_top.clear();
        }
        let Some(top) = reveal_top(g, q) else { continue };
        if is_char(g, top) {
            play_free(g, q, Some(top))?;
        } else {
            to_bottom(g, top)?;
        }
    }
    Ok(())
}

// 11-203 Containment Unit
fn got_you_now(g: &mut Game, s: Uid, p: u8, _c: &mut Ctx) -> Res {
    if let Some(t) = choose_any(g, p, Side::Opp, false)? {
        g.cm(s).mods.push(Mod { key: "link", amount: t as i32, until: -9 });
    }
    Ok(())
}

fn linked(g: &Game, s: Uid, u: Uid) -> bool {
    g.c(s).mods.iter().any(|m| m.key == "link" && m.amount == u as i32)
}

fn power_supply(g: &mut Game, s: Uid, p: u8, _c: &mut Ctx) -> Res {
    let any_linked =
        g.c(s).mods.iter().any(|m| m.key == "link" && g.c(m.amount as Uid).zone == Zone::Play);
    if !g.pl(p).hand.is_empty() && any_linked {
        discard_own(g, p, 1, |_| true)?;
        Ok(())
    } else {
        banish(g, s)
    }
}

// 11-204 Darkwing Tower
fn evil_vanquished(g: &mut Game, s: Uid, p: u8, c: &mut Ctx) -> Res {
    let Some(u) = prev(c) else { return Ok(()) };
    if !my_turn(g, p) || g.c(u).owner == p || !is_char(g, u) {
        return Ok(());
    }
    if !ab::has_class(g, u, "Villain") {
        return Ok(());
    }
    let opts: Vec<Uid> = here(g, s).into_iter().filter(|&x| g.c(x).exerted).collect();
    if !opts.is_empty() {
        let dflt = max_by(&opts, |x| strength(g, x));
        let t = decide(g, p, "ready_target", &opts, dflt, false, AskInfo { uid: Some(s), ..Default::default() }).unwrap();
        ready(g, t);
        cant(g, t, "quest", None);
    }
    Ok(())
}

// 12-2 Monterey Jack
fn birds_eye(g: &mut Game, _s: Uid, p: u8, _c: &mut Ctx) -> Res {
    let Some(top) = reveal_top(g, p) else { return Ok(()) };
    if is_char(g, top) {
        g.move_to(top, Zone::Hand)
    } else {
        to_bottom(g, top)
    }
}

// 12-21 Woody - Leader of the Toys
fn lets_go_home(g: &mut Game, _s: Uid, p: u8, _c: &mut Ctx) -> Res {
    let top: Vec<Uid> = g.pl(p).deck.iter().take(4).copied().collect();
    let opts: Vec<Uid> = top
        .iter()
        .copied()
        .filter(|&u| {
            let d = g.c(u).d;
            (d.ctype == CardType::Character && d.has_class("Toy"))
                || (d.ctype == CardType::Location && named(d, "Andy's Room"))
        })
        .collect();
    let x = if opts.is_empty() {
        None
    } else {
        g.ask_card_i(p, "look_take", &opts, &AskInfo { allow_none: Some(true), ..Default::default() })
    };
    if let Some(x) = x {
        g.move_to(x, Zone::Hand)?;
    }
    for &u in &top {
        if Some(u) != x {
            to_bottom(g, u)?;
        }
    }
    Ok(())
}

// 12-28 Ranger Team-Up
fn ranger_team_up(g: &mut Game, _s: Uid, p: u8, _c: &mut Ctx) -> Res {
    if let Some(t) = choose_any(g, p, Side::Own, false)? {
        let n = willpower(g, t);
        tmp(g, t, "str", n);
    }
    Ok(())
}

// 12-31 Metamorphosis
fn metamorphosis(g: &mut Game, _s: Uid, p: u8, _c: &mut Ctx) -> Res {
    let mut best: Option<(Uid, Uid)> = None;
    for &u in &g.pl(p).discard {
        let dd = g.c(u).d;
        if dd.ctype != CardType::Character || dd.shift.is_none() {
            continue;
        }
        let names: Vec<&str> =
            if !dd.shift_names.is_empty() { dd.shift_names.clone() } else { dd.name.split(" & ").collect() };
        for t in g.chars(p) {
            let td = g.c(t).d;
            if dd.shift_any
                || names.contains(&td.name)
                || names.iter().any(|n| td.name.split(" & ").any(|x| x == *n))
            {
                if best.map_or(true, |b| dd.cost > g.c(b.0).d.cost) {
                    best = Some((u, t));
                }
            }
        }
    }
    let Some((u, t)) = best else { return Ok(()) };
    g.move_to(u, Zone::Hand)?;
    g.enter_play(u, Some(t))
}

// 12-32 When You Need Help, Just Call
fn need_help(g: &mut Game, _s: Uid, p: u8, _c: &mut Ctx) -> Res {
    if g.chars(Game::opp(p)).len() <= g.chars(p).len() {
        return Ok(());
    }
    let opts: Vec<Uid> = g.pl(p).hand.iter().copied().filter(|&u| is_char(g, u) && g.c(u).d.cost <= 4).collect();
    let x = best_free(g, p, &opts, true);
    if x.is_some() {
        play_free(g, p, x)?;
    }
    Ok(())
}

// 12-33 Safety Rope
fn grab_hold(g: &mut Game, _s: Uid, p: u8, _c: &mut Ctx) -> Res {
    if let Some(x) = discard_pick(g, p, |d| d.ctype == CardType::Character, "play_from_discard", true, None) {
        g.move_to(x, Zone::Deck)?;
        g.on_top(x);
    }
    Ok(())
}

fn pack_it_up(g: &mut Game, s: Uid, p: u8, _c: &mut Ctx) -> Res {
    if g.pl(p).hand.len() <= 2 {
        banish(g, s)?;
        draw(g, p, 1)?;
    }
    Ok(())
}

// 12-34 Andy's Room
fn only_one_here(g: &Game, s: Uid, u: Uid) -> bool {
    let h: Vec<Uid> = g.chars(g.c(s).owner).into_iter().filter(|&x| g.c(x).at == s as i16).collect();
    h.len() == 1 && h[0] == u
}

// 12-37 Snow White - Merry as the Morning
fn clarion_call(g: &mut Game, s: Uid, p: u8, _c: &mut Ctx) -> Res {
    let opts: Vec<Uid> = g
        .chars(p)
        .into_iter()
        .filter(|&u| u != s && ab::has_class(g, u, "Seven Dwarfs") && g.c(u).exerted)
        .collect();
    if !opts.is_empty() {
        let dflt = min_by(&opts, |u| g.c(u).d.cost);
        let t = decide(g, p, "bounce_own", &opts, dflt, false, AskInfo { uid: Some(s), ..Default::default() }).unwrap();
        to_hand(g, t)?;
        draw(g, p, 1)?;
    }
    Ok(())
}

// 12-54 Edna Mode
fn no_capes(g: &mut Game, _s: Uid, p: u8, _c: &mut Ctx) -> Res {
    let o = Game::opp(p);
    let opts: Vec<Uid> = items(g, o).into_iter().filter(|&u| g.c(u).d.cost <= 2).collect();
    if let Some(t) = choose(g, p, opts, "banish_target", true)? {
        to_hand(g, t)?;
        draw(g, o, 1)?;
    }
    Ok(())
}

// 12-56 Pepa Madrigal
fn silver_lining(g: &mut Game, s: Uid, p: u8, c: &mut Ctx) -> Res {
    if own_char_healed(g, p, c) && my_turn(g, p) && !g.c(s).used.has("once:silver") {
        g.cm(s).used.add("once:silver");
        draw(g, p, 1)?;
    }
    Ok(())
}

// 12-58 Alma Madrigal
fn thats_enough(g: &mut Game, _s: Uid, p: u8, c: &mut Ctx) -> Res {
    if own_char_healed(g, p, c) {
        let t = choose_char(g, p, Side::Opp, |g, u| !g.c(u).exerted, None, true, None, false)?;
        if let Some(t) = t {
            exert(g, t)?;
        }
    }
    Ok(())
}

// 12-60 Luisa Madrigal
fn i_can_take_it(g: &mut Game, s: Uid, p: u8, _c: &mut Ctx) -> Res {
    let opts: Vec<Uid> = g.chars(p).into_iter().filter(|&u| u != s && g.c(u).damage != 0).collect();
    if !opts.is_empty() {
        let dflt = max_by(&opts, |u| char_val(g, u));
        let info = AskInfo { uid: Some(s), effect: Some("move_damage_from"), ..Default::default() };
        let t = decide(g, p, "heal", &opts, dflt, false, info).unwrap();
        g.cm(t).damage -= 1;
        g.put_damage(s, 1);
    }
    if g.c(s).damage >= 3 {
        if let Some(t) = choose_any(g, p, Side::Opp, false)? {
            let n = g.c(s).damage;
            g.cm(s).damage = 0;
            g.put_damage(t, n);
        }
    }
    Ok(())
}

fn i_can_take_it_can(g: &Game, u: Uid) -> bool {
    let p = g.c(u).owner;
    g.chars(p).iter().any(|&x| x != u && g.c(x).damage != 0)
        || (g.c(u).damage >= 3 && !g.chars(Game::opp(p)).is_empty())
}

// 12-63 Super Relocation Program
fn super_relocation(g: &mut Game, _s: Uid, p: u8, _c: &mut Ctx) -> Res {
    let opts = g.chars(p).into_vec();
    if opts.is_empty() {
        return Ok(());
    }
    let heroes: Vec<Uid> = opts.iter().copied().filter(|&u| ab::has_class(g, u, "Hero")).collect();
    let pool = if heroes.is_empty() { opts } else { heroes };
    let Some(t) = choose(g, p, pool, "return_to_hand", false)? else { return Ok(()) };
    let hero = ab::has_class(g, t, "Hero");
    to_hand(g, t)?;
    if hero {
        draw(g, p, 2)?;
    }
    Ok(())
}

// 12-67 DunBroch Family Tapestry
fn mend_the_bond(g: &mut Game, _s: Uid, p: u8, _c: &mut Ctx) -> Res {
    for q in [p, Game::opp(p)] {
        let chars: Vec<Uid> = g.pl(q).discard.iter().copied().filter(|&x| is_char(g, x)).collect();
        for u in chars {
            g.move_to(u, Zone::Deck)?;
        }
        let Game { rng, players, .. } = &mut *g;
        rng.shuffle(&mut players[q as usize].deck);
            players[q as usize].known_bottom.clear();
            players[q as usize].known_top.clear();
    }
    Ok(())
}

// 12-68 Ring of Stones
fn part_the_veil(g: &mut Game, s: Uid, p: u8, c: &mut Ctx) -> Res {
    if c.loc == Some(s) && my_turn(g, p) && !g.c(s).used.has("once:veil") {
        g.cm(s).used.add("once:veil");
        lore(g, p, 1);
    }
    Ok(())
}

// 12-77 RC
fn pay_battery(g: &mut Game, _s: Uid, p: u8, _c: &mut Ctx) -> Res {
    if g.ink_available(p) >= 1 {
        g.pay_ink(p, 1)?;
    }
    Ok(())
}

// 12-78 Lord MacGuffin
fn wait_for_it(g: &mut Game, s: Uid, p: u8, _c: &mut Ctx) -> Res {
    let opts: Vec<Uid> = g.chars(Game::opp(p)).into_iter().filter(|&u| g.c(u).damage != 0).collect();
    if opts.is_empty() || g.c(s).exerted {
        return Ok(());
    }
    let info = AskInfo { may: true, amount: Some(3), ..Default::default() };
    if let Some(t) = choose_i(g, p, opts, "damage", info)? {
        g.cm(s).exerted = true;
        damage(g, t, 3, Some(s))?;
    }
    Ok(())
}

// 12-83 Alien - True Believer
fn he_has_been_chosen(g: &mut Game, s: Uid, p: u8, _c: &mut Ctx) -> Res {
    if !my_turn(g, p) {
        return Ok(());
    }
    let opts: Vec<Uid> =
        g.pl(p).discard.iter().copied().filter(|&u| u != s && is_char(g, u) && named(g.c(u).d, "Alien")).collect();
    if let Some(&x) = opts.first() {
        g.move_to(x, Zone::Hand)?;
    }
    Ok(())
}

// 12-85 Buzz Lightyear - On the Way
fn secret_mission(g: &mut Game, _s: Uid, p: u8, c: &mut Ctx) -> Res {
    if let Some(u) = prev(c) {
        if paid_le2(p, c) && !is_char(g, u) {
            draw(g, p, 1)?;
            discard_own(g, p, 1, |_| true)?;
        }
    }
    Ok(())
}

fn worlds_greatest_toy(g: &mut Game, s: Uid, p: u8, c: &mut Ctx) -> Res {
    if let Some(u) = prev(c) {
        if paid_le2(p, c) && is_char(g, u) {
            let t = choose_char(g, p, Side::Opp, |g, x| g.c(x).damage > 0, None, false, None, false)?;
            if let Some(t) = t {
                damage(g, t, 1, Some(s))?;
            }
        }
    }
    Ok(())
}

// 12-86 Elinor
fn coordinated_efforts(g: &mut Game, s: Uid, p: u8, _c: &mut Ctx) -> Res {
    if g.chars(p).iter().filter(|&&u| g.c(u).exerted).count() < 3 {
        return Ok(());
    }
    if let Some(t) = choose_any(g, p, Side::Opp, false)? {
        damage(g, t, 1, Some(s))?;
    }
    lore(g, p, 1);
    draw(g, p, 1)
}

// 12-89 Merida - Gifted Archer
fn fierce_protection(g: &mut Game, s: Uid, p: u8, c: &mut Ctx) -> Res {
    if let Some(a) = prev(c) {
        if g.c(a).owner != p && g.c(s).exerted && g.c(a).zone == Zone::Play {
            damage(g, a, 1, Some(s))?;
        }
    }
    Ok(())
}

// 12-90 The Queen - Devious Disguise
fn evil_scheme(g: &mut Game, _s: Uid, p: u8, _c: &mut Ctx) -> Res {
    if g.pl(Game::opp(p)).lore <= 12 {
        draw(g, p, 1)?;
        lore(g, Game::opp(p), 2);
    }
    Ok(())
}

// 12-93 Helga Sinclair
fn combat_training(g: &mut Game, s: Uid, p: u8, _c: &mut Ctx) -> Res {
    let n = if g.pl(p).discarded_turn >= 2 { 2 } else { 1 };
    if let Some(t) = choose_any(g, p, Side::Opp, false)? {
        damage(g, t, n, Some(s))?;
    }
    Ok(())
}

// 12-96 Sabotage
fn sabotage(g: &mut Game, _s: Uid, p: u8, _c: &mut Ctx) -> Res {
    let o = Game::opp(p);
    let il = |g: &Game, u: Uid| matches!(g.c(u).d.ctype, CardType::Item | CardType::Location);
    let opts: Vec<Uid> = g.pl(o).play.iter().copied().filter(|&u| il(g, u)).collect();
    let Some(t) = choose(g, p, opts, "banish_target", false)? else { return Ok(()) };
    let name = g.c(t).d.name;
    for q in [o, p] {
        for u in g.pl(q).play.clone() {
            if il(g, u) && g.c(u).d.name == name {
                banish(g, u)?;
            }
        }
    }
    Ok(())
}

// 12-97 The Family Scattered
fn family_scattered(g: &mut Game, _s: Uid, p: u8, _c: &mut Ctx) -> Res {
    let o = Game::opp(p);
    let mut mine = g.chars(o);
    sort_by_f(&mut mine, |u| char_val(g, u));
    mine.truncate(3);
    if mine.is_empty() {
        return Ok(());
    }
    sort_by_f(&mut mine, |u| -char_val(g, u));
    to_hand(g, mine[0])?;
    if mine.len() > 1 {
        to_bottom(g, *mine.last().unwrap())?;
    }
    if mine.len() > 2 {
        gn::leave_play(g, mine[1], Zone::Deck, true)?;
        g.move_to(mine[1], Zone::Deck)?;
        g.on_top(mine[1]);
    }
    Ok(())
}

// 12-99 The Claw
fn the_claw(g: &mut Game, _s: Uid, p: u8, _c: &mut Ctx) -> Res {
    if let Some(t) = choose_char(g, p, Side::Opp, |_, _| true, Some("bounce"), false, None, false)? {
        to_hand(g, t)?;
    }
    Ok(())
}

fn claw_pay(g: &mut Game, s: Uid) -> Res<i32> {
    let p = g.c(s).owner;
    let mine = g.chars(p);
    let dflt = min_by(&mine, |x| char_val(g, x)).expect("min() of an empty list");
    let u = decide(g, p, "banish_own", &mine, Some(dflt), false, AskInfo { uid: Some(s), ..Default::default() }).unwrap();
    banish(g, u)?;
    Ok(0)
}

// 12-102 Pizza Planet
fn heavily_guarded(g: &mut Game, s: Uid, _p: u8, c: &mut Ctx) -> Res {
    if let Some(t) = c.target {
        if g.c(t).at == s as i16 {
            let o = Game::opp(g.c(t).owner);
            lose(g, o, 1);
        }
    }
    Ok(())
}

// 12-111 Jingle Joe
fn turn_out_the_light(g: &mut Game, s: Uid, p: u8, c: &mut Ctx) -> Res {
    let Some(u) = prev(c) else { return Ok(()) };
    if u == s || !my_turn(g, p) || g.c(u).owner != p || !g.c(u).d.has_class("Toy") {
        return Ok(());
    }
    if let Some(t) = choose_any(g, p, Side::Own, false)? {
        until(g, t, "kw:evasive", 1, p);
    }
    Ok(())
}

// 12-113 Roller Bob
fn time_to_move(g: &mut Game, s: Uid, p: u8, _c: &mut Ctx) -> Res {
    let mut opts: Vec<Uid> = g.pl(p).discard.iter().copied().filter(|&x| is_char(g, x)).collect();
    if opts.len() < 2 || g.chars(Game::opp(p)).is_empty() {
        return Ok(());
    }
    opts.sort_by_key(|&x| g.c(x).d.cost);
    for &u in opts.iter().take(2) {
        to_bottom(g, u)?;
    }
    tmp(g, s, "kw:rush", 1);
    Ok(())
}

fn toy_in_discard(g: &Game, p: u8) -> Vec<Uid> {
    g.pl(p).discard.iter().copied().filter(|&x| is_char(g, x) && g.c(x).d.has_class("Toy")).collect()
}

// 12-114 Hand-in-the-Box
fn spring_loaded_pay(g: &mut Game, s: Uid, p: u8, _c: &mut Ctx) -> Res {
    let opts = toy_in_discard(g, p);
    if !opts.is_empty() {
        let dflt = min_by(&opts, |x| g.c(x).d.cost);
        let x = decide(g, p, "bottom_from_discard", &opts, dflt, false, AskInfo { uid: Some(s), ..Default::default() }).unwrap();
        to_bottom(g, x)?;
    }
    Ok(())
}

// 12-119 Babyhead
fn tighten_bolts(g: &mut Game, _s: Uid, p: u8, c: &mut Ctx) -> Res {
    if paid_le2(p, c) {
        if let Some(t) = choose_any(g, p, Side::Own, false)? {
            tmp(g, t, "str", 2);
        }
    }
    Ok(())
}

// 12-120 Bouncing Ducky
fn repurposed(g: &mut Game, _s: Uid, p: u8, _c: &mut Ctx) -> Res {
    for u in toy_in_discard(g, p) {
        to_bottom(g, u)?;
    }
    Ok(())
}

// 12-121 Jack-Jack Parr
fn weird_things(g: &mut Game, s: Uid, p: u8, _c: &mut Ctx) -> Res {
    let Some(top) = reveal_top(g, p) else { return Ok(()) };
    g.move_to(top, Zone::Discard)?;
    match g.c(top).d.ctype {
        CardType::Character => tmp(g, s, "str", 2),
        CardType::Action | CardType::Item => tmp(g, s, "lore", 2),
        CardType::Location => {
            if let Some(x) = choose_any(g, p, Side::Opp, false)? {
                banish(g, x)?;
            }
        }
    }
    Ok(())
}

pub static FNS: &[Entry] = &[
    ("custom_cards3._giving_heart", Effect(giving_heart)),
    ("custom_cards3._bah_humbug", Effect(bah_humbug)),
    ("custom_cards3._and_then", Effect(and_then)),
    ("custom_cards3._visiting_past", Effect(visiting_past)),
    ("custom_cards3._wipe_out", Effect(wipe_out)),
    ("custom_cards3._sudden_spin", Effect(sudden_spin)),
    ("custom_cards3._what_did_you_need", Effect(what_did_you_need)),
    ("custom_cards3._shadow_power", Effect(shadow_power)),
    ("custom_cards3._insta_armor", Effect(insta_armor)),
    ("custom_cards3._take_that", Effect(take_that)),
    ("custom_cards3._keep_ancient_ways", Effect(keep_ancient_ways)),
    ("custom_cards3._lets_get_dangerous", Effect(lets_get_dangerous)),
    ("custom_cards3._got_you_now", Effect(got_you_now)),
    ("custom_cards3._power_supply", Effect(power_supply)),
    ("custom_cards3._evil_vanquished", Effect(evil_vanquished)),
    ("custom_cards3._birds_eye", Effect(birds_eye)),
    ("custom_cards3._lets_go_home", Effect(lets_go_home)),
    ("custom_cards3._ranger_team_up", Effect(ranger_team_up)),
    ("custom_cards3._metamorphosis", Effect(metamorphosis)),
    ("custom_cards3._need_help", Effect(need_help)),
    ("custom_cards3._grab_hold", Effect(grab_hold)),
    ("custom_cards3._pack_it_up", Effect(pack_it_up)),
    ("custom_cards3._clarion_call", Effect(clarion_call)),
    ("custom_cards3._no_capes", Effect(no_capes)),
    ("custom_cards3._silver_lining", Effect(silver_lining)),
    ("custom_cards3._thats_enough", Effect(thats_enough)),
    ("custom_cards3._i_can_take_it", Effect(i_can_take_it)),
    ("custom_cards3._i_can_take_it_can", Can(i_can_take_it_can)),
    ("custom_cards3._super_relocation", Effect(super_relocation)),
    ("custom_cards3._mend_the_bond", Effect(mend_the_bond)),
    ("custom_cards3._part_the_veil", Effect(part_the_veil)),
    ("custom_cards3._pay_battery", Effect(pay_battery)),
    ("custom_cards3._wait_for_it", Effect(wait_for_it)),
    ("custom_cards3._he_has_been_chosen", Effect(he_has_been_chosen)),
    ("custom_cards3._secret_mission", Effect(secret_mission)),
    ("custom_cards3._worlds_greatest_toy", Effect(worlds_greatest_toy)),
    ("custom_cards3._coordinated_efforts", Effect(coordinated_efforts)),
    ("custom_cards3._fierce_protection", Effect(fierce_protection)),
    ("custom_cards3._evil_scheme", Effect(evil_scheme)),
    ("custom_cards3._combat_training", Effect(combat_training)),
    ("custom_cards3._sabotage", Effect(sabotage)),
    ("custom_cards3._family_scattered", Effect(family_scattered)),
    ("custom_cards3._the_claw", Effect(the_claw)),
    ("custom_cards3._claw_pay", Pay(claw_pay)),
    ("custom_cards3._heavily_guarded", Effect(heavily_guarded)),
    ("custom_cards3._turn_out_the_light", Effect(turn_out_the_light)),
    ("custom_cards3._time_to_move", Effect(time_to_move)),
    ("custom_cards3._spring_loaded_pay", Effect(spring_loaded_pay)),
    ("custom_cards3._tighten_bolts", Effect(tighten_bolts)),
    ("custom_cards3._repurposed", Effect(repurposed)),
    ("custom_cards3._weird_things", Effect(weird_things)),
    // lambdas
    (
        "11-159:quest0.effects.0.1",
        Effect(|g, s, _p, _c| g.put_under(s)),
    ),
    ("11-168:act0.cost.can", Can(|g, u| g.chars(g.c(u).owner).iter().any(|&x| g.c(x).damage != 0))),
    ("11-179:act0.effects.0.1", Effect(|g, _s, p, _c| draw(g, p, 1))),
    ("11-179:act0.cost.can", Can(|g, u| fx(g, 1 - g.c(u).owner, "ch_banished"))),
    (
        "11-187:s.0.2",
        AFlag(|g, s, u, _c| g.c(u).owner == g.c(s).owner && g.c(u).d.has_class("Gargoyle")),
    ),
    (
        "11-193:s.0.2",
        AFlag(|g, s, u, c| {
            let o = g.c(s).owner as i32;
            let chooser = match c {
                Some(AuraCtx::Player(q)) => Some(q as i32),
                Some(AuraCtx::Attacker(a)) => Some(a as i32),
                None => None,
            };
            u == s && matches!(chooser, Some(q) if q != o)
        }),
    ),
    (
        "11-197:action0.effects.0.1",
        Effect(|g, s, p, _c| {
            if let Some(t) = choose_any(g, p, Side::Opp, false)? {
                let n = if g.chars(p).iter().any(|&u| named(g.c(u).d, "Darkwing Duck")) { 3 } else { 2 };
                damage(g, t, n, Some(s))?;
            }
            Ok(())
        }),
    ),
    ("11-202:s.0.2", AFlag(|g, s, u, _c| g.c(u).owner != g.c(s).owner && is_char(g, u))),
    (
        "11-202:act0.effects.0.1",
        Effect(|g, _s, p, _c| {
            lore(g, p, 1);
            Ok(())
        }),
    ),
    ("11-202:act0.cost.can", Can(|g, _u| fx(g, 0, "ch_banished") || fx(g, 1, "ch_banished"))),
    ("11-203:s.0.2", AFlag(|g, s, u, _c| linked(g, s, u))),
    ("11-203:s.1.2", AFlag(|g, s, u, _c| linked(g, s, u))),
    ("12-12:f.cant_quest.1", Cond(|g, s, _c| !g.chars(g.c(s).owner).iter().any(|&u| willpower(g, u) >= 4))),
    (
        "12-14:play0.effects.0.1",
        Effect(|g, _s, p, _c| {
            discard_to_hand(g, p, |d| d.ctype == CardType::Character && d.willpower >= 4)?;
            Ok(())
        }),
    ),
    (
        "12-16:play0.effects.0.1",
        Effect(|g, _s, p, _c| {
            if fx(g, p, "healed") {
                lore(g, p, 1);
            }
            Ok(())
        }),
    ),
    (
        "12-19:ev:heal0.effects.0.1",
        Effect(|g, _s, p, c| {
            if own_char_healed(g, p, c) {
                lore(g, p, c.amount.unwrap_or(0));
            }
            Ok(())
        }),
    ),
    (
        "12-20:ev:paid0.effects.0.1",
        Effect(|g, _s, p, c| {
            if paid_le2(p, c) {
                if let Some(t) = choose_any(g, p, Side::Opp, false)? {
                    until(g, t, "str", -1, p);
                }
            }
            Ok(())
        }),
    ),
    ("12-34:s.0.2", Stat(|g, s, u| if only_one_here(g, s, u) { 2 } else { 0 })),
    ("12-34:s.1.2", Stat(|g, s, u| only_one_here(g, s, u) as i32)),
    (
        "12-57:play0.effects.0.1",
        Effect(|g, _s, p, _c| {
            for u in g.chars(p) {
                if !named(g.c(u).d, "Mor'du") {
                    exert(g, u)?;
                }
            }
            Ok(())
        }),
    ),
    (
        "12-57:s.0.2",
        AFlag(|g, s, u, _c| g.c(u).owner == g.c(s).owner && is_char(g, u) && !named(g.c(u).d, "Mor'du")),
    ),
    (
        "12-67:act0.cost.can",
        Can(|g, u| g.pl(g.c(u).owner).discard.iter().filter(|&&x| is_char(g, x)).count() >= 4),
    ),
    (
        "12-68:s.0.1",
        MoveFn(|g, s, u, loc| if loc == s && g.c(u).exerted && g.c(u).owner == g.c(s).owner { -99 } else { 0 }),
    ),
    ("12-77:f.cant_quest.1", Cond(|g, s, _c| g.ink_available(g.c(s).owner) < 1)),
    ("12-77:f.cant_challenge.1", Cond(|g, s, _c| g.ink_available(g.c(s).owner) < 1)),
    (
        "12-83:s.0.2",
        Stat(|g, s, u| {
            if u == s {
                g.chars(g.c(s).owner).iter().filter(|&&x| x != s && ab::has_class(g, x, "Toy")).count() as i32
            } else {
                0
            }
        }),
    ),
    (
        "12-98:s.0.1",
        CostSelf(|g, u, _p| {
            if g.banished_ids.iter().any(|&x| named(card(x), "Buzz Lightyear")) {
                -g.c(u).d.cost
            } else {
                0
            }
        }),
    ),
    (
        "12-98:act0.effects.0.1",
        Effect(|g, _s, p, _c| {
            for t in ["action", "item"] {
                g.plm(p).type_discounts.add(t, 1);
            }
            Ok(())
        }),
    ),
    ("12-99:act0.cost.can", Can(|g, u| !g.chars(g.c(u).owner).is_empty() && !g.chars(1 - g.c(u).owner).is_empty())),
    ("12-102:s.0.1", MoveFn(|g, s, u, loc| if loc == s && ab::has_class(g, u, "Toy") { -99 } else { 0 })),
    (
        "12-108:s.0.2",
        Stat(|g, s, u| {
            let o = g.c(s).owner;
            (u == s && my_turn(g, o) && g.pl(o).discarded_turn >= 2) as i32
        }),
    ),
    (
        "12-114:s.0.1",
        CostSelf(|g, u, p| if !toy_in_discard(g, p).is_empty() { -g.c(u).d.cost } else { 0 }),
    ),
];

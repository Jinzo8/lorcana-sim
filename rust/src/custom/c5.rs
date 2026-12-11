//! Port of lorcana/custom_cards5.py (Core sets 13-14).

use super::kit::*;
use super::{Entry, Native::*};
use crate::abilities as ab;
use crate::cards::{CardDef, CardType};
use crate::game::Game;
use crate::generic::{self as gn, Ctx};
use crate::policy::AskInfo;
use crate::state::{Mod, Res, Uid, Zone};

fn is_char(g: &Game, u: Uid) -> bool {
    g.c(u).d.ctype == CardType::Character
}

fn fx(g: &Game, p: u8, name: &str) -> bool {
    g.turn_fx.iter().any(|&(q, n)| q == p && n == name)
}

fn scry1(g: &mut Game, _s: Uid, p: u8, _c: &mut Ctx) -> Res {
    if let Some(top) = reveal_top(g, p) {
        if g.c(top).d.cost > g.pl(p).inkwell.len() as i32 + 2 {
            to_bottom(g, top)?;
        }
    }
    Ok(())
}

/// Reveal the top card: into hand if pred(def) else on the bottom.
fn reveal_take(g: &mut Game, p: u8, pred: impl Fn(&CardDef) -> bool) -> Res<Option<Uid>> {
    let Some(top) = reveal_top(g, p) else { return Ok(None) };
    if pred(g.c(top).d) {
        g.move_to(top, Zone::Hand)?;
        return Ok(Some(top));
    }
    to_bottom(g, top)?;
    Ok(None)
}

fn look_take(
    g: &mut Game,
    p: u8,
    n: usize,
    pred: impl Fn(&CardDef) -> bool,
    take: usize,
    rest_discard: bool,
) -> Res<Vec<Uid>> {
    let top: Vec<Uid> = g.pl(p).deck.iter().take(n).copied().collect();
    let mut got = vec![];
    for _ in 0..take {
        let opts: Vec<Uid> = top.iter().copied().filter(|&u| !got.contains(&u) && pred(g.c(u).d)).collect();
        if opts.is_empty() {
            break;
        }
        let info = AskInfo { allow_none: Some(true), ..Default::default() };
        let Some(x) = g.ask_card_i(p, "look_take", &opts, &info) else { break };
        got.push(x);
        g.move_to(x, Zone::Hand)?;
    }
    for &u in &top {
        if !got.contains(&u) {
            if rest_discard {
                g.move_to(u, Zone::Discard)?;
            } else {
                to_bottom(g, u)?;
            }
        }
    }
    Ok(got)
}

/// Play u (hand, discard or top of deck) paying its cost, if affordable.
fn pay_play(g: &mut Game, p: u8, u: Uid) -> Res<bool> {
    let d = g.c(u).d;
    let cost = if d.ctype == CardType::Character { g.char_cost(p, u, d.cost) } else { g.other_cost(p, u) };
    if cost > g.ink_available(p) {
        return Ok(false);
    }
    g.pay_ink(p, cost)?;
    play_free(g, p, Some(u))
}

fn move_pair(g: &mut Game, s: Uid, p: u8, buff: Option<(&'static str, i32)>) -> Res {
    let Some(loc) = best_location(g, p) else { return Ok(()) };
    move_to_loc(g, s, loc)?;
    let others: Vec<Uid> = g.chars(p).into_iter().filter(|&u| u != s && g.c(u).at != loc as i16).collect();
    if !others.is_empty() {
        let dflt = max_by(&others, |x| (!g.c(x).exerted, g.c(x).d.lore));
        let u = decide(g, p, "move_to_location", &others, dflt, false, AskInfo { uid: Some(s), ..Default::default() }).unwrap();
        move_to_loc(g, u, loc)?;
        if let Some((k, n)) = buff {
            tmp(g, u, k, n);
        }
    }
    Ok(())
}

fn move_self(g: &mut Game, s: Uid, p: u8, pred: impl Fn(&Game, Uid) -> bool) -> Res {
    let locs: Vec<Uid> =
        locations(g, p).into_iter().filter(|&x| x as i16 != g.c(s).at && pred(g, x)).collect();
    if !locs.is_empty() {
        let dflt = max_by(&locs, |x| g.c(x).d.lore);
        let l = decide(g, p, "which_location", &locs, dflt, false, AskInfo { uid: Some(s), ..Default::default() }).unwrap();
        move_to_loc(g, s, l)?;
    }
    Ok(())
}

fn floodborn_banished(g: &Game, p: u8, c: &Ctx) -> bool {
    matches!(prev(c), Some(u) if g.c(u).owner == p && is_char(g, u) && g.c(u).d.has_class("Floodborn"))
}

fn moved_here(g: &mut Game, s: Uid, c: &Ctx, key: &'static str) -> bool {
    if c.loc != Some(s) || g.c(s).used.has(key) {
        return false;
    }
    g.cm(s).used.add(key);
    true
}

fn drop(g: &mut Game, p: u8, n: i32) -> Res {
    g.get_drop(p, n)
}

fn song_in_discard(g: &Game, p: u8) -> bool {
    g.pl(p).discard.iter().any(|&u| g.c(u).d.song)
}

fn unique_item(g: &Game, p: u8, u: Uid) -> bool {
    let nm = g.c(u).d.name;
    !g.pl(p).play.iter().any(|&x| x != u && g.c(x).d.ctype == CardType::Item && g.c(x).d.name == nm)
}

fn hand_char_names(g: &Game, p: u8) -> Vec<&'static str> {
    g.pl(p).hand.iter().filter(|&&u| is_char(g, u)).map(|&u| g.c(u).d.name).collect()
}

// 13-88 Kevin
fn back_to_nest(g: &mut Game, s: Uid, _p: u8, _c: &mut Ctx) -> Res {
    gn::leave_play(g, s, Zone::Deck, true)?;
    g.move_to(s, Zone::Deck)?;
    g.on_top(s);
    Ok(())
}

// 13-89 Peter Pan - Created by the Vine
fn clever_trick(g: &mut Game, _s: Uid, p: u8, c: &mut Ctx) -> Res {
    if let Some(t) = c.target {
        if g.c(t).owner == p && is_char(g, t) && ab::has_class(g, t, "Floodborn") {
            let q = c.player.expect("ctx player");
            discard_own(g, q, 1, |_| true)?;
        }
    }
    Ok(())
}

// 13-93 Mother Gothel / 13-200
fn mummys_back(g: &mut Game, s: Uid, p: u8, _c: &mut Ctx) -> Res {
    if my_turn(g, p) && g.c(s).zone == Zone::Discard {
        pay_play(g, p, s)?;
    }
    Ok(())
}

// 13-100 Rapunzel & Flynn Rider
fn fresh_start(g: &mut Game, _s: Uid, p: u8, c: &mut Ctx) -> Res {
    if let Some(u) = prev(c) {
        if my_turn(g, p) && c.player == Some(p) && is_char(g, u) {
            pay_play(g, p, u)?;
        }
    }
    Ok(())
}

// 13-107 Vine Pod
fn vine_pod_can(g: &Game, s: Uid) -> bool {
    let p = g.c(s).owner;
    let names = hand_char_names(g, p);
    g.chars(p).iter().any(|&u| names.contains(&g.c(u).d.name))
}

fn regenerate(g: &mut Game, s: Uid, p: u8, _c: &mut Ctx) -> Res {
    let names = hand_char_names(g, p);
    let opts: Vec<Uid> = g.chars(p).into_iter().filter(|&u| names.contains(&g.c(u).d.name)).collect();
    if opts.is_empty() {
        return Ok(());
    }
    let dflt = min_by(&opts, |u| char_val(g, u));
    let t = decide(g, p, "banish_own", &opts, dflt, false, AskInfo { uid: Some(s), ..Default::default() }).unwrap();
    let nm = g.c(t).d.name;
    banish(g, t)?;
    let new: Vec<Uid> = g.pl(p).hand.iter().copied().filter(|&u| is_char(g, u) && g.c(u).d.name == nm).collect();
    let x = best_free(g, p, &new, true);
    if x.is_some() {
        play_free(g, p, x)?;
    }
    Ok(())
}

// 13-109 Dash Parr
fn follow_me(g: &mut Game, _s: Uid, p: u8, _c: &mut Ctx) -> Res {
    if let Some(top) = reveal_top(g, p) {
        if !pay_play(g, p, top)? {
            g.move_to(top, Zone::Discard)?;
        }
    }
    Ok(())
}

// 13-113 Carl Fredricksen - On the Move
fn moving_partner(g: &mut Game, s: Uid, p: u8, c: &mut Ctx) -> Res {
    let Some(loc) = c.played else { return Ok(()) };
    if g.c(loc).zone != Zone::Play || g.c(loc).d.ctype != CardType::Location {
        return Ok(());
    }
    move_to_loc(g, s, loc)?;
    let others: Vec<Uid> = g.chars(p).into_iter().filter(|&u| u != s && g.c(u).at != loc as i16).collect();
    if !others.is_empty() {
        let dflt = max_by(&others, |x| g.c(x).d.lore);
        let u = decide(g, p, "move_to_location", &others, dflt, false, AskInfo { uid: Some(s), ..Default::default() }).unwrap();
        move_to_loc(g, u, loc)?;
    }
    Ok(())
}

// 13-126 Tigger
fn protective_charge(g: &mut Game, s: Uid, p: u8, c: &mut Ctx) -> Res {
    let Some(t) = prev(c) else { return Ok(()) };
    if !is_char(g, t) || g.c(s).used.has("once:tigger") {
        return Ok(());
    }
    let opts: Vec<Uid> =
        g.chars(p).into_iter().filter(|&u| g.c(u).exerted && ab::has_class(g, u, "Hunny")).collect();
    if let Some(x) = choose(g, p, opts, "ready_target", true)? {
        g.cm(s).used.add("once:tigger");
        ready(g, x);
        cant(g, x, "quest", None);
    }
    Ok(())
}

// 13-137 Prophetic Vision
fn prophetic_vision(g: &mut Game, _s: Uid, p: u8, _c: &mut Ctx) -> Res {
    {
        let Game { rng, players, .. } = &mut *g;
        rng.shuffle(&mut players[p as usize].deck);
            players[p as usize].known_bottom.clear();
            players[p as usize].known_top.clear();
    }
    let Some(top) = reveal_top(g, p) else { return Ok(()) };
    if g.c(top).d.ctype == CardType::Action {
        play_free(g, p, Some(top))?;
    } else {
        to_bottom(g, top)?;
        lose(g, Game::opp(p), 1);
        lore(g, p, 1);
    }
    Ok(())
}

// 13-139 Scream Canister
fn erratic_screams(g: &mut Game, _s: Uid, p: u8, _c: &mut Ctx) -> Res {
    for u in g.pl(p).inkwell.clone() {
        g.cm(u).exerted = true;
    }
    let t = choose_char(g, p, Side::Opp, |g, u| strength(g, u) <= 2 && !g.c(u).exerted, None, false, None, false)?;
    if let Some(t) = t {
        exert(g, t)?;
    }
    Ok(())
}

// 13-140 Bunch of Balloons
fn balloons(g: &mut Game, s: Uid, p: u8, _c: &mut Ctx) -> Res {
    let locs = locations(g, p);
    if !locs.is_empty() {
        let dflt = max_by(&locs, |x| g.c(x).d.lore);
        let l = decide(g, p, "which_location", &locs, dflt, false, AskInfo { uid: Some(s), ..Default::default() }).unwrap();
        g.cm(s).mods.push(Mod { key: "link", amount: l as i32, until: -9 });
    }
    Ok(())
}

fn linked(g: &Game, s: Uid, u: Uid) -> bool {
    g.c(s).mods.iter().any(|m| m.key == "link" && m.amount == u as i32)
}

// 13-142 Carl's House
fn moving_day(g: &mut Game, s: Uid, p: u8, _c: &mut Ctx) -> Res {
    let h: Vec<Uid> = g.chars(p).into_iter().filter(|&u| g.c(u).at == s as i16).collect();
    let locs: Vec<Uid> = locations(g, p).into_iter().filter(|&x| x != s).collect();
    if !h.is_empty() && !locs.is_empty() {
        let dflt = max_by(&locs, |x| g.c(x).d.lore);
        let l = decide(g, p, "which_location", &locs, dflt, false, AskInfo { uid: Some(s), ..Default::default() }).unwrap();
        move_to_loc(g, h[0], l)?;
        lore(g, p, 1);
    }
    Ok(())
}

// 13-146 Merlin
fn draw_bottom(g: &mut Game, _s: Uid, p: u8, _c: &mut Ctx) -> Res {
    if let Some(&u) = g.pl(p).deck.last() {
        g.move_to(u, Zone::Hand)?;
    }
    Ok(())
}

// 13-147 Quackerjack
fn evil_design(g: &mut Game, s: Uid, p: u8, _c: &mut Ctx) -> Res {
    let top: Vec<Uid> = g.pl(p).deck.iter().take(4).copied().collect();
    let mut n = 0;
    for u in top {
        g.move_to(u, Zone::Discard)?;
        if g.c(u).d.ctype == CardType::Item {
            n += 1;
        }
    }
    for _ in 0..n {
        let Some(t) = choose_any(g, p, Side::Opp, true)? else { break };
        damage(g, t, 1, Some(s))?;
    }
    Ok(())
}

// 13-157 Antonio Madrigal
fn healing_hands(g: &mut Game, _s: Uid, p: u8, _c: &mut Ctx) -> Res {
    let opts: Vec<Uid> = g.chars(p).into_iter().filter(|&u| g.c(u).damage != 0).collect();
    if let Some(t) = choose(g, p, opts, "heal", true)? {
        g.heal(t, 3)?;
        ink_top(g, p, true)?;
    }
    Ok(())
}

// 13-162 Charles Muntz
fn find_that_bird(g: &mut Game, s: Uid, p: u8, c: &mut Ctx) -> Res {
    let Some(top) = reveal_top(g, p) else { return Ok(()) };
    if is_char(g, top) && named(g.c(top).d, "Kevin") {
        g.move_to(top, Zone::Hand)?;
        lore(g, p, 3);
        Ok(())
    } else {
        scry1(g, s, p, c)
    }
}

// 13-170 Closet Door Portal
fn whos_there(g: &mut Game, s: Uid, p: u8, _c: &mut Ctx) -> Res {
    let top: Vec<Uid> = g.pl(p).deck.iter().take(3).copied().collect();
    let opts: Vec<Uid> = top
        .iter()
        .copied()
        .filter(|&u| {
            matches!(g.c(u).d.ctype, CardType::Character | CardType::Item | CardType::Location) && g.c(u).d.cost <= 6
        })
        .collect();
    let x = best_free(g, p, &opts, true);
    for &u in &top {
        if Some(u) != x {
            to_bottom(g, u)?;
        }
    }
    if x.is_some() {
        play_free(g, p, x)?;
    }
    if g.c(s).zone == Zone::Play {
        to_ink(g, s, true)?;
    }
    Ok(())
}

// 13-171 Hana's Inkcaster
fn rejuvenating(g: &mut Game, _s: Uid, p: u8, _c: &mut Ctx) -> Res {
    let opts: Vec<Uid> = g.chars(p).into_iter().filter(|&u| g.c(u).damage != 0).collect();
    if let Some(t) = choose(g, p, opts, "heal", false)? {
        g.heal(t, 2)?;
        if !g.c(t).under.is_empty() {
            until(g, t, "kw:resist", 1, p);
        }
    }
    Ok(())
}

// 13-176 Violet Parr
fn heroic_synergy(g: &mut Game, _s: Uid, p: u8, _c: &mut Ctx) -> Res {
    draw(g, p, 1)?;
    discard_own(g, p, 1, |_| true)?;
    Ok(())
}

// 13-179 Sprout
fn botanical_evil(g: &mut Game, s: Uid, p: u8, _c: &mut Ctx) -> Res {
    let fodder: Vec<Uid> = g
        .pl(p)
        .hand
        .iter()
        .copied()
        .filter(|&u| {
            let d = g.c(u).d;
            d.ctype == CardType::Location || (d.ctype == CardType::Character && d.has_class("Alien"))
        })
        .collect();
    if fodder.is_empty() || g.chars(Game::opp(p)).is_empty() {
        return Ok(());
    }
    let Some(t) = choose_any(g, p, Side::Opp, true)? else { return Ok(()) };
    let dflt = min_by(&fodder, |u| g.c(u).d.cost);
    let x = decide(g, p, "discard_cost", &fodder, dflt, false, AskInfo { uid: Some(s), ..Default::default() }).unwrap();
    g.move_to(x, Zone::Discard)?;
    damage(g, t, 2, Some(s))?;
    Ok(())
}

// 13-189 Flynn Rider - High-Climbing Rogue
fn we_can_work_this_out(g: &mut Game, s: Uid, p: u8, c: &mut Ctx) -> Res {
    if let Some(q) = c.player {
        if prev(c) == Some(s) && q != p {
            discard_own(g, q, 1, |_| true)?;
        }
    }
    Ok(())
}

// 13-196 Omnidroid
fn return_on_investment(g: &mut Game, s: Uid, _p: u8, c: &mut Ctx) -> Res {
    if !c.shifted {
        return Ok(());
    }
    let under = std::mem::take(&mut g.cm(s).under);
    for u in under {
        g.move_to(u, Zone::Hand)?;
    }
    Ok(())
}

// 13-203 Windstorm
fn windstorm(g: &mut Game, s: Uid, p: u8, _c: &mut Ctx) -> Res {
    let o = Game::opp(p);
    let cl = |g: &Game, u: Uid| matches!(g.c(u).d.ctype, CardType::Character | CardType::Location);
    for u in g.pl(o).play.clone() {
        if cl(g, u) {
            damage(g, u, 1, Some(s))?;
        }
    }
    g.state_check()?;
    for u in g.pl(o).play.clone() {
        if cl(g, u) && ab::has_evasive(g, u) {
            damage(g, u, 2, Some(s))?;
        }
    }
    Ok(())
}

// 13-207 Vine Entrance
fn root_of_power(g: &mut Game, s: Uid, p: u8, c: &mut Ctx) -> Res {
    let Some(u) = prev(c) else { return Ok(()) };
    if c.loc == Some(s) && ab::has_class(g, u, "Floodborn") && !g.c(s).used.has("root") {
        g.cm(s).used.add("root");
        if let Some(t) = choose_any(g, p, Side::Opp, true)? {
            damage(g, t, 1, Some(s))?;
        }
    }
    Ok(())
}

// 14-19 Aurora
fn melodic_refrain(g: &mut Game, _s: Uid, p: u8, _c: &mut Ctx) -> Res {
    if g.pl(p).played_types.get("song") != 0 {
        discard_to_hand(g, p, |d| d.song && d.cost <= 3)?;
    }
    Ok(())
}

// 14-27 Shed Your Weary Load
fn shed_load(g: &mut Game, _s: Uid, p: u8, _c: &mut Ctx) -> Res {
    let o = Game::opp(p);
    let v: Vec<Uid> = g.pl(o).hand.iter().copied().filter(|&x| !is_char(g, x)).collect();
    for u in v {
        g.move_to(u, Zone::Discard)?;
    }
    Ok(())
}

// 14-29 Remember Me
fn remember_me(g: &mut Game, _s: Uid, p: u8, _c: &mut Ctx) -> Res {
    g.turn_fx.push((p, "discard_play"));
    Ok(())
}

// 14-51 Mama Imelda
fn let_me_through(g: &mut Game, s: Uid, p: u8, _c: &mut Ctx) -> Res {
    let mut disc = g.pl(p).discard.clone();
    if disc.len() >= 3 {
        disc.sort_by_key(|&x| g.c(x).d.cost);
        for &u in disc.iter().take(3) {
            to_bottom(g, u)?;
        }
        Ok(())
    } else {
        banish(g, s)
    }
}

// 14-53 Goliath - Transformed Warrior
fn when_night_falls(g: &mut Game, s: Uid, p: u8, _c: &mut Ctx) -> Res {
    if let Some(t) = choose_any(g, p, Side::Opp, false)? {
        let n = g.c(s).damage.min(2);
        g.cm(s).damage -= n;
        g.put_damage(t, n);
    }
    Ok(())
}

// 14-55 Rapunzel - Outgoing Artist
fn picture_perfect(g: &mut Game, s: Uid, p: u8, _c: &mut Ctx) -> Res {
    let names = hand_char_names(g, p);
    if g.all_chars().iter().any(|&u| u != s && names.contains(&g.c(u).d.name)) {
        draw(g, p, 1)?;
    }
    Ok(())
}

// 14-63 Un Poco Loco
fn un_poco_loco(g: &mut Game, _s: Uid, p: u8, _c: &mut Ctx) -> Res {
    let mut mine = g.chars(p);
    mine.sort_by_key(|&u| (!g.c(u).exerted, g.c(u).d.cost));
    if mine.len() >= 2 && g.c(mine[0]).d.cost.min(g.c(mine[1]).d.cost) <= 3 {
        to_hand(g, mine[0])?;
        to_hand(g, mine[1])?;
    }
    Ok(())
}

// 14-66 Merlin's Wand
fn pairs(g: &Game, p: u8) -> bool {
    let names: Vec<&str> = g.pl(p).hand.iter().map(|&u| g.c(u).d.name).collect();
    names.iter().any(|n| names.iter().filter(|m| *m == n).count() >= 2)
}

// 14-81 Shere Khan
fn one_sided_deal(g: &mut Game, _s: Uid, p: u8, _c: &mut Ctx) -> Res {
    let o = Game::opp(p);
    if g.pl(o).hand.len() > 3 {
        discard_own(g, o, 1, |_| true)?;
        Ok(())
    } else {
        drop(g, p, 1)
    }
}

// 14-90 Belle - Exceptional Writer
fn city_tips(g: &mut Game, s: Uid, p: u8, c: &mut Ctx) -> Res {
    if prev(c) == Some(s) && my_turn(g, p) {
        g.plm(p).type_discounts.add("action", 2);
    }
    Ok(())
}

fn city_secrets(g: &mut Game, _s: Uid, p: u8, _c: &mut Ctx) -> Res {
    if my_turn(g, p) && g.pl(p).played_types.get("action") == 3 {
        lore(g, p, 3);
    }
    Ok(())
}

// 14-93 Honey Lemon
// 13-128 Sulley - Protective Monster
fn fearsome_glare(g: &mut Game, s: Uid, p: u8, _c: &mut Ctx) -> Res {
    let ink = g.pl(p).inkwell.clone();
    if ink.is_empty() || ink.iter().all(|&u| g.c(u).exerted) {
        return Ok(());
    }
    let info = AskInfo { uid: Some(s), effect: Some("exert_inkwell"), ..Default::default() };
    if decide_yes(g, p, "may_hoisted", false, info) {
        for u in ink {
            g.cm(u).exerted = true;
        }
        g.refresh_auras();
    }
    Ok(())
}

fn advanced_chemistry(g: &mut Game, s: Uid, p: u8, _c: &mut Ctx) -> Res {
    let its: Vec<Uid> = items(g, p).into_iter().filter(|&u| g.c(u).d.cost <= 2).collect();
    if !its.is_empty() {
        let dflt = min_by(&its, |u| g.c(u).d.cost);
        let Some(x) = decide(g, p, "item_cost", &its, dflt, true, AskInfo { uid: Some(s), ..Default::default() }) else { return Ok(()) };
        banish(g, x)?;
        draw(g, p, 1)?;
        drop(g, p, 1)?;
    }
    Ok(())
}

// 14-97 This Is Business
fn this_is_business(g: &mut Game, _s: Uid, p: u8, _c: &mut Ctx) -> Res {
    let o = Game::opp(p);
    if g.pl(o).hand.len() >= 3 {
        opp_reveals_discards(g, p, |_| true)?;
        drop(g, o, 2)
    } else {
        draw(g, p, 1)?;
        drop(g, p, 2)
    }
}

// 14-103 Heihei
fn aimless(g: &mut Game, s: Uid, p: u8, _c: &mut Ctx) -> Res {
    move_self(g, s, p, |_, _| true)?;
    lore(g, p, 1);
    Ok(())
}

// 14-106 Hector Rivera
fn big_hit(g: &mut Game, _s: Uid, p: u8, _c: &mut Ctx) -> Res {
    look_take(g, p, 3, |d| d.song, 1, true)?;
    Ok(())
}

fn big_hit_sing(g: &mut Game, s: Uid, p: u8, c: &mut Ctx) -> Res {
    if prev(c) == Some(s) && !g.c(s).used.has("once:bighit") {
        g.cm(s).used.add("once:bighit");
        big_hit(g, s, p, c)?;
    }
    Ok(())
}

// 14-125 Wasabi - Called into Battle
fn twin_blades(g: &mut Game, s: Uid, p: u8, c: &mut Ctx) -> Res {
    let Some(cc) = g.challenge_ctx else { return Ok(()) };
    if c.source != Some(s) || (cc.0 != s && cc.1 != s) || !my_turn(g, p) {
        return Ok(());
    }
    let Some(hit) = prev(c) else { return Ok(()) };
    if !is_char(g, hit) {
        return Ok(());
    }
    let n = strength(g, s);
    if let Some(t) = choose_char(g, p, Side::Opp, move |_, u| u != hit, None, false, None, false)? {
        damage(g, t, n, None)?;
        return Ok(());
    }
    // "another chosen character" is not optional: with no opposing character to choose, one of ours takes it
    // (Wasabi included). By default the least valuable one that survives, else the least valuable.
    let mine: Vec<Uid> = g.chars(p).into_iter().filter(|&u| u != hit).collect();
    if mine.is_empty() {
        return Ok(());
    }
    let lives: Vec<Uid> =
        mine.iter().copied().filter(|&u| n - ab::resist(g, u) < ab::willpower(g, u) - g.c(u).damage).collect();
    let dflt = min_by(if lives.is_empty() { &mine } else { &lives }, |u| char_val(g, u)).unwrap();
    let t = g.prefer(p, "twin_blades_own", &mine, dflt);
    damage(g, t, n, None)?;
    Ok(())
}

// 14-126 Lady Tremaine - Scornful Snob
fn harsh_critique(g: &mut Game, _s: Uid, _p: u8, c: &mut Ctx) -> Res {
    if let Some(u) = c.played {
        if g.c(u).zone == Zone::Play && is_char(g, u) && g.c(u).d.singer.is_some() {
            g.put_damage(u, 1);
        }
    }
    Ok(())
}

// 14-131 Though I Have to Say Goodbye
fn goodbye(g: &mut Game, _s: Uid, p: u8, _c: &mut Ctx) -> Res {
    let top: Vec<Uid> = g.pl(p).deck.iter().take(3).copied().collect();
    for u in top {
        g.move_to(u, Zone::Discard)?;
    }
    if let Some(t) = choose_any(g, p, Side::Own, false)? {
        let n = g.pl(p).discard.iter().filter(|&&u| g.c(u).d.song).count() as i32;
        tmp(g, t, "str", n);
    }
    Ok(())
}

// 14-134 Jukebox
fn on_repeat(g: &mut Game, s: Uid, p: u8, c: &mut Ctx) -> Res {
    let Some(u) = c.played else { return Ok(()) };
    if g.c(s).used.has("once:jukebox") {
        return Ok(());
    }
    let nm = g.c(u).d.full_name();
    if !g.pl(p).discard.iter().any(|&x| x != u && g.c(x).d.full_name() == nm) {
        return Ok(());
    }
    let opts: Vec<Uid> = g.chars(p).into_iter().filter(|&x| g.c(x).exerted).collect();
    if let Some(t) = choose(g, p, opts, "ready_target", true)? {
        g.cm(s).used.add("once:jukebox");
        ready(g, t);
        cant(g, t, "quest", None);
    }
    Ok(())
}

// 14-139 Wasabi - Future Thinker
fn safety_first(g: &mut Game, s: Uid, p: u8, _c: &mut Ctx) -> Res {
    if g.drop_used != 0 {
        for u in g.chars(p) {
            if u != s {
                until(g, u, "kw:resist", 1, p);
                until(g, u, "kw:ward", 1, p);
            }
        }
    }
    Ok(())
}

// 14-152 Thomas O'Malley
fn lucky_break(g: &mut Game, _s: Uid, p: u8, _c: &mut Ctx) -> Res {
    let tops: Vec<(u8, Uid)> =
        [p, Game::opp(p)].iter().filter_map(|&q| reveal_top(g, q).map(|u| (q, u))).collect();
    if tops.is_empty() {
        return Ok(());
    }
    let hi = tops.iter().map(|&(_, u)| g.c(u).d.cost).max().unwrap();
    for (_, u) in tops {
        if g.c(u).d.cost == hi {
            g.move_to(u, Zone::Hand)?;
        } else {
            to_bottom(g, u)?;
        }
    }
    Ok(())
}

// 14-153 Duchess
fn upper_crust(g: &Game, s: Uid, u: Uid) -> i32 {
    if u != s {
        return 0;
    }
    let p = g.c(s).owner;
    let mine = g.chars(p).iter().map(|&x| g.c(x).d.cost).max().unwrap_or(-1);
    let theirs = g.chars(1 - p).iter().map(|&x| g.c(x).d.cost).max().unwrap_or(-1);
    (mine >= theirs && mine >= 0) as i32
}

// 14-155 Minnie Mouse - Urban Visionary
fn all_by_design(g: &mut Game, s: Uid, p: u8, _c: &mut Ctx) -> Res {
    if !g.c(s).exerted || !g.pl(p).hand.is_empty() || g.pl(p).inkwell.len() < 8 {
        return Ok(());
    }
    let ink = g.pl(p).inkwell.clone();
    let dflt = max_by(&ink, |u| g.c(u).d.cost);
    let x = decide(g, p, "look_take", &ink, dflt, false, AskInfo { uid: Some(s), ..Default::default() }).unwrap();
    g.move_to(x, Zone::Hand)?;
    for u in g.pl(p).inkwell.clone() {
        g.cm(u).exerted = true;
    }
    Ok(())
}

// 14-156 Ariel - Collector of Oddities
fn one_of_a_kind(g: &mut Game, _s: Uid, p: u8, c: &mut Ctx) -> Res {
    if let Some(u) = c.played {
        if g.c(u).d.ctype == CardType::Item && unique_item(g, p, u) {
            draw(g, p, 1)?;
        }
    }
    Ok(())
}

// 14-157 Cinderella - Unintentional Icon
fn bespoke_design(g: &mut Game, _s: Uid, p: u8, _c: &mut Ctx) -> Res {
    let mut top: Vec<Uid> = g.pl(p).deck.iter().take(2).copied().collect();
    if top.len() < 2 {
        return Ok(());
    }
    sort_by_f(&mut top, |u| -card_value_in_hand(g, u));
    let (keep, ink) = (top[0], top[1]);
    to_ink(g, ink, true)?;
    if g.c(keep).d.cost > g.pl(p).inkwell.len() as i32 + 2 {
        to_bottom(g, keep)?;
    }
    Ok(())
}

// 14-158 Baymax - Amped Up
fn baymax_pay(g: &mut Game, _s: Uid, p: u8, c: &mut Ctx) -> Res {
    if c.shifted && g.pl(p).ink_drops >= 2 {
        g.plm(p).ink_drops -= 2;
    }
    Ok(())
}

// 14-160 Clarabelle
fn improve_the_view(g: &mut Game, _s: Uid, p: u8, _c: &mut Ctx) -> Res {
    let opts = items(g, Game::opp(p));
    if let Some(t) = choose(g, p, opts, "banish_target", true)? {
        let q = g.c(t).owner;
        banish(g, t)?;
        ink_top(g, q, true)?;
    }
    Ok(())
}

// 14-163 Everything Else Is Obsolete
fn obsolete(g: &mut Game, _s: Uid, p: u8, _c: &mut Ctx) -> Res {
    let mut top: Vec<Uid> = g.pl(p).deck.iter().take(3).copied().collect();
    sort_by_f(&mut top, |u| -card_value_in_hand(g, u));
    if top.is_empty() {
        return Ok(());
    }
    to_ink(g, *top.last().unwrap(), true)?;
    if top.len() == 3 {
        to_bottom(g, top[1])?;
    }
    Ok(())
}

// 14-164 Intense Research
fn intense_research(g: &mut Game, _s: Uid, p: u8, _c: &mut Ctx) -> Res {
    let n = if g.drop_used != 0 { 5 } else { 2 };
    look_take(g, p, n, |_| true, 1, false)?;
    Ok(())
}

// 14-168 Spyglass Hat
fn hat_couture(g: &mut Game, s: Uid, p: u8, c: &mut Ctx) -> Res {
    let u = c.played.unwrap_or(s);
    if g.c(u).d.ctype != CardType::Item || !unique_item(g, p, u) {
        return Ok(());
    }
    let hand = g.pl(p).hand.clone();
    if !hand.is_empty() {
        if let Some(x) = g.ask_card(p, "ink_from_hand", &hand, true) {
            to_ink(g, x, true)?;
        }
    }
    Ok(())
}

// 14-169 Upgraded Chem Purse
fn pockets_pay(g: &mut Game, s: Uid) -> Res<i32> {
    let p = g.c(s).owner;
    let its: Vec<Uid> = items(g, p).into_iter().filter(|&u| u != s).collect();
    let dflt = min_by(&its, |u| g.c(u).d.cost).expect("min() of an empty list");
    let x = decide(g, p, "item_cost", &its, Some(dflt), false, AskInfo { uid: Some(s), ..Default::default() }).unwrap();
    banish(g, x)?;
    Ok(0)
}

// 14-196 Tiana - Party Hostess
fn ideal_venue(g: &mut Game, s: Uid, p: u8, _c: &mut Ctx) -> Res {
    draw(g, p, 2)?;
    let locs: Vec<Uid> =
        g.pl(p).hand.iter().copied().filter(|&u| g.c(u).d.ctype == CardType::Location).collect();
    if !locs.is_empty() {
        let dflt = max_by(&locs, |u| g.c(u).d.cost);
        let x = decide(g, p, "play_free", &locs, dflt, false, AskInfo { uid: Some(s), ..Default::default() }).unwrap();
        g.move_to(x, Zone::Discard)?;
        play_free(g, p, Some(x))?;
    } else {
        discard_own(g, p, 1, |_| true)?;
    }
    Ok(())
}

// 14-200 People Gonna Come Here
fn people_gonna_come(g: &mut Game, _s: Uid, p: u8, _c: &mut Ctx) -> Res {
    let mut pool = g.pl(p).hand.clone();
    pool.extend(g.pl(p).discard.iter().copied());
    let opts: Vec<Uid> = pool.into_iter().filter(|&u| g.c(u).d.ctype == CardType::Location).collect();
    let Some(x) = best_free(g, p, &opts, false) else { return Ok(()) };
    play_free(g, p, Some(x))?;
    if g.c(x).zone == Zone::Play {
        for u in g.singers.clone() {
            if g.c(u).zone == Zone::Play {
                move_to_loc(g, u, x)?;
            }
        }
    }
    Ok(())
}

// 14-201 Hyperia City Express
fn easy_commute(g: &mut Game, s: Uid, p: u8, _c: &mut Ctx) -> Res {
    let loc = best_location(g, p);
    let lat = loc.map(|l| l as i16);
    let opts: Vec<Uid> = g.chars(p).into_iter().filter(|&u| Some(g.c(u).at) != lat).collect();
    if let Some(loc) = loc {
        if !opts.is_empty() {
            let dflt = max_by(&opts, |u| (!g.c(u).exerted, g.c(u).d.lore));
            let u = decide(g, p, "move_to_location", &opts, dflt, false, AskInfo { uid: Some(s), ..Default::default() }).unwrap();
            move_to_loc(g, u, loc)?;
        }
    }
    Ok(())
}

fn hyperia(g: &Game, u: Uid) -> bool {
    g.c(u).d.name.contains("Hyperia City")
}

fn choose_then(
    g: &mut Game,
    p: u8,
    side: Side,
    kind: Option<&'static str>,
    may: bool,
    f: impl FnOnce(&mut Game, Uid) -> Res,
) -> Res {
    if let Some(t) = choose_char(g, p, side, |_, _| true, kind, may, None, false)? {
        f(g, t)?;
    }
    Ok(())
}

fn same_loc_as_self(g: &Game, s: Uid, u: Uid) -> i32 {
    match at(g, s) {
        Some(a) => (g.c(u).at == a as i16) as i32,
        None => 0,
    }
}

fn more_ink(g: &Game, s: Uid) -> bool {
    let o = g.c(s).owner;
    g.pl(o).inkwell.len() > g.pl(1 - o).inkwell.len()
}

fn singers_besides(g: &Game, s: Uid) -> usize {
    g.chars(g.c(s).owner).iter().filter(|&&x| x != s && g.c(x).d.singer.is_some()).count()
}

fn banish_opp_item(g: &mut Game, p: u8) -> Res {
    let opts = items(g, Game::opp(p));
    if let Some(t) = choose(g, p, opts, "banish_target", true)? {
        banish(g, t)?;
    }
    Ok(())
}

fn ok() -> Res {
    Ok(())
}

pub static FNS: &[Entry] = &[
    ("custom_cards5._scry1", Effect(scry1)),
    ("custom_cards5._back_to_nest", Effect(back_to_nest)),
    ("custom_cards5._clever_trick", Effect(clever_trick)),
    ("custom_cards5._mummys_back", Effect(mummys_back)),
    ("custom_cards5._fresh_start", Effect(fresh_start)),
    ("custom_cards5._vine_pod_can", Can(vine_pod_can)),
    ("custom_cards5._regenerate", Effect(regenerate)),
    ("custom_cards5._follow_me", Effect(follow_me)),
    ("custom_cards5._moving_partner", Effect(moving_partner)),
    ("custom_cards5._protective_charge", Effect(protective_charge)),
    ("custom_cards5._prophetic_vision", Effect(prophetic_vision)),
    ("custom_cards5._erratic_screams", Effect(erratic_screams)),
    ("custom_cards5._balloons", Effect(balloons)),
    ("custom_cards5._moving_day", Effect(moving_day)),
    ("custom_cards5._draw_bottom", Effect(draw_bottom)),
    ("custom_cards5._evil_design", Effect(evil_design)),
    ("custom_cards5._healing_hands", Effect(healing_hands)),
    ("custom_cards5._find_that_bird", Effect(find_that_bird)),
    ("custom_cards5._whos_there", Effect(whos_there)),
    ("custom_cards5._rejuvenating", Effect(rejuvenating)),
    ("custom_cards5._heroic_synergy", Effect(heroic_synergy)),
    ("custom_cards5._botanical_evil", Effect(botanical_evil)),
    ("custom_cards5._we_can_work_this_out", Effect(we_can_work_this_out)),
    ("custom_cards5._return_on_investment", Effect(return_on_investment)),
    ("custom_cards5._windstorm", Effect(windstorm)),
    ("custom_cards5._root_of_power", Effect(root_of_power)),
    ("custom_cards5._melodic_refrain", Effect(melodic_refrain)),
    ("custom_cards5._shed_load", Effect(shed_load)),
    ("custom_cards5._remember_me", Effect(remember_me)),
    ("custom_cards5._let_me_through", Effect(let_me_through)),
    ("custom_cards5._when_night_falls", Effect(when_night_falls)),
    ("custom_cards5._picture_perfect", Effect(picture_perfect)),
    ("custom_cards5._un_poco_loco", Effect(un_poco_loco)),
    ("custom_cards5._one_sided_deal", Effect(one_sided_deal)),
    ("custom_cards5._city_tips", Effect(city_tips)),
    ("custom_cards5._city_secrets", Effect(city_secrets)),
    ("custom_cards5._advanced_chemistry", Effect(advanced_chemistry)),
    ("custom_cards5._this_is_business", Effect(this_is_business)),
    ("custom_cards5._aimless", Effect(aimless)),
    ("custom_cards5._big_hit", Effect(big_hit)),
    ("custom_cards5._big_hit_sing", Effect(big_hit_sing)),
    ("custom_cards5._twin_blades", Effect(twin_blades)),
    ("custom_cards5._harsh_critique", Effect(harsh_critique)),
    ("custom_cards5._goodbye", Effect(goodbye)),
    ("custom_cards5._on_repeat", Effect(on_repeat)),
    ("custom_cards5._safety_first", Effect(safety_first)),
    ("custom_cards5._lucky_break", Effect(lucky_break)),
    ("custom_cards5._upper_crust", Stat(upper_crust)),
    ("custom_cards5._all_by_design", Effect(all_by_design)),
    ("custom_cards5._one_of_a_kind", Effect(one_of_a_kind)),
    ("custom_cards5._bespoke_design", Effect(bespoke_design)),
    ("custom_cards5._baymax_pay", Effect(baymax_pay)),
    ("custom_cards5._improve_the_view", Effect(improve_the_view)),
    ("custom_cards5._obsolete", Effect(obsolete)),
    ("custom_cards5._intense_research", Effect(intense_research)),
    ("custom_cards5._hat_couture", Effect(hat_couture)),
    ("custom_cards5._pockets_pay", Pay(pockets_pay)),
    ("custom_cards5._ideal_venue", Effect(ideal_venue)),
    ("custom_cards5._people_gonna_come", Effect(people_gonna_come)),
    ("custom_cards5._easy_commute", Effect(easy_commute)),
    // lambdas
    (
        "14-172:ev:moved0.effects.0.1",
        Effect(|g, s, p, c| {
            if prev(c) == Some(s) && c.loc.is_some() && !g.c(s).used.has("once:arcane") {
                g.cm(s).used.add("once:arcane");
                drop(g, p, 1)?;
            }
            ok()
        }),
    ),
    (
        "13-78:s.0.2",
        Stat(|g, s, u| {
            let o = g.c(s).owner;
            (u != s && g.c(s).exerted && g.active != o && g.c(u).owner == o && ab::has_class(g, u, "Hunny")) as i32
        }),
    ),
    ("13-79:s.0.2", Stat(|g, s, u| (g.c(u).owner == g.c(s).owner && is_char(g, u) && at(g, u).is_some()) as i32)),
    (
        "13-79:your_quests0.effects.0.1",
        Effect(|g, _s, p, c| {
            if strength(g, prev(c).expect("prev")) >= 4 {
                lore(g, p, 1);
            }
            ok()
        }),
    ),
    ("13-82:quest0.effects.0.1", Effect(|g, s, p, _c| move_pair(g, s, p, None))),
    (
        "13-95:act0.effects.0.1",
        Effect(|g, s, p, _c| {
            until(g, s, "lore", 1, p);
            until(g, s, "kw:evasive", 1, p);
            ok()
        }),
    ),
    ("13-98:s.0.2", Stat(same_loc_as_self)),
    ("13-98:s.1.2", Stat(same_loc_as_self)),
    (
        "13-102:action0.effects.0.1",
        Effect(|g, s, p, _c| {
            choose_then(g, p, Side::Opp, Some("damage"), false, |g, t| g.deal_damage(t, 2, Some(s), true).map(|_| ()))
        }),
    ),
    (
        "13-106:act0.effects.0.1",
        Effect(|g, _s, p, _c| {
            reveal_take(g, p, |d| d.ctype != CardType::Character || named(d, "Kevin")).map(|_| ())
        }),
    ),
    (
        "13-113:quest0.effects.0.1",
        Effect(|g, s, p, _c| {
            if let Some(a) = at(g, s) {
                let n = ab::lore_value(g, a);
                draw(g, p, n.max(0) as usize)?;
            }
            ok()
        }),
    ),
    ("13-116:quest0.effects.0.1", Effect(|g, s, p, _c| move_self(g, s, p, |_, _| true))),
    (
        "13-120:challenges0.effects.0.1",
        Effect(|g, _s, p, c| {
            if matches!(prev(c), Some(u) if is_char(g, u)) {
                lore(g, p, 2);
                lose(g, Game::opp(p), 2);
            }
            ok()
        }),
    ),
    (
        "13-125:ev:sing0.effects.0.1",
        Effect(|g, s, p, c| {
            if prev(c) == Some(s) && !g.c(s).used.has("once:karaoke") {
                g.cm(s).used.add("once:karaoke");
                lore(g, p, 3);
            }
            ok()
        }),
    ),
    (
        "13-127:challenges0.effects.0.1",
        Effect(|g, _s, _p, c| {
            if let Some(u) = prev(c) {
                if is_char(g, u) && strength(g, u) <= 3 {
                    banish(g, u)?;
                }
            }
            ok()
        }),
    ),
    ("custom_cards5._fearsome_glare", Effect(fearsome_glare)),
    (
        "13-132:quest0.effects.0.1",
        Effect(|g, _s, p, _c| {
            for u in g.pl(p).inkwell.clone() {
                g.cm(u).exerted = false;
            }
            ok()
        }),
    ),
    ("13-133:quest0.effects.0.1", Effect(|g, s, p, _c| draw(g, p, g.c(s).under.len()))),
    ("13-133:challenges0.effects.0.1", Effect(|g, s, p, _c| draw(g, p, g.c(s).under.len()))),
    ("13-140:s.0.2", Stat(|g, s, u| linked(g, s, u) as i32)),
    (
        "13-142:act0.cost.can",
        Can(|g, u| {
            let o = g.c(u).owner;
            g.chars(o).iter().any(|&x| g.c(x).at == u as i16) && locations(g, o).len() >= 2
        }),
    ),
    (
        "13-146:banished0.effects.0.1",
        Effect(|g, s, _p, _c| {
            if g.c(s).zone == Zone::Discard {
                to_bottom(g, s)?;
            }
            ok()
        }),
    ),
    (
        "13-158:ev:banished0.effects.0.1",
        Effect(|g, _s, p, c| {
            if floodborn_banished(g, p, c) {
                ink_top(g, p, true)?;
            }
            ok()
        }),
    ),
    ("13-163:s.0.2", Stat(|g, s, u| if u == s && more_ink(g, s) { 2 } else { 0 })),
    ("13-163:s.1.2", Stat(|g, s, u| (u == s && more_ink(g, s)) as i32)),
    (
        "13-166:action0.effects.0.1",
        Effect(|g, _s, p, _c| {
            for q in [p, Game::opp(p)] {
                for _ in 0..2 {
                    ink_top(g, q, true)?;
                }
            }
            ok()
        }),
    ),
    ("13-171:act0.cost.can", Can(|g, u| g.chars(g.c(u).owner).iter().any(|&x| g.c(x).damage != 0))),
    (
        "13-172:act0.effects.0.1",
        Effect(|g, _s, p, _c| {
            ink_top(g, p, true)?;
            ink_top(g, Game::opp(p), true)
        }),
    ),
    (
        "13-174:act0.effects.0.1",
        Effect(|g, _s, p, _c| reveal_take(g, p, |d| d.has_class("Hunny") || d.name.contains("Hunny")).map(|_| ())),
    ),
    ("13-192:play0.effects.0.1", Effect(|g, _s, p, _c| banish_opp_item(g, p))),
    ("13-192:you_play0.effects.0.1", Effect(|g, _s, p, _c| banish_opp_item(g, p))),
    (
        "13-194:ev:banished0.effects.0.1",
        Effect(|g, _s, p, c| {
            if g.active != p && floodborn_banished(g, p, c) {
                draw(g, p, 1)?;
            }
            ok()
        }),
    ),
    (
        "13-195:s.0.2",
        Stat(|g, s, u| if u == s && g.pl(g.c(s).owner).hand_discarded_turn != 0 { 2 } else { 0 }),
    ),
    ("13-195:f.challenge_ready.1", Cond(|g, s, _c| g.pl(g.c(s).owner).hand_discarded_turn > 0)),
    (
        "13-197:ev:banished0.effects.0.1",
        Effect(|g, s, p, c| {
            if g.active != p && floodborn_banished(g, p, c) {
                for u in g.chars(Game::opp(p)) {
                    damage(g, u, 1, Some(s))?;
                }
            }
            ok()
        }),
    ),
    (
        "13-199:action0.effects.0.1",
        Effect(|g, _s, p, _c| {
            for u in g.pl(p).play.clone() {
                if matches!(g.c(u).d.ctype, CardType::Character | CardType::Location) {
                    until(g, u, "kw:resist", 1, p);
                }
            }
            ok()
        }),
    ),
    (
        "13-200:action0.effects.0.1",
        Effect(|g, s, p, _c| {
            choose_then(g, p, Side::Opp, Some("damage"), false, |g, t| damage(g, t, 2, Some(s)).map(|_| ()))
        }),
    ),
    (
        "13-202:action0.effects.0.1",
        Effect(|g, _s, p, _c| {
            for u in g.chars(p) {
                if ab::has_class(g, u, "Floodborn") {
                    tmp(g, u, "kw:resist", 2);
                    g.cm(u).tmp.set("challenge_ready", 1);
                }
            }
            ok()
        }),
    ),
    (
        "13-204:act0.effects.0.1",
        Effect(|g, _s, p, _c| {
            choose_then(g, p, Side::Own, None, false, |g, t| {
                until(g, t, "kw:resist", 1, p);
                ok()
            })
        }),
    ),
    ("13-204:act0.cost.can", Can(|g, u| g.pl(g.c(u).owner).hand_discarded_turn > 0)),
    ("13-206:act0.effects.0.1", Effect(|g, _s, p, _c| draw(g, p, 1))),
    ("13-206:act0.cost.can", Can(|g, _u| fx(g, 0, "ch_banished") || fx(g, 1, "ch_banished"))),
    ("14-3:s.0.2", Stat(|g, s, u| (u == s && singers_besides(g, s) > 0) as i32)),
    (
        "14-10:ev:sing0.effects.0.1",
        Effect(|g, s, p, c| {
            if prev(c) == Some(s) {
                lore(g, p, 1);
            }
            ok()
        }),
    ),
    (
        "14-11:quest0.effects.0.1",
        Effect(|g, _s, p, _c| {
            choose_then(g, p, Side::Opp, None, true, |g, t| {
                until(g, t, "must_quest", 1, p);
                ok()
            })
        }),
    ),
    (
        "14-17:you_play0.effects.0.1",
        Effect(|g, s, p, _c| {
            if !g.c(s).used.has("once:backup") {
                g.cm(s).used.add("once:backup");
                discard_to_hand(g, p, |d| d.ctype == CardType::Character && d.singer.is_some())?;
            }
            ok()
        }),
    ),
    ("14-17:s.0.2", Stat(|g, s, u| if u == s { singers_besides(g, s) as i32 } else { 0 })),
    (
        "14-20:act0.effects.0.1",
        Effect(|g, _s, p, _c| {
            let top: Vec<Uid> = g.pl(p).deck.iter().take(2).copied().collect();
            for u in top {
                if is_char(g, u) {
                    g.move_to(u, Zone::Hand)?;
                } else {
                    to_bottom(g, u)?;
                }
            }
            ok()
        }),
    ),
    ("14-21:s.0.2", Stat(|g, s, u| (u == s && song_in_discard(g, g.c(s).owner)) as i32)),
    (
        "14-21:s.1.2",
        Stat(|g, s, u| if u == s && song_in_discard(g, g.c(s).owner) { (3 - g.c(s).d.cost).max(0) } else { 0 }),
    ),
    (
        "14-28:action0.effects.0.1",
        Effect(|g, _s, p, _c| {
            look_take(g, p, 9, |d| d.ctype == CardType::Character && d.singer.is_some(), 3, false).map(|_| ())
        }),
    ),
    (
        "14-30:action0.effects.0.1",
        Effect(|g, _s, p, _c| {
            for _ in 0..2 {
                discard_to_hand(g, p, |d| d.ctype == CardType::Character && d.cost <= 2)?;
            }
            ok()
        }),
    ),
    (
        "14-31:act0.effects.0.1",
        Effect(|g, _s, p, _c| {
            choose_then(g, p, Side::Own, None, false, |g, t| {
                tmp(g, t, "sing", 2);
                ok()
            })
        }),
    ),
    (
        "14-33:act0.effects.0.1",
        Effect(|g, _s, p, _c| {
            choose_then(g, p, Side::Opp, None, false, |g, t| {
                until(g, t, "str", -1, p);
                until(g, t, "cant_sing", 1, p);
                ok()
            })
        }),
    ),
    (
        "14-34:ev:moved0.effects.0.1",
        Effect(|g, s, p, c| {
            if moved_here(g, s, c, "once:welcome") {
                for q in [p, Game::opp(p)] {
                    drop(g, q, 1)?;
                    lore(g, q, 1);
                }
            }
            ok()
        }),
    ),
    (
        "14-44:ev:mill0.effects.0.1",
        Effect(|g, s, p, c| {
            if c.player == Some(p) && !g.c(s).used.has("coco") {
                g.cm(s).used.add("coco");
                tmp(g, s, "lore", 1);
            }
            ok()
        }),
    ),
    ("14-53:act0.cost.can", Can(|g, u| g.c(u).damage > 0 && !g.chars(1 - g.c(u).owner).is_empty())),
    (
        "14-59:play0.effects.0.1",
        Effect(|g, _s, p, _c| {
            if g.drop_used != 0 {
                draw(g, p, 2)?;
            }
            ok()
        }),
    ),
    (
        "14-59:ev:drop_removed0.effects.0.1",
        Effect(|g, s, p, c| {
            if c.player == Some(p) && my_turn(g, p) && !g.c(s).used.has("once:bauble") {
                g.cm(s).used.add("once:bauble");
                draw(g, p, 1)?;
            }
            ok()
        }),
    ),
    (
        "14-66:act0.effects.0.1",
        Effect(|g, _s, p, _c| {
            g.plm(p).discounts.push(1);
            ok()
        }),
    ),
    ("14-66:act0.cost.can", Can(|g, u| pairs(g, g.c(u).owner))),
    ("14-67:act0.effects.0.1", Effect(|g, _s, p, _c| drop(g, p, 1))),
    ("14-67:act0.cost.can", Can(|g, _u| g.pl(0).quested_turn + g.pl(1).quested_turn > 0)),
    (
        "14-68:ev:moved0.effects.0.1",
        Effect(|g, s, p, c| {
            if moved_here(g, s, c, "once:shop") {
                draw(g, p, 1)?;
                lore(g, p, 1);
            }
            ok()
        }),
    ),
    (
        "14-71:play0.effects.0.1",
        Effect(|g, s, p, _c| {
            if may_pay(g, p, s, 1)? {
                choose_then(g, p, Side::Own, None, false, |g, t| {
                    until(g, t, "kw:evasive", 1, p);
                    ok()
                })?;
            }
            ok()
        }),
    ),
    (
        "14-75:play0.effects.0.1",
        Effect(|g, _s, p, _c| {
            reveal_take(g, p, |d| {
                d.ctype == CardType::Action || (d.ctype == CardType::Item && named(d, "Belle's City Guide"))
            })
            .map(|_| ())
        }),
    ),
    ("14-84:act0.effects.0.1", Effect(|g, _s, p, _c| drop(g, p, 1))),
    (
        "14-84:act0.cost.other_exert",
        Users(|g, _s, u| g.c(u).d.ctype == CardType::Item && named(g.c(u).d, "Leaning Tower of Cheese-a")),
    ),
    ("14-86:play0.effects.0.1", Effect(|g, _s, p, _c| drop(g, p, 1))),
    ("14-86:you_play0.effects.0.1", Effect(|g, _s, p, _c| drop(g, p, 1))),
    ("14-92:s.0.2", Stat(|g, s, u| if u == s && g.active != g.c(s).owner { 2 } else { 0 })),
    (
        "14-94:action0.effects.0.1",
        Effect(|g, s, p, _c| {
            choose_then(g, p, Side::Opp, Some("damage"), false, |g, t| {
                let n = if g.c(t).damage != 0 { 5 } else { 3 };
                damage(g, t, n, Some(s)).map(|_| ())
            })
        }),
    ),
    (
        "14-98:action0.effects.0.1",
        Effect(|g, _s, p, _c| {
            choose_then(g, p, Side::Opp, None, false, |g, t| {
                until(g, t, "kw:reckless", 1, p);
                ok()
            })
        }),
    ),
    (
        "14-100:act0.effects.0.1",
        Effect(|g, _s, p, _c| {
            lore(g, p, 1);
            ok()
        }),
    ),
    ("14-100:act0.cost.can", Can(|g, u| g.pl(g.c(u).owner).played_types.get("action") > 0)),
    (
        "14-101:s.0.2",
        Stat(|g, s, u| {
            let o = g.c(s).owner;
            (g.c(u).owner == o
                && g.c(u).d.ctype == CardType::Item
                && items(g, o).iter().filter(|&&x| named(g.c(x).d, "Leaning Tower of Cheese-a")).count() >= 4)
                as i32
        }),
    ),
    ("14-103:act0.cost.can", Can(|g, u| at(g, u).is_some() && locations(g, g.c(u).owner).len() >= 2)),
    (
        "14-104:play0.effects.0.1",
        Effect(|g, _s, p, _c| {
            reveal_take(g, p, |d| d.song || (d.ctype == CardType::Character && d.singer.is_some())).map(|_| ())
        }),
    ),
    (
        "14-107:act0.effects.0.1",
        Effect(|g, _s, p, _c| {
            g.turn_fx.push((p, "ch_drop"));
            ok()
        }),
    ),
    ("14-118:s.0.2", Stat(|g, s, u| (u == s && song_in_discard(g, 1 - g.c(s).owner)) as i32)),
    ("14-121:s.0.2", Stat(|g, s, u| (u == s && song_in_discard(g, g.c(s).owner)) as i32)),
    ("14-121:s.1.2", Stat(|g, s, u| (u == s && song_in_discard(g, g.c(s).owner)) as i32)),
    ("14-124:play0.effects.0.1", Effect(|g, s, p, _c| move_pair(g, s, p, Some(("lore", 1))))),
    (
        "14-127:play0.effects.0.1",
        Effect(|g, _s, p, _c| {
            choose_then(g, p, Side::Own, None, false, |g, t| {
                tmp(g, t, "str", 2);
                tmp(g, t, "ch_draw", 1);
                ok()
            })
        }),
    ),
    (
        "14-156:s.0.2",
        Stat(|g, s, u| {
            if u != s {
                return 0;
            }
            let mut names: Vec<&str> = vec![];
            for x in items(g, g.c(s).owner) {
                let n = g.c(x).d.name;
                if !names.contains(&n) {
                    names.push(n);
                }
            }
            names.len() as i32
        }),
    ),
    ("14-158:s.0.1", ShiftFn(|g, u, base| if g.pl(g.c(u).owner).ink_drops >= 2 { Some(0) } else { base })),
    (
        "14-169:act0.effects.0.1",
        Effect(|g, _s, p, _c| look_take(g, p, 4, |d| d.ctype == CardType::Item, 1, false).map(|_| ())),
    ),
    ("14-169:act0.cost.can", Can(|g, u| items(g, g.c(u).owner).iter().any(|&x| x != u))),
    (
        "14-170:here_quests0.effects.0.1",
        Effect(|g, s, p, c| {
            if ab::has_class(g, prev(c).expect("prev"), "Super") && !g.c(s).used.has("once:break") {
                g.cm(s).used.add("once:break");
                discard_to_hand(g, p, |d| d.ctype == CardType::Item)?;
            }
            ok()
        }),
    ),
    ("14-171:s.0.2", AFlag(|_g, _s, _u, _c| true)),
    ("14-172:play0.effects.0.1", Effect(|g, s, p, _c| move_self(g, s, p, |_, _| true))),
    ("14-183:quest0.effects.0.1", Effect(|g, s, p, _c| move_self(g, s, p, hyperia))),
    (
        "14-187:quest0.effects.0.1",
        Effect(|g, _s, p, _c| {
            if fx(g, Game::opp(p), "damaged") {
                drop(g, p, 1)?;
            }
            ok()
        }),
    ),
    ("14-188:f.cant_quest.1", Cond(|g, s, _c| !fx(g, g.c(s).owner, "got_drop"))),
    ("14-188:f.cant_challenge.1", Cond(|g, s, _c| !fx(g, g.c(s).owner, "got_drop"))),
    (
        "14-193:banishes0.effects.0.1",
        Effect(|g, _s, p, _c| {
            if my_turn(g, p) {
                draw(g, p, 1)?;
                drop(g, p, 1)?;
            }
            ok()
        }),
    ),
    (
        "14-195:play0.effects.0.1",
        Effect(|g, _s, p, _c| {
            choose_then(g, p, Side::Own, None, false, |g, t| {
                g.cm(t).tmp.set("challenge_ready", 1);
                ok()
            })
        }),
    ),
    (
        "14-197:action0.effects.0.1",
        Effect(|g, s, p, _c| {
            choose_then(g, p, Side::Opp, Some("damage"), false, |g, t| {
                let n = if g.drop_used != 0 { 5 } else { 2 };
                damage(g, t, n, Some(s)).map(|_| ())
            })
        }),
    ),
    ("14-201:act0.cost.can", Can(|g, u| !locations(g, g.c(u).owner).is_empty())),
    (
        "14-203:ev:moved0.effects.0.1",
        Effect(|g, s, p, c| {
            if moved_here(g, s, c, "once:souvenir") {
                drop(g, p, 1)?;
            }
            ok()
        }),
    ),
    ("14-204:s.0.2", AFlag(|g, s, u, _c| g.c(u).at == s as i16)),
    (
        "14-201:s.0.2",
        Stat(|g, s, u| {
            if g.c(u).owner == g.c(s).owner && g.c(u).d.ctype == CardType::Location && hyperia(g, u) {
                2
            } else {
                0
            }
        }),
    ),
];

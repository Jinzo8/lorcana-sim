//! Port of lorcana/custom_cards1.py (Core sets 9-10, part 1).

use super::kit::*;
use super::{Entry, Native::*};
use crate::abilities as ab;
use crate::cards::CardType;
use crate::game::Game;
use crate::generic::Ctx;
use crate::policy::AskInfo;
use crate::state::{remove_val, Mod, Res, Uid, Zone};

fn is_char(g: &Game, u: Uid) -> bool {
    g.c(u).d.ctype == CardType::Character
}

// 9-0 Bruno Madrigal
fn bruno(g: &mut Game, s: Uid, p: u8, _c: &mut Ctx) -> Res {
    if g.pl(p).deck.is_empty() {
        return Ok(());
    }
    let mut counts: Vec<(String, usize)> = vec![];
    for &u in &g.pl(p).deck {
        let n = g.c(u).d.full_name();
        match counts.iter_mut().find(|x| x.0 == n) {
            Some(x) => x.1 += 1,
            None => counts.push((n, 1)),
        }
    }
    let mut best = 0;
    for i in 1..counts.len() {
        if counts[i].1 > counts[best].1 {
            best = i;
        }
    }
    // "name a card": any name is legal, but only names left in the deck can hit; default: the likeliest card
    let mut names: Vec<&'static str> = counts.iter().map(|x| crate::state::intern(&x.0)).collect();
    names.sort();
    let dflt = crate::state::intern(&counts[best].0);
    let name = decide_name(g, p, "name_card", &names, dflt, AskInfo { uid: Some(s), ..Default::default() });
    let top = g.pl(p).deck[0];
    if g.c(top).d.full_name() == name {
        g.move_to(top, Zone::Hand)?;
        lore(g, p, 3);
    }
    Ok(())
}

// 9-1 The Queen - Conceited Ruler
fn royal_summons(g: &mut Game, s: Uid, p: u8, _c: &mut Ctx) -> Res {
    let fodder: Vec<Uid> = g
        .pl(p)
        .hand
        .iter()
        .copied()
        .filter(|&u| is_char(g, u) && (g.c(u).d.has_class("Princess") || g.c(u).d.has_class("Queen")))
        .collect();
    let back: Vec<Uid> = g.pl(p).discard.iter().copied().filter(|&u| is_char(g, u)).collect();
    if fodder.is_empty() || back.is_empty() {
        return Ok(());
    }
    let x = min_by(&fodder, |u| g.c(u).d.cost).unwrap();
    let best = max_by(&back, |u| g.c(u).d.cost).unwrap();
    // "you may discard a Princess or Queen character card": the fixed rule discards the cheapest one, and only
    // when the discard holds a costlier character to return
    let dflt = if g.c(best).d.cost > g.c(x).d.cost { Some(x) } else { None };
    let Some(x) = decide(g, p, "discard_cost", &fodder, dflt, true, AskInfo { uid: Some(s), ..Default::default() }) else {
        return Ok(());
    };
    g.move_to(x, Zone::Discard)?;
    discard_to_hand(g, p, |d| d.ctype == CardType::Character)?;
    Ok(())
}

// 9-2 Pongo
fn twilight_bark(g: &mut Game, _s: Uid, p: u8, _c: &mut Ctx) -> Res {
    let Some(top) = reveal_top(g, p) else { return Ok(()) };
    if is_char(g, top) {
        g.move_to(top, Zone::Hand)
    } else {
        to_bottom(g, top)
    }
}

// 9-3 Stitch - Rock Star
fn adoring_fans(g: &mut Game, s: Uid, p: u8, c: &mut Ctx) -> Res {
    let Some(u) = c.played else { return Ok(()) };
    if g.c(u).zone != Zone::Play || g.c(u).d.cost > 2 || g.c(u).exerted {
        return Ok(());
    }
    if may(g, p, s) {
        exert(g, u)?;
        draw(g, p, 1)?;
    }
    Ok(())
}

// 9-18 Julieta
fn signature_recipe(g: &mut Game, _s: Uid, p: u8, _c: &mut Ctx) -> Res {
    let mut pool = g.chars(p).into_vec();
    pool.extend(g.chars(Game::opp(p)));
    pool.retain(|&u| g.c(u).damage != 0);
    if let Some(t) = choose(g, p, pool, "heal", true)? {
        let before = g.c(t).damage;
        g.heal(t, 2)?;
        if g.c(t).damage < before {
            draw(g, p, 1)?;
        }
    }
    Ok(())
}

// 9-36 Rafiki
fn ancient_skills(g: &mut Game, s: Uid, _p: u8, c: &mut Ctx) -> Res {
    if let Some(t) = prev(c) {
        if ab::has_class(g, t, "Hyena") {
            tmp(g, s, "shield", 1);
        }
    }
    Ok(())
}

// 9-44 Ursula - Voice Stealer
fn sing_for_me(g: &mut Game, _s: Uid, p: u8, _c: &mut Ctx) -> Res {
    let Some(t) = choose_char(g, p, Side::Opp, |g, u| !g.c(u).exerted, None, false, None, false)? else {
        return Ok(());
    };
    exert(g, t)?;
    let tc = g.c(t).d.cost;
    let songs: Vec<Uid> = g.pl(p).hand.iter().copied().filter(|&u| g.c(u).d.song && g.c(u).d.cost <= tc).collect();
    let x = best_free(g, p, &songs, true);
    if x.is_some() {
        play_free(g, p, x)?;
    }
    Ok(())
}

// 9-45 Dumbo
fn making_history(g: &mut Game, _s: Uid, p: u8, _c: &mut Ctx) -> Res {
    draw(g, p, 1)?;
    lore(g, p, 1);
    Ok(())
}

// 9-54 Genie - Supportive Friend
fn three_wishes(g: &mut Game, s: Uid, p: u8, _c: &mut Ctx) -> Res {
    if g.pl(p).hand.len() <= 3 && may(g, p, s) {
        shuffle_into_deck(g, s)?;
        draw(g, p, 3)?;
    }
    Ok(())
}

// 9-64 The Magic Feather
fn feather_play(g: &mut Game, s: Uid, p: u8, _c: &mut Ctx) -> Res {
    if let Some(t) = choose_any(g, p, Side::Own, false)? {
        g.cm(s).mods.push(Mod { key: "link", amount: t as i32, until: -9 });
    }
    Ok(())
}

pub fn linked(g: &Game, s: Uid, u: Uid) -> bool {
    g.c(s).mods.iter().any(|m| m.key == "link" && m.amount == u as i32)
}

// 9-69 Kuzco
fn no_touchy(g: &mut Game, s: Uid, _p: u8, _c: &mut Ctx) -> Res {
    if let Some(cc) = g.challenge_ctx {
        if cc.1 == s && g.c(cc.0).zone == Zone::Play {
            banish(g, cc.0)?;
        }
    }
    Ok(())
}

// 9-74 Goofy - Set for Adventure
fn family_vacation(g: &mut Game, s: Uid, p: u8, c: &mut Ctx) -> Res {
    if prev(c) != Some(s) {
        return Ok(());
    }
    if g.c(s).used.has("once:famvac") {
        return Ok(());
    }
    let loc = c.loc;
    let others: Vec<Uid> =
        g.chars(p).into_iter().filter(|&u| u != s && Some(g.c(u).at) != loc.map(|l| l as i16)).collect();
    if others.is_empty() {
        return Ok(());
    }
    g.cm(s).used.add("once:famvac");
    let dflt = max_by(&others, |x| g.c(x).d.lore);
    let u = decide(g, p, "move_to_location", &others, dflt, false, AskInfo { uid: Some(s), ..Default::default() }).unwrap();
    move_to_loc(g, u, loc.unwrap())?;
    draw(g, p, 1)
}

// 9-87 Shenzi
fn whats_the_hurry(g: &mut Game, s: Uid, p: u8, _c: &mut Ctx) -> Res {
    if at(g, s).is_some() {
        draw(g, p, 1)?;
    }
    Ok(())
}

// 9-100 Family Fishing Pole
fn perfect_cast(g: &mut Game, _s: Uid, p: u8, _c: &mut Ctx) -> Res {
    let opts: Vec<Uid> = g.chars(p).into_iter().filter(|&u| g.c(u).exerted).collect();
    if let Some(t) = choose(g, p, opts, "return_to_hand", false)? {
        to_hand(g, t)?;
        lore(g, p, 2);
    }
    Ok(())
}

// 9-110 Powerline
fn mash_up(g: &mut Game, s: Uid, p: u8, c: &mut Ctx) -> Res {
    if prev(c) != Some(s) || g.c(s).used.has("once:mashup") {
        return Ok(());
    }
    g.cm(s).used.add("once:mashup");
    let top: Vec<Uid> = g.pl(p).deck.iter().take(4).copied().collect();
    let songs: Vec<Uid> = top.iter().copied().filter(|&u| g.c(u).d.song && g.c(u).d.cost <= 9).collect();
    let x = best_free(g, p, &songs, true);
    for &u in &top {
        if Some(u) != x {
            to_bottom(g, u)?;
        }
    }
    if x.is_some() {
        play_free(g, p, x)?;
    }
    Ok(())
}

// 9-126 Mulan - Elite Archer
fn triple_shot(g: &mut Game, s: Uid, p: u8, c: &mut Ctx) -> Res {
    let Some(cc) = g.challenge_ctx else { return Ok(()) };
    if c.source != Some(s) || (cc.0 != s && cc.1 != s) || !my_turn(g, p) {
        return Ok(());
    }
    let hit = prev(c);
    // "deals damage to another character in a challenge": not when challenging a location
    if !hit.map_or(false, |h| g.c(h).d.is_char()) {
        return Ok(());
    }
    let n = c.amount.unwrap_or(0);
    let mut pool: Vec<Uid> = g.chars(Game::opp(p)).into_iter().filter(|&u| Some(u) != hit).collect();
    for _ in 0..2 {
        let info = AskInfo { may: true, amount: Some(n), ..Default::default() };
        let Some(t) = choose_i(g, p, pool.clone(), "damage", info)? else { break };
        remove_val(&mut pool, t);
        damage(g, t, n, None)?;
    }
    Ok(())
}

// 9-127 Raya - Headstrong
fn note_to_self(g: &mut Game, s: Uid, p: u8, _c: &mut Ctx) -> Res {
    if my_turn(g, p) && g.c(s).zone == Zone::Play {
        ready(g, s);
        cant(g, s, "quest", None);
    }
    Ok(())
}

// 9-129 Tuk Tuk
fn on_a_roll(g: &mut Game, s: Uid, p: u8, _c: &mut Ctx) -> Res {
    let Some(loc) = best_location(g, p) else { return Ok(()) };
    move_to_loc(g, s, loc)?;
    let others: Vec<Uid> = g.chars(p).into_iter().filter(|&u| u != s).collect();
    if !others.is_empty() {
        let dflt = max_by(&others, |x| (!g.c(x).exerted, strength(g, x)));
        let info = AskInfo { uid: Some(s), effect: Some("mods"), ..Default::default() };
        let u = decide(g, p, "move_to_location", &others, dflt, false, info).unwrap();
        move_to_loc(g, u, loc)?;
        tmp(g, u, "str", 2);
    }
    Ok(())
}

// 9-130 I2I
fn i2i(g: &mut Game, _s: Uid, p: u8, _c: &mut Ctx) -> Res {
    for q in [p, Game::opp(p)] {
        draw(g, q, 2)?;
        lore(g, q, 2);
    }
    if g.singers.len() >= 2 {
        for u in g.singers.clone() {
            ready(g, u);
            cant(g, u, "quest", None);
        }
    }
    Ok(())
}

// 9-134 Medallion Weights
fn medallion(g: &mut Game, _s: Uid, p: u8, _c: &mut Ctx) -> Res {
    if let Some(t) = choose_any(g, p, Side::Own, false)? {
        tmp(g, t, "str", 2);
        tmp(g, t, "ch_draw", 1);
    }
    Ok(())
}

// 9-135 Dinner Bell
fn dinner_bell(g: &mut Game, _s: Uid, p: u8, _c: &mut Ctx) -> Res {
    let opts: Vec<Uid> = g.chars(p).into_iter().filter(|&u| g.c(u).damage != 0).collect();
    if let Some(t) = choose(g, p, opts, "banish_own", false)? {
        let n = g.c(t).damage.max(0) as usize;
        draw(g, p, n)?;
        banish(g, t)?;
    }
    Ok(())
}

// 9-143 Cruella De Vil - Style Icon
fn out_of_season(g: &mut Game, s: Uid, p: u8, c: &mut Ctx) -> Res {
    let Some(u) = prev(c) else { return Ok(()) };
    if !is_char(g, u) || g.c(u).d.cost > 2 || !my_turn(g, p) {
        return Ok(());
    }
    if g.c(s).used.has("once:oos") {
        return Ok(());
    }
    g.cm(s).used.add("once:oos");
    ink_top(g, p, true)
}

// 9-149 The Queen - Mirror Seeker
fn calculating(g: &mut Game, _s: Uid, p: u8, _c: &mut Ctx) -> Res {
    let mut top: Vec<Uid> = g.pl(p).deck.iter().take(3).copied().collect();
    sort_by_f(&mut top, |u| -card_value_in_hand(g, u));
    let n = top.len();
    g.plm(p).deck[..n].copy_from_slice(&top);
    g.plm(p).known_top.clear(); // the order is the owner's secret now
    Ok(())
}

// 9-150 Grand Pabbie
fn ancient_insight(g: &mut Game, _s: Uid, p: u8, c: &mut Ctx) -> Res {
    if let Some(u) = prev(c) {
        if g.c(u).owner == p && is_char(g, u) {
            lore(g, p, 2);
        }
    }
    Ok(())
}

// 9-157 Judy Hopps - Optimistic Officer
fn dont_call_me_cute(g: &mut Game, _s: Uid, p: u8, _c: &mut Ctx) -> Res {
    let opts = items(g, Game::opp(p));
    if let Some(t) = choose(g, p, opts, "banish_target", true)? {
        let q = g.c(t).owner;
        banish(g, t)?;
        draw(g, q, 1)?;
    }
    Ok(())
}

// 9-167 Aurelian Gyrosensor
fn scry1(g: &mut Game, _s: Uid, p: u8, _c: &mut Ctx) -> Res {
    if let Some(top) = reveal_top(g, p) {
        if g.c(top).d.cost > g.pl(p).inkwell.len() as i32 + 2 {
            to_bottom(g, top)?;
        }
    }
    Ok(())
}

// 9-170 Motunui
fn reincarnation(g: &mut Game, s: Uid, p: u8, c: &mut Ctx) -> Res {
    let u = prev(c);
    if c.at == Some(s as i16) {
        if let Some(u) = u {
            if g.c(u).zone == Zone::Discard && g.c(u).owner == p {
                to_ink(g, u, true)?;
            }
        }
    }
    Ok(())
}

// 9-175 Scar - Finally King
fn stick_with_me(g: &mut Game, s: Uid, p: u8, _c: &mut Ctx) -> Res {
    if !g.c(s).exerted {
        return Ok(());
    }
    let allies: Vec<Uid> = g.chars(p).into_iter().filter(|&u| ab::has_class(g, u, "Ally")).collect();
    if allies.is_empty() {
        return Ok(());
    }
    let dflt = max_by(&allies, |u| strength(g, u) as f64 - char_val(g, u));
    let t = decide(g, p, "pick_own", &allies, dflt, false, AskInfo { uid: Some(s), ..Default::default() }).unwrap();
    let n = strength(g, t);
    if n < 3 {
        return Ok(());
    }
    draw(g, p, n as usize)?;
    discard_own(g, p, 2, |_| true)?;
    banish(g, t)
}

// 9-197 One Last Hope
fn one_last_hope(g: &mut Game, _s: Uid, p: u8, _c: &mut Ctx) -> Res {
    if let Some(t) = choose_any(g, p, Side::Own, false)? {
        until(g, t, "kw:resist", 2, p);
        if ab::has_class(g, t, "Hero") {
            g.cm(t).tmp.set("challenge_ready", 1);
        }
    }
    Ok(())
}

// 10-3 Rapunzel - Ready for Adventure
fn act_of_kindness(g: &mut Game, _s: Uid, p: u8, c: &mut Ctx) -> Res {
    if let Some(u) = prev(c) {
        if g.c(u).owner == p {
            until(g, u, "shield", 1, p);
        }
    }
    Ok(())
}

// 10-18 Scrooge McDuck - Cavern Prospector
fn speculation(g: &mut Game, _s: Uid, _p: u8, c: &mut Ctx) -> Res {
    if let Some(u) = c.played {
        if g.c(u).zone == Zone::Play && g.c(u).d.boost.is_some() {
            g.put_under(u)?;
        }
    }
    Ok(())
}

// 10-20 Simba - King in the Making
fn timely_alliance(g: &mut Game, _s: Uid, p: u8, _c: &mut Ctx) -> Res {
    let Some(top) = reveal_top(g, p) else { return Ok(()) };
    if is_char(g, top) {
        play_free(g, p, Some(top))?;
        if g.c(top).zone == Zone::Play {
            g.cm(top).exerted = true;
        }
        Ok(())
    } else {
        to_bottom(g, top)
    }
}

// 10-22 Della Duck
fn here_to_help(g: &mut Game, _s: Uid, p: u8, _c: &mut Ctx) -> Res {
    let opts: Vec<Uid> =
        g.chars(p).into_iter().filter(|&u| g.c(u).exerted && g.c(u).d.boost.is_some()).collect();
    if let Some(t) = choose(g, p, opts, "ready_target", true)? {
        ready(g, t);
        cant(g, t, "quest", None);
        cant(g, t, "challenge", None);
    }
    Ok(())
}

// 10-25 Gazelle
fn crowd_favorite(g: &mut Game, _s: Uid, p: u8, _c: &mut Ctx) -> Res {
    if let Some(x) = discard_pick(g, p, |d| d.song, "return_song", true, None) {
        g.move_to(x, Zone::Deck)?;
        g.on_top(x);
    }
    Ok(())
}

// 10-32 The Black Cauldron
fn cauldron_calls(g: &mut Game, s: Uid, p: u8, _c: &mut Ctx) -> Res {
    if let Some(x) = discard_pick(g, p, |d| d.ctype == CardType::Character, "play_from_discard", false, None) {
        g.move_to(x, Zone::Deck)?;
        g.plm(p).forget_place(x);
        remove_val(&mut g.plm(p).deck, x);
        g.cm(x).zone = Zone::Under;
        g.cm(s).under.push(x);
    }
    Ok(())
}

fn rise_and_join(g: &mut Game, s: Uid, p: u8, _c: &mut Ctx) -> Res {
    loop {
        let ink = g.ink_available(p);
        let opts: Vec<Uid> = g
            .c(s)
            .under
            .iter()
            .copied()
            .filter(|&u| is_char(g, u) && g.char_cost(p, u, g.c(u).d.cost) <= ink)
            .collect();
        if opts.is_empty() {
            return Ok(());
        }
        let dflt = max_by(&opts, |x| g.c(x).d.cost);
        let info = AskInfo { uid: Some(s), ..Default::default() };
        let Some(u) = decide(g, p, "play_from_under", &opts, dflt, true, info) else { return Ok(()) };
        let cost = g.char_cost(p, u, g.c(u).d.cost);
        g.pay_ink(p, cost)?;
        play_free(g, p, Some(u))?;
    }
}

fn cauldron_can(g: &Game, s: Uid) -> bool {
    g.c(s).under.iter().any(|&u| is_char(g, u))
}

// 10-36 The Horned King - Wicked Ruler
fn arise(g: &mut Game, s: Uid, p: u8, c: &mut Ctx) -> Res {
    if let Some(u) = prev(c) {
        if u != s && g.c(u).zone == Zone::Discard && g.c(u).d.cost >= 3 {
            g.move_to(u, Zone::Hand)?;
            discard_own(g, p, 1, |_| true)?;
        }
    }
    Ok(())
}

// 10-41 Magica De Spell
fn dark_incantation(g: &mut Game, _s: Uid, p: u8, _c: &mut Ctx) -> Res {
    let o = Game::opp(p);
    let x = discard_pick(
        g,
        p,
        |d| matches!(d.ctype, CardType::Character | CardType::Action),
        "keep_card",
        true,
        Some(o),
    );
    if let Some(x) = x {
        shuffle_into_deck(g, x)?;
    }
    Ok(())
}

// 10-49 The Horned King - Triumphant Ghoul
fn left_discard(g: &mut Game, s: Uid, _p: u8, _c: &mut Ctx) -> Res {
    tmp(g, s, "left_discard", 1);
    Ok(())
}

// 10-55 Demona
fn ad_saxum(g: &mut Game, _s: Uid, p: u8, _c: &mut Ctx) -> Res {
    for u in g.chars(Game::opp(p)) {
        exert(g, u)?;
    }
    for q in [p, Game::opp(p)] {
        let n = 3 - g.pl(q).hand.len() as i32;
        if n > 0 {
            draw(g, q, n as usize)?;
        }
    }
    Ok(())
}

// 10-62 Can't Hold It Back Anymore
fn cant_hold_it_back(g: &mut Game, _s: Uid, p: u8, _c: &mut Ctx) -> Res {
    let Some(t) = choose_any(g, p, Side::Opp, false)? else { return Ok(()) };
    exert(g, t)?;
    let mut total = 0;
    for u in g.all_chars() {
        if u != t && g.c(u).damage != 0 {
            total += g.c(u).damage;
            g.cm(u).damage = 0;
        }
    }
    g.put_damage(t, total);
    Ok(())
}

// 10-64 Performance Review
fn performance_review(g: &mut Game, s: Uid, p: u8, _c: &mut Ctx) -> Res {
    let opts: Vec<Uid> = g.chars(p).into_iter().filter(|&u| !g.c(u).exerted).collect();
    if opts.is_empty() {
        return Ok(());
    }
    let dflt = max_by(&opts, |u| ab::lore_value(g, u));
    let t = decide(g, p, "ready_exert_own", &opts, dflt, false, AskInfo { uid: Some(s), ..Default::default() }).unwrap();
    let n = ab::lore_value(g, t);
    exert(g, t)?;
    draw(g, p, n.max(0) as usize)
}

// 10-67 Grimorum Arcanorum
fn doctrina(g: &mut Game, _s: Uid, p: u8, c: &mut Ctx) -> Res {
    if let Some(u) = prev(c) {
        if my_turn(g, p) && g.c(u).owner != p && is_char(g, u) {
            lore(g, p, 1);
        }
    }
    Ok(())
}

// 10-86 Megara - Secret Keeper
fn megara_challenged(g: &mut Game, s: Uid, p: u8, _c: &mut Ctx) -> Res {
    if !g.c(s).under.is_empty() {
        discard_own(g, Game::opp(p), 1, |_| true)?;
    }
    Ok(())
}

// 10-87 Goldie O'Gilt
fn strike_gold(g: &mut Game, _s: Uid, p: u8, _c: &mut Ctx) -> Res {
    for q in [Game::opp(p), p] {
        let x = discard_pick(g, p, |d| d.ctype == CardType::Location, "keep_card", true, Some(q));
        if let Some(x) = x {
            to_bottom(g, x)?;
            lore(g, p, 1);
            return Ok(());
        }
    }
    Ok(())
}

// 10-91 Goofy - Emerald Champion
fn even_the_score(g: &mut Game, s: Uid, _p: u8, c: &mut Ctx) -> Res {
    let Some(u) = prev(c) else { return Ok(()) };
    let Some(cc) = g.challenge_ctx else { return Ok(()) };
    if u == s || cc.1 != u || !g.c(u).d.color_list.contains(&"emerald") {
        return Ok(());
    }
    if g.c(cc.0).zone == Zone::Play {
        banish(g, cc.0)?;
    }
    Ok(())
}

// 10-100 Enigmatic Inkcaster
fn played_cards(g: &Game, p: u8) -> i32 {
    let pt = &g.pl(p).played_types;
    ["character", "action", "item", "location"].iter().map(|t| pt.get(t)).sum()
}

// 10-101 Blessed Bagpipes
fn battle_anthem(g: &mut Game, _s: Uid, p: u8, c: &mut Ctx) -> Res {
    if let Some(t) = c.target {
        if g.c(t).owner == p && !g.c(t).under.is_empty() {
            lore(g, p, 1);
        }
    }
    Ok(())
}

// 10-104 Ares
fn call_to_battle(g: &mut Game, _s: Uid, p: u8, _c: &mut Ctx) -> Res {
    let opts: Vec<Uid> = g.chars(p).into_iter().filter(|&u| g.c(u).exerted).collect();
    if let Some(t) = choose(g, p, opts, "ready_target", true)? {
        ready(g, t);
        cant(g, t, "quest", None);
    }
    Ok(())
}

// 10-107 Raksha
fn on_patrol_cost(g: &Game, s: Uid, u: Uid, _loc: Uid) -> i32 {
    if u == s && !g.c(s).used.has("once:patrol") {
        -1
    } else {
        0
    }
}

fn on_patrol_used(g: &mut Game, s: Uid, _p: u8, c: &mut Ctx) -> Res {
    if prev(c) == Some(s) {
        g.cm(s).used.add("once:patrol");
    }
    Ok(())
}

// 10-109 Rama
fn protection_of_pack(g: &mut Game, s: Uid, _p: u8, c: &mut Ctx) -> Res {
    if let Some(u) = c.played {
        if g.c(u).zone == Zone::Play && is_char(g, u) && strength(g, u) >= 5 && g.c(s).exerted {
            ready(g, s);
            cant(g, s, "quest", None);
        }
    }
    Ok(())
}

// 10-118 Hercules - Mighty Leader
pub fn not_challenged(g: &Game, u: Uid) -> bool {
    !matches!(g.challenge_ctx, Some(cc) if cc.0 == u || cc.1 == u)
}

// 10-124 Lady Tremaine - Sinister Socialite
fn expedient_schemes(g: &mut Game, s: Uid, p: u8, _c: &mut Ctx) -> Res {
    if g.c(s).tmp.get("got_under") == 0 {
        return Ok(());
    }
    let opts: Vec<Uid> = g
        .pl(p)
        .discard
        .iter()
        .copied()
        .filter(|&u| g.c(u).d.ctype == CardType::Action && g.c(u).d.cost <= 5)
        .collect();
    let x = best_free(g, p, &opts, true);
    if let Some(x) = x {
        play_free(g, p, Some(x))?;
        if g.c(x).zone == Zone::Discard {
            to_bottom(g, x)?;
        }
    }
    Ok(())
}

fn mark_under(g: &mut Game, s: Uid, _p: u8, _c: &mut Ctx) -> Res {
    tmp(g, s, "got_under", 1);
    Ok(())
}

fn mark_any_under(g: &mut Game, s: Uid, _p: u8, _c: &mut Ctx) -> Res {
    tmp(g, s, "any_under", 1);
    Ok(())
}

// 10-127 Brom Bones
fn rough_and_tumble(g: &mut Game, _s: Uid, p: u8, c: &mut Ctx) -> Res {
    if let Some(t) = prev(c) {
        if strength(g, t) <= 2 {
            lose(g, Game::opp(p), 1);
        }
    }
    Ok(())
}

// 10-128 Shere Khan
fn wild_rage(g: &mut Game, s: Uid, _p: u8, _c: &mut Ctx) -> Res {
    ready(g, s);
    cant(g, s, "quest", None);
    Ok(())
}

// 10-129 Next Stop, Olympus
fn next_stop(g: &mut Game, _s: Uid, p: u8, _c: &mut Ctx) -> Res {
    let opts: Vec<Uid> = g.chars(p).into_iter().filter(|&u| g.c(u).exerted).collect();
    if let Some(t) = choose(g, p, opts, "ready_target", false)? {
        ready(g, t);
        cant(g, t, "quest", None);
        tmp(g, t, "ch_lore", 1);
    }
    Ok(())
}

// 10-130 Get to Safety!
fn get_to_safety(g: &mut Game, _s: Uid, p: u8, _c: &mut Ctx) -> Res {
    let opts: Vec<Uid> = g
        .pl(p)
        .discard
        .iter()
        .copied()
        .filter(|&u| g.c(u).d.ctype == CardType::Location && g.c(u).d.cost <= 3)
        .collect();
    let x = best_free(g, p, &opts, false);
    if x.is_some() {
        play_free(g, p, x)?;
    }
    if locations(g, p).iter().any(|&u| named(g.c(u).d, "Sleepy Hollow")) {
        draw(g, p, 1)?;
    }
    Ok(())
}

// 10-131 Time to Go!
fn time_to_go(g: &mut Game, _s: Uid, p: u8, _c: &mut Ctx) -> Res {
    let opts = g.chars(p).into_vec();
    let Some(t) = choose(g, p, opts, "banish_own", false)? else { return Ok(()) };
    let n = if g.c(t).under.is_empty() { 2 } else { 3 };
    banish(g, t)?;
    draw(g, p, n)
}

// 10-135 The Bitterwood
fn gather_resources(g: &mut Game, s: Uid, p: u8, c: &mut Ctx) -> Res {
    if let Some(u) = prev(c) {
        if c.loc == Some(s) && strength(g, u) >= 5 && !g.c(s).used.has("once:bitter") {
            g.cm(s).used.add("once:bitter");
            draw(g, p, 1)?;
        }
    }
    Ok(())
}

pub static FNS: &[Entry] = &[
    ("custom_cards1._bruno", Effect(bruno)),
    ("custom_cards1._royal_summons", Effect(royal_summons)),
    ("custom_cards1._twilight_bark", Effect(twilight_bark)),
    ("custom_cards1._adoring_fans", Effect(adoring_fans)),
    ("custom_cards1._signature_recipe", Effect(signature_recipe)),
    ("custom_cards1._ancient_skills", Effect(ancient_skills)),
    ("custom_cards1._sing_for_me", Effect(sing_for_me)),
    ("custom_cards1._making_history", Effect(making_history)),
    ("custom_cards1._three_wishes", Effect(three_wishes)),
    ("custom_cards1._feather_play", Effect(feather_play)),
    ("custom_cards1._no_touchy", Effect(no_touchy)),
    ("custom_cards1._family_vacation", Effect(family_vacation)),
    ("custom_cards1._whats_the_hurry", Effect(whats_the_hurry)),
    ("custom_cards1._perfect_cast", Effect(perfect_cast)),
    ("custom_cards1._mash_up", Effect(mash_up)),
    ("custom_cards1._triple_shot", Effect(triple_shot)),
    ("custom_cards1._note_to_self", Effect(note_to_self)),
    ("custom_cards1._on_a_roll", Effect(on_a_roll)),
    ("custom_cards1._i2i", Effect(i2i)),
    ("custom_cards1._medallion", Effect(medallion)),
    ("custom_cards1._dinner_bell", Effect(dinner_bell)),
    ("custom_cards1._out_of_season", Effect(out_of_season)),
    ("custom_cards1._calculating", Effect(calculating)),
    ("custom_cards1._ancient_insight", Effect(ancient_insight)),
    ("custom_cards1._dont_call_me_cute", Effect(dont_call_me_cute)),
    ("custom_cards1._scry1", Effect(scry1)),
    ("custom_cards1._reincarnation", Effect(reincarnation)),
    ("custom_cards1._stick_with_me", Effect(stick_with_me)),
    ("custom_cards1._one_last_hope", Effect(one_last_hope)),
    ("custom_cards1._act_of_kindness", Effect(act_of_kindness)),
    ("custom_cards1._speculation", Effect(speculation)),
    ("custom_cards1._timely_alliance", Effect(timely_alliance)),
    ("custom_cards1._here_to_help", Effect(here_to_help)),
    ("custom_cards1._crowd_favorite", Effect(crowd_favorite)),
    ("custom_cards1._cauldron_calls", Effect(cauldron_calls)),
    ("custom_cards1._rise_and_join", Effect(rise_and_join)),
    ("custom_cards1._cauldron_can", Can(cauldron_can)),
    ("custom_cards1._arise", Effect(arise)),
    ("custom_cards1._dark_incantation", Effect(dark_incantation)),
    ("custom_cards1._left_discard", Effect(left_discard)),
    ("custom_cards1._ad_saxum", Effect(ad_saxum)),
    ("custom_cards1._cant_hold_it_back", Effect(cant_hold_it_back)),
    ("custom_cards1._performance_review", Effect(performance_review)),
    ("custom_cards1._doctrina", Effect(doctrina)),
    ("custom_cards1._megara_challenged", Effect(megara_challenged)),
    ("custom_cards1._strike_gold", Effect(strike_gold)),
    ("custom_cards1._even_the_score", Effect(even_the_score)),
    ("custom_cards1._battle_anthem", Effect(battle_anthem)),
    ("custom_cards1._call_to_battle", Effect(call_to_battle)),
    ("custom_cards1._on_patrol_cost", MoveFn(on_patrol_cost)),
    ("custom_cards1._on_patrol_used", Effect(on_patrol_used)),
    ("custom_cards1._protection_of_pack", Effect(protection_of_pack)),
    ("custom_cards1._expedient_schemes", Effect(expedient_schemes)),
    ("custom_cards1._mark_under", Effect(mark_under)),
    ("custom_cards1._mark_any_under", Effect(mark_any_under)),
    ("custom_cards1._rough_and_tumble", Effect(rough_and_tumble)),
    ("custom_cards1._wild_rage", Effect(wild_rage)),
    ("custom_cards1._next_stop", Effect(next_stop)),
    ("custom_cards1._get_to_safety", Effect(get_to_safety)),
    ("custom_cards1._time_to_go", Effect(time_to_go)),
    ("custom_cards1._gather_resources", Effect(gather_resources)),
    // lambdas
    ("9-34:s.0.2", Stat(|g, s, u| if g.c(u).at == s as i16 { 2 } else { 0 })),
    ("9-45:act1.cost.other_exert", Users(|g, s, u| u != s && ab::has_evasive(g, u))),
    ("9-64:s.0.2", Stat(|g, s, u| linked(g, s, u) as i32)),
    (
        "9-90:play0.effects.0.1",
        Effect(|g, _s, p, _c| opp_reveals_discards(g, p, |d| d.song).map(|_| ())),
    ),
    ("9-100:act0.cost.can", Can(|g, u| g.chars(g.c(u).owner).iter().any(|&x| g.c(x).exerted))),
    (
        "9-117:s.0.2",
        Stat(|g, s, u| {
            let o = g.c(s).owner;
            (u == s && my_turn(g, o) && g.pl(o).played_types.get("song") != 0) as i32
        }),
    ),
    (
        "9-126:play0.effects.0.1",
        Effect(|g, s, _p, c| {
            if c.shifted {
                tmp(g, s, "str", 3);
            }
            Ok(())
        }),
    ),
    ("9-135:act0.cost.can", Can(|g, u| g.chars(g.c(u).owner).iter().any(|&x| g.c(x).damage != 0))),
    ("9-192:s.0.2", Stat(|g, s, u| if u == s { locations(g, g.c(s).owner).len() as i32 } else { 0 })),
    ("9-192:s.1.2", Stat(|g, s, u| if u == s { locations(g, g.c(s).owner).len() as i32 } else { 0 })),
    ("10-32:act0.cost.can", Can(|g, u| g.pl(g.c(u).owner).discard.iter().any(|&x| is_char(g, x)))),
    (
        "10-33:s.0.1",
        CostFn(|g, s, u, p| {
            if p == g.c(s).owner && is_char(g, u) && named(g.c(u).d, "Gurgi") {
                -1
            } else {
                0
            }
        }),
    ),
    (
        "10-49:s.0.2",
        Stat(|g, s, u| {
            if u == s && my_turn(g, g.c(s).owner) && g.c(s).tmp.get("left_discard") != 0 {
                2
            } else {
                0
            }
        }),
    ),
    ("10-68:act0.effects.0.1", Effect(|g, _s, p, _c| draw(g, p, 1))),
    ("10-68:act0.cost.other_exert", Users(|g, s, u| g.c(u).at == s as i16)),
    ("10-86:s.0.2", Stat(|g, s, u| (u == s && !g.c(s).under.is_empty()) as i32)),
    (
        "10-87:play0.effects.0.1",
        Effect(|g, _s, p, _c| opp_reveals_discards(g, p, |d| d.ctype == CardType::Location).map(|_| ())),
    ),
    (
        "10-100:act0.effects.0.1",
        Effect(|g, _s, p, _c| {
            if played_cards(g, p) >= 2 {
                lore(g, p, 1);
            }
            Ok(())
        }),
    ),
    ("10-100:act0.cost.can", Can(|g, u| played_cards(g, g.c(u).owner) >= 2)),
    ("10-102:s.0.2", Stat(|g, s, u| if u == s { here(g, s).len() as i32 } else { 0 })),
    ("10-117:s.0.2", AFlag(|g, _s, u, _c| ab::has_class(g, u, "King") || ab::has_class(g, u, "Queen"))),
    ("10-118:s.0.2", AFlag(|g, s, u, _c| u == s && not_challenged(g, u))),
    (
        "10-118:s.1.2",
        AFlag(|g, s, u, _c| {
            u != s
                && g.c(s).exerted
                && g.c(u).owner == g.c(s).owner
                && ab::has_class(g, u, "Hero")
                && not_challenged(g, u)
        }),
    ),
    (
        "10-122:s.0.2",
        Stat(|g, s, u| {
            if u == s && g.chars(g.c(s).owner).iter().filter(|&&x| x != s && strength(g, x) >= 5).count() >= 2 {
                2
            } else {
                0
            }
        }),
    ),
    (
        "10-123:act0.effects.0.1",
        Effect(|g, _s, p, _c| {
            lore(g, p, 1);
            Ok(())
        }),
    ),
    ("10-123:act0.cost.other_exert", Users(|g, s, u| !g.c(s).under.is_empty() && ab::has_reckless(g, u))),
    (
        "10-126:s.0.2",
        AFlag(|g, s, u, _c| u == s && g.c(s).tmp.get("any_under") != 0 && !not_challenged(g, u)),
    ),
    ("10-128:act0.cost.can", Can(|g, u| g.c(u).exerted)),
    (
        "10-128:act0.cost.pay",
        Pay(|g, u| {
            g.put_damage(u, 1);
            Ok(0)
        }),
    ),
    ("10-129:s.0.2.1", Cond(|g, s, _c| g.chars(g.c(s).owner).iter().any(|&x| strength(g, x) >= 5))),
];

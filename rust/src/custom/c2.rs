//! Port of lorcana/custom_cards2.py (Core sets 10-11).

use super::kit::*;
use super::{Entry, Native::*};
use crate::abilities as ab;
use crate::cards::CardType;
use crate::game::Game;
use crate::generic::{self as gn, Ctx};
use crate::policy::Modes;
use crate::policy::{AskInfo, Choice};
use crate::state::{remove_val, Res, Uid, Zone, NO_LOC};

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

fn bottom_from_discard(g: &mut Game, _s: Uid, p: u8, _c: &mut Ctx) -> Res {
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
        to_bottom(g, x)?;
    }
    Ok(())
}

// 10-136 Sleepy Hollow
fn head_for_bridge(g: &mut Game, s: Uid, p: u8, c: &mut Ctx) -> Res {
    let Some(u) = prev(c) else { return Ok(()) };
    if g.pl(p).lore < 14 {
        return Ok(());
    }
    banish(g, s)?;
    lore(g, p, 2);
    if g.c(u).zone == Zone::Play {
        until(g, u, "kw:evasive", 1, p);
    }
    Ok(())
}

// 10-148 Ichabod Crane
fn well_read(g: &mut Game, _s: Uid, p: u8, _c: &mut Ctx) -> Res {
    if g.pl(p).played_types.get("char5") != 0 {
        ink_top(g, p, true)?;
    }
    Ok(())
}

// 10-155 Cinderella - Dream Come True
fn whatever_you_wish(g: &mut Game, _s: Uid, p: u8, _c: &mut Ctx) -> Res {
    if g.pl(p).played_types.get("cls:Princess") == 0 || g.pl(p).hand.is_empty() {
        return Ok(());
    }
    let hand = g.pl(p).hand.clone();
    if let Some(x) = g.ask_card(p, "ink_from_hand", &hand, true) {
        to_ink(g, x, false)?;
        draw(g, p, 1)?;
    }
    Ok(())
}

// 10-157 Pluto
fn on_the_trail(g: &mut Game, _s: Uid, p: u8, _c: &mut Ctx) -> Res {
    let Some(x) = discard_pick(g, p, |d| d.ctype == CardType::Item, "return_to_hand", false, None) else {
        return Ok(());
    };
    if g.chars(p).iter().any(|&u| ab::has_class(g, u, "Detective")) {
        g.move_to(x, Zone::Hand)
    } else {
        g.move_to(x, Zone::Deck)?;
        g.on_top(x);
        Ok(())
    }
}

// 10-158 Daisy Duck - Sapphire Champion
fn look_ahead(g: &mut Game, s: Uid, p: u8, c: &mut Ctx) -> Res {
    if let Some(u) = prev(c) {
        if g.c(u).d.color_list.contains(&"sapphire") {
            scry1(g, s, p, c)?;
        }
    }
    Ok(())
}

// 10-163 Might Solve a Mystery
fn might_solve(g: &mut Game, _s: Uid, p: u8, _c: &mut Ctx) -> Res {
    let top: Vec<Uid> = g.pl(p).deck.iter().take(4).copied().collect();
    let mut taken = vec![];
    for typ in [CardType::Character, CardType::Item] {
        let opts: Vec<Uid> = top.iter().copied().filter(|&u| g.c(u).d.ctype == typ).collect();
        if !opts.is_empty() {
            let info = AskInfo { allow_none: Some(true), ..Default::default() };
            if let Some(x) = g.ask_card_i(p, "look_take", &opts, &info) {
                taken.push(x);
                g.move_to(x, Zone::Hand)?;
            }
        }
    }
    for &u in &top {
        if !taken.contains(&u) {
            to_bottom(g, u)?;
        }
    }
    Ok(())
}

// 10-164 Sudden Scare
fn sudden_scare(g: &mut Game, _s: Uid, p: u8, _c: &mut Ctx) -> Res {
    let Some(t) = choose_any(g, p, Side::Opp, false)? else { return Ok(()) };
    let o = g.c(t).owner;
    gn::leave_play(g, t, Zone::Inkwell, false)?;
    to_ink(g, t, false)?;
    ink_top(g, o, false)
}

// 10-165 Spooky Sight
fn spooky_sight(g: &mut Game, _s: Uid, _p: u8, _c: &mut Ctx) -> Res {
    for u in g.all_chars() {
        if g.c(u).d.cost <= 3 {
            gn::leave_play(g, u, Zone::Inkwell, true)?;
            to_ink(g, u, true)?;
        }
    }
    Ok(())
}

// 10-166 Detective's Badge
fn protect_and_serve(g: &mut Game, _s: Uid, p: u8, _c: &mut Ctx) -> Res {
    if let Some(t) = choose_any(g, p, Side::Own, false)? {
        until(g, t, "kw:resist", 1, p);
        until(g, t, "cls:Detective", 1, p);
    }
    Ok(())
}

// 10-167 Ink Amplifier
fn energy_capture(g: &mut Game, s: Uid, p: u8, c: &mut Ctx) -> Res {
    let q = c.player;
    if q == Some(p) || Some(g.active) != q {
        return Ok(());
    }
    tmp(g, s, "opp_draws", 1);
    if g.c(s).tmp.get("opp_draws") == 2 {
        ink_top(g, p, true)?;
    }
    Ok(())
}

// 10-168 Fairy Godmother's Wand
fn only_till_midnight(g: &mut Game, _s: Uid, p: u8, c: &mut Ctx) -> Res {
    if c.player != Some(p) || !my_turn(g, p) {
        return Ok(());
    }
    let t = choose_char(g, p, Side::Own, |g, u| ab::has_class(g, u, "Princess"), None, false, None, false)?;
    if let Some(t) = t {
        until(g, t, "kw:ward", 1, p);
    }
    Ok(())
}

// 10-174 The Headless Horseman
fn witching_hour(g: &mut Game, s: Uid, p: u8, _c: &mut Ctx) -> Res {
    let mut actions = 0;
    for q in [p, Game::opp(p)] {
        draw(g, q, 3)?;
        for _ in 0..3 {
            if g.pl(q).hand.is_empty() {
                break;
            }
            let Game { rng, players, .. } = &mut *g;
            let x = *rng.choice(&players[q as usize].hand);
            if g.c(x).d.ctype == CardType::Action {
                actions += 1;
            }
            g.move_to(x, Zone::Discard)?;
        }
    }
    if actions != 0 {
        if let Some(t) = choose_any(g, p, Side::Opp, false)? {
            damage(g, t, 2 * actions, Some(s))?;
        }
    }
    Ok(())
}

// 10-192 Fairy Godmother - Magical Benefactor
fn stunning_transformation(g: &mut Game, _s: Uid, p: u8, _c: &mut Ctx) -> Res {
    let t = choose_char(g, p, Side::Opp, |g, u| char_val(g, u) >= 2.0, None, true, None, false)?;
    let Some(t) = t else { return Ok(()) };
    let o = g.c(t).owner;
    banish(g, t)?;
    let Some(top) = reveal_top(g, o) else { return Ok(()) };
    if matches!(g.c(top).d.ctype, CardType::Character | CardType::Item) {
        play_free(g, o, Some(top))?;
        Ok(())
    } else {
        to_bottom(g, top)
    }
}

// 10-198 The Game's Afoot!
fn games_afoot(g: &mut Game, _s: Uid, p: u8, _c: &mut Ctx) -> Res {
    let Some(loc) = best_location(g, p) else { return Ok(()) };
    let mut mine: Vec<Uid> = g.chars(p).into_iter().filter(|&u| g.c(u).at != loc as i16).collect();
    mine.sort_by_key(|&u| -g.c(u).d.lore);
    mine.truncate(2);
    for u in mine {
        move_to_loc(g, u, loc)?;
    }
    until(g, loc, "kw:resist", 2, p);
    Ok(())
}

// 10-199 The Robot Queen
fn major_malfunction(g: &mut Game, s: Uid, p: u8, _c: &mut Ctx) -> Res {
    if g.c(s).zone != Zone::Play {
        return Ok(());
    }
    let kills: Vec<Uid> = g
        .chars(Game::opp(p))
        .into_iter()
        .filter(|&u| {
            let r = ab::resist(g, u);
            willpower(g, u) - g.c(u).damage <= (2 - r).max(0) && 2 - r > 0
        })
        .collect();
    if kills.is_empty() || g.ink_available(p) < 1 {
        return Ok(());
    }
    let info = AskInfo { amount: Some(2), ..Default::default() };
    let Some(t) = choose_i(g, p, kills, "damage", info)? else { return Ok(()) };
    g.pay_ink(p, 1)?;
    banish(g, s)?;
    damage(g, t, 2, Some(s))?;
    Ok(())
}

// 10-203 Zootopia
fn new_information(g: &mut Game, s: Uid, p: u8, c: &mut Ctx) -> Res {
    if c.loc != Some(s) || c.player != Some(p) || g.c(s).used.has("once:newinfo") {
        return Ok(());
    }
    g.cm(s).used.add("once:newinfo");
    draw(g, p, 1)?;
    discard_own(g, p, 1, |_| true)?;
    Ok(())
}

// 11-21 Reuben
fn lunch_special(g: &mut Game, _s: Uid, p: u8, _c: &mut Ctx) -> Res {
    let opts: Vec<Uid> = g.chars(p).into_iter().filter(|&u| g.c(u).damage != 0).collect();
    let Some(t) = choose(g, p, opts, "heal", false)? else { return Ok(()) };
    let before = g.c(t).damage;
    g.heal(t, 2)?;
    let n = before - g.c(t).damage;
    if n != 0 {
        g.plm(p).discounts.push(n);
    }
    Ok(())
}

// 11-24 Bambi - Ethereal Fawn
fn come_see(g: &mut Game, s: Uid, p: u8, c: &mut Ctx) -> Res {
    if prev(c) != Some(s) || !my_turn(g, p) {
        return Ok(());
    }
    let n = g.c(s).under.len();
    let top: Vec<Uid> = g.pl(p).deck.iter().take(n).copied().collect();
    for u in top {
        if is_char(g, u) {
            g.move_to(u, Zone::Hand)?;
        } else {
            to_bottom(g, u)?;
        }
    }
    Ok(())
}

// 11-26 Widow Tweed
fn ive_got_you(g: &mut Game, _s: Uid, p: u8, _c: &mut Ctx) -> Res {
    let Some(x) = discard_pick(g, p, |d| d.ctype == CardType::Character, "play_from_discard", false, None) else {
        return Ok(());
    };
    g.move_to(x, Zone::Hand)?;
    if named(g.c(x).d, "Tod") {
        play_free(g, p, Some(x))?;
    }
    Ok(())
}

// 11-31 Wisdom of the Willow
fn wisdom_of_willow(g: &mut Game, _s: Uid, p: u8, _c: &mut Ctx) -> Res {
    g.turn_fx.push((p, "quest_draw"));
    Ok(())
}

// 11-32 Ohana Means Family
fn ohana(g: &mut Game, _s: Uid, p: u8, _c: &mut Ctx) -> Res {
    let mut opts: Vec<Uid> = g.chars(p).into_iter().filter(|&u| g.c(u).damage != 0).collect();
    if opts.is_empty() {
        opts = g.chars(p).into_vec();
    }
    let Some(t) = choose(g, p, opts, "heal", false)? else { return Ok(()) };
    let n = g.c(t).damage;
    g.heal(t, n)?;
    draw(g, p, n.max(0) as usize)
}

// 11-33 John Smith's Compass
fn your_path(g: &mut Game, _s: Uid, p: u8, _c: &mut Ctx) -> Res {
    if g.pl(p).challenged_turn != 0 {
        return Ok(());
    }
    let Some(top) = reveal_top(g, p) else { return Ok(()) };
    let d = g.c(top).d;
    if d.ctype == CardType::Character && (d.cost <= 3 || named(d, "Pocahontas")) {
        g.move_to(top, Zone::Hand)
    } else {
        to_bottom(g, top)
    }
}

// 11-36 Alice - Well-Read Whisper
fn mystical_insight(g: &mut Game, s: Uid, _p: u8, _c: &mut Ctx) -> Res {
    let under = std::mem::take(&mut g.cm(s).under);
    for u in under {
        g.move_to(u, Zone::Hand)?;
    }
    Ok(())
}

// 11-42 Pocahontas - Following the Wind
fn what_is_my_path(g: &mut Game, s: Uid, p: u8, _c: &mut Ctx) -> Res {
    let mut opts = g.chars(p).into_vec();
    opts.extend(g.chars(Game::opp(p)));
    opts.retain(|&u| u != s && g.c(u).exerted);
    let opts = ab::choosable(g, p, opts);
    if !opts.is_empty() {
        let dflt = max_by(&opts, |u| ab::lore_value(g, u));
        let t = decide(g, p, "lore_from", &opts, dflt, false, AskInfo { uid: Some(s), ..Default::default() }).unwrap();
        let n = ab::lore_value(g, t);
        lore(g, p, n);
    }
    Ok(())
}

// 11-45 Eeyore - In the Way
fn sorry_about_that(g: &mut Game, _s: Uid, p: u8, _c: &mut Ctx) -> Res {
    if let Some(t) = choose_any(g, p, Side::Opp, true)? {
        let o = g.c(t).owner;
        until(g, t, "cant_ready", 1, o);
    }
    Ok(())
}

// 11-46 Meeko
fn bottomless_pit(g: &mut Game, s: Uid, p: u8, _c: &mut Ctx) -> Res {
    if !g.c(s).exerted {
        return Ok(());
    }
    if !g.pl(p).hand.is_empty() {
        discard_own(g, p, 1, |_| true)?;
        Ok(())
    } else {
        banish(g, s)
    }
}

// 11-47 Morgana Macawber
fn just_for_you(g: &mut Game, _s: Uid, p: u8, _c: &mut Ctx) -> Res {
    let Some(t) = choose_any(g, p, Side::Opp, true)? else { return Ok(()) };
    for u in g.all_chars() {
        if u != t && g.c(u).damage != 0 {
            g.cm(u).damage -= 1;
            g.put_damage(t, 1);
        }
    }
    Ok(())
}

// 11-50 Anna - Soothing Sister
fn warm_heart(g: &mut Game, s: Uid, p: u8, _c: &mut Ctx) -> Res {
    let opts: Vec<Uid> =
        g.pl(p).discard.iter().copied().filter(|&u| is_char(g, u) && g.c(u).d.lore != 0).collect();
    if !opts.is_empty() {
        let dflt = max_by(&opts, |u| g.c(u).d.lore);
        let info = AskInfo { uid: Some(s), ..Default::default() };
        let Some(x) = decide(g, p, "bottom_from_discard", &opts, dflt, true, info) else { return Ok(()) };
        lore(g, p, g.c(x).d.lore);
        to_bottom(g, x)?;
    }
    Ok(())
}

// 11-51 Kristoff - Icy Explorer
fn stroke_of_luck(g: &mut Game, s: Uid, p: u8, c: &mut Ctx) -> Res {
    if c.player != Some(p) || !my_turn(g, p) || g.c(s).used.has("once:stroke") {
        return Ok(());
    }
    g.cm(s).used.add("once:stroke");
    draw(g, p, 1)
}

// 11-53 Marshmallow
fn icy_blast(g: &mut Game, _s: Uid, p: u8, _c: &mut Ctx) -> Res {
    let o = Game::opp(p);
    let mut ex: Vec<Uid> = g.chars(o).into_iter().filter(|&u| g.c(u).exerted).collect();
    sort_by_f(&mut ex, |u| -char_val(g, u));
    for &u in ex.iter().skip(1) {
        until(g, u, "cant_ready", 1, o);
    }
    Ok(())
}

// 11-61 Do You Want to Build A Snowman?
fn snowman(g: &mut Game, s: Uid, p: u8, _c: &mut Ctx) -> Res {
    let o = Game::opp(p);
    let worst = min_by(&g.chars(o), |u| char_val(g, u));
    let Some(worst) = worst else {
        lore(g, p, 3);
        return Ok(());
    };
    let info = AskInfo { src: Some(s), modes: Some(Modes::Snowman { worst }), ..Default::default() };
    let i = g.ask(o, "choose_mode", &[Choice::Int(0), Choice::Int(1)], &info);
    if g.ended {
        return Ok(());
    }
    if i == Some(1) {
        if g.c(worst).zone == Zone::Play {
            // NO!: the opponent chooses which of their characters goes to the bottom (default: their least valuable)
            let mine = g.chars(o);
            let info = AskInfo { effect: Some("tuck"), ..Default::default() };
            let t = decide(g, o, "banish_own", &mine, Some(worst), false, info).unwrap();
            to_bottom(g, t)?;
        }
    } else {
        lore(g, Game::opp(o), 3);
    }
    Ok(())
}

// 11-64 Colors of the Wind
fn colors_of_the_wind(g: &mut Game, _s: Uid, p: u8, _c: &mut Ctx) -> Res {
    let mut inks: u8 = 0;
    for q in [p, Game::opp(p)] {
        if let Some(top) = reveal_top(g, q) {
            inks |= g.c(top).d.colors;
        }
    }
    draw(g, p, inks.count_ones() as usize)
}

// 11-68 The Frozen Vine
fn persistent_problem(g: &mut Game, s: Uid, _p: u8, _c: &mut Ctx) -> Res {
    if let Some(bi) = &g.banish_info {
        if bi.0 == s && bi.3 && g.c(s).zone == Zone::Discard {
            g.move_to(s, Zone::Hand)?;
        }
    }
    Ok(())
}

// 11-78 Dinky
fn get_him(g: &mut Game, s: Uid, p: u8, _c: &mut Ctx) -> Res {
    let opts = g.chars(Game::opp(p));
    if !opts.is_empty() {
        // the opponent chooses which of their characters takes the damage
        let dflt = max_by(&opts, |u| (willpower(g, u) - g.c(u).damage > 1, -char_val(g, u)));
        let info = AskInfo { uid: Some(s), effect: Some("damage"), ..Default::default() };
        let t = decide(g, Game::opp(p), "pick_opp", &opts, dflt, false, info).unwrap();
        damage(g, t, 1, Some(s))?;
    }
    Ok(())
}

// 11-79 Stegmutt
fn collateral_damage(g: &mut Game, s: Uid, p: u8, _c: &mut Ctx) -> Res {
    let its: Vec<Uid> = g.pl(p).discard.iter().copied().filter(|&u| g.c(u).d.ctype == CardType::Item).collect();
    if its.len() < 3 {
        return Ok(());
    }
    let Some(t) = choose_any(g, p, Side::Opp, true)? else { return Ok(()) };
    for &u in its.iter().take(3) {
        to_bottom(g, u)?;
    }
    damage(g, t, 3, Some(s))?;
    Ok(())
}

// 11-83 Goofy - Ghost of Jacob Marley
fn grave_outcome(g: &mut Game, s: Uid, p: u8, _c: &mut Ctx) -> Res {
    let n = match &g.banish_info {
        Some(bi) if bi.0 == s && !bi.1.is_empty() => bi.1.len(),
        _ => return Ok(()),
    };
    discard_own(g, Game::opp(p), n, |_| true)?;
    Ok(())
}

// 11-92 Tod
fn impressive_leaps(g: &mut Game, s: Uid, p: u8, c: &mut Ctx) -> Res {
    if prev(c) != Some(s) || !my_turn(g, p) || c.player != Some(p) {
        return Ok(());
    }
    let n = g.c(s).tmp.get("leaps");
    if n < 2 && g.c(s).exerted {
        tmp(g, s, "leaps", 1);
        ready(g, s);
    }
    Ok(())
}

// 11-93 Donald Duck - Fred Honeywell
fn spirit_of_giving(g: &mut Game, _s: Uid, p: u8, c: &mut Ctx) -> Res {
    if let Some(u) = prev(c) {
        if c.player == Some(p) && is_char(g, u) {
            g.put_under(u)?;
        }
    }
    Ok(())
}

fn well_wishes(g: &mut Game, s: Uid, p: u8, c: &mut Ctx) -> Res {
    let Some(u) = prev(c) else { return Ok(()) };
    if u == s || g.active == p || g.c(u).owner != p || !is_char(g, u) {
        return Ok(());
    }
    let n = match &g.banish_info {
        Some(bi) if bi.0 == u && !bi.1.is_empty() => bi.1.len(),
        _ => return Ok(()),
    };
    draw(g, p, n)
}

// 11-103 Wreck-it Ralph
fn whos_comin(g: &mut Game, s: Uid, _p: u8, _c: &mut Ctx) -> Res {
    let lim = match &g.banish_info {
        Some(bi) if bi.0 == s => bi.2,
        _ => return Ok(()),
    };
    for u in g.all_chars() {
        if strength(g, u) <= lim {
            banish(g, u)?;
        }
    }
    Ok(())
}

// 11-118 Beast - Snowfield Troublemaker
fn dynamic_maneuver(g: &mut Game, s: Uid, _p: u8, _c: &mut Ctx) -> Res {
    if at(g, s).is_some() {
        tmp(g, s, "shield", 1);
    }
    Ok(())
}

// 11-123 Elsa - Ice Artisan
fn endless_winter(g: &mut Game, _s: Uid, p: u8, _c: &mut Ctx) -> Res {
    let t = choose_char(g, p, Side::Opp, |g, u| !g.c(u).exerted && strength(g, u) <= 3, None, true, None, false)?;
    if let Some(t) = t {
        exert(g, t)?;
    }
    Ok(())
}

fn endless_winter_loc(g: &mut Game, s: Uid, p: u8, c: &mut Ctx) -> Res {
    if let Some(u) = c.played {
        if g.c(u).d.ctype == CardType::Location {
            endless_winter(g, s, p, c)?;
        }
    }
    Ok(())
}

// 11-124 Scrooge McDuck - Ebenezer Scrooge
fn payment_due(g: &mut Game, _s: Uid, p: u8, _c: &mut Ctx) -> Res {
    let o = Game::opp(p);
    if g.pl(o).lore > 0 {
        lose(g, o, 1);
        draw(g, p, 1)?;
    }
    Ok(())
}

// 11-132 Lonely Grave
fn boost_targets(g: &Game, p: u8, exclude: Option<Uid>) -> Vec<Uid> {
    g.pl(p).play.iter().copied().filter(|&u| Some(u) != exclude && g.c(u).d.boost.is_some()).collect()
}

fn haunting_presence(g: &mut Game, s: Uid, p: u8, _c: &mut Ctx) -> Res {
    let opts = g.chars(p).into_vec();
    let Some(t) = choose(g, p, opts, "banish_own", false)? else { return Ok(()) };
    banish(g, t)?;
    let opts = boost_targets(g, p, None);
    if !opts.is_empty() {
        let dflt = max_by(&opts, |u| g.c(u).d.cost);
        let x = decide(g, p, "boost_target", &opts, dflt, false, AskInfo { uid: Some(s), ..Default::default() }).unwrap();
        g.put_under(x)?;
    }
    Ok(())
}

// 11-133 Kristoff's Lute
fn moment_of_inspiration(g: &mut Game, _s: Uid, p: u8, _c: &mut Ctx) -> Res {
    let Some(top) = reveal_top(g, p) else { return Ok(()) };
    let d = g.c(top).d;
    let cost = if d.ctype == CardType::Character { g.char_cost(p, top, d.cost) } else { g.other_cost(p, top) };
    if cost <= g.ink_available(p) {
        g.pay_ink(p, cost)?;
        play_free(g, p, Some(top))?;
        Ok(())
    } else {
        g.move_to(top, Zone::Discard)
    }
}

// 11-135 Graveyard of Christmas Future
fn new_arrival(g: &mut Game, s: Uid, p: u8, c: &mut Ctx) -> Res {
    if c.loc == Some(s) && c.player == Some(p) {
        g.put_under(s)?;
    }
    Ok(())
}

fn another_chance(g: &mut Game, s: Uid, _p: u8, _c: &mut Ctx) -> Res {
    if g.c(s).under.len() < 3 {
        return Ok(());
    }
    let under = std::mem::take(&mut g.cm(s).under);
    for u in under {
        g.move_to(u, Zone::Hand)?;
    }
    banish(g, s)
}

// 11-136 Beast's Castle
fn snowball_standoff(g: &mut Game, s: Uid, p: u8, c: &mut Ctx) -> Res {
    if let (Some(u), Some(t)) = (prev(c), c.target) {
        if g.c(u).at == s as i16 && is_char(g, t) {
            lore(g, p, 1);
        }
    }
    Ok(())
}

// 11-137 Roo
fn hopping_in(g: &mut Game, s: Uid, p: u8, _c: &mut Ctx) -> Res {
    let opts = boost_targets(g, p, Some(s));
    if opts.is_empty() {
        return Ok(());
    }
    let dflt = max_by(&opts, |u| g.c(u).d.cost);
    let t = decide(g, p, "boost_target", &opts, dflt, false, AskInfo { uid: Some(s), ..Default::default() }).unwrap();
    gn::leave_play(g, s, Zone::Discard, true)?;
    remove_val(&mut g.plm(p).play, s);
    let c = g.cm(s);
    c.zone = Zone::Under;
    c.exerted = false;
    c.damage = 0;
    c.at = NO_LOC;
    g.cm(t).under.push(s);
    gn::on_boost(g, t)
}

// 11-146 Jiminy Cricket
fn look_into_past(g: &mut Game, _s: Uid, p: u8, _c: &mut Ctx) -> Res {
    if let Some(x) = discard_pick(g, p, |_| true, "ink_from_hand", true, None) {
        to_ink(g, x, true)?;
    }
    Ok(())
}

// 11-150 Darkwing Duck
fn modern_marvel(g: &mut Game, s: Uid, p: u8, _c: &mut Ctx) -> Res {
    let its: Vec<Uid> = g.pl(p).discard.iter().copied().filter(|&u| g.c(u).d.ctype == CardType::Item).collect();
    if its.len() < 2 {
        return Ok(());
    }
    let dflt = min_by(&its, |u| g.c(u).d.cost);
    let info = AskInfo { uid: Some(s), ..Default::default() };
    let Some(cheap) = decide(g, p, "bottom_from_discard", &its, dflt, true, info) else { return Ok(()) };
    to_bottom(g, cheap)?;
    let opts: Vec<Uid> = g
        .pl(p)
        .discard
        .iter()
        .copied()
        .filter(|&u| g.c(u).d.ctype == CardType::Item && g.c(u).d.cost <= 5)
        .collect();
    let x = best_free(g, p, &opts, true);
    if x.is_some() {
        play_free(g, p, x)?;
    }
    Ok(())
}

// 11-152 Scrooge McDuck - Reformed Ebenezer
fn spreading_joy(g: &mut Game, s: Uid, p: u8, _c: &mut Ctx) -> Res {
    for u in g.chars(p) {
        if u != s && !g.pl(p).deck.is_empty() {
            g.put_under(u)?;
            until(g, u, "kw:ward", 1, p);
        }
    }
    Ok(())
}

// 11-154 Pete - Ghost of Christmas Future
fn foreboding_glance(g: &mut Game, s: Uid, p: u8, _c: &mut Ctx) -> Res {
    let n = g.c(s).under.len();
    let top: Vec<Uid> = g.pl(p).deck.iter().take(n).copied().collect();
    if top.is_empty() {
        return Ok(());
    }
    let info = AskInfo { allow_none: Some(false), ..Default::default() };
    let x = ab::py_or_first(g.ask_card_i(p, "look_take", &top, &info), &top);
    g.move_to(x, Zone::Hand)?;
    for &u in &top {
        if u != x {
            to_bottom(g, u)?;
        }
    }
    Ok(())
}

// 11-157 Morty Fieldmouse
fn holiday_spirit(g: &mut Game, s: Uid, _p: u8, c: &mut Ctx) -> Res {
    let Some(u) = prev(c) else { return Ok(()) };
    if u == s || !is_char(g, u) || g.c(s).used.has("once:holiday") {
        return Ok(());
    }
    g.cm(s).used.add("once:holiday");
    g.put_under(s)
}

fn got_under(g: &mut Game, s: Uid, _p: u8, _c: &mut Ctx) -> Res {
    tmp(g, s, "got_under", 1);
    Ok(())
}

fn under_len_if_self(g: &Game, s: Uid, u: Uid) -> i32 {
    if u == s {
        g.c(s).under.len() as i32
    } else {
        0
    }
}

pub static FNS: &[Entry] = &[
    ("custom_cards2._bottom_from_discard", Effect(bottom_from_discard)),
    ("custom_cards2._head_for_bridge", Effect(head_for_bridge)),
    ("custom_cards2._well_read", Effect(well_read)),
    ("custom_cards2._whatever_you_wish", Effect(whatever_you_wish)),
    ("custom_cards2._on_the_trail", Effect(on_the_trail)),
    ("custom_cards2._look_ahead", Effect(look_ahead)),
    ("custom_cards2._might_solve", Effect(might_solve)),
    ("custom_cards2._sudden_scare", Effect(sudden_scare)),
    ("custom_cards2._spooky_sight", Effect(spooky_sight)),
    ("custom_cards2._protect_and_serve", Effect(protect_and_serve)),
    ("custom_cards2._energy_capture", Effect(energy_capture)),
    ("custom_cards2._only_till_midnight", Effect(only_till_midnight)),
    ("custom_cards2._witching_hour", Effect(witching_hour)),
    ("custom_cards2._stunning_transformation", Effect(stunning_transformation)),
    ("custom_cards2._games_afoot", Effect(games_afoot)),
    ("custom_cards2._major_malfunction", Effect(major_malfunction)),
    ("custom_cards2._new_information", Effect(new_information)),
    ("custom_cards2._lunch_special", Effect(lunch_special)),
    ("custom_cards2._come_see", Effect(come_see)),
    ("custom_cards2._ive_got_you", Effect(ive_got_you)),
    ("custom_cards2._wisdom_of_willow", Effect(wisdom_of_willow)),
    ("custom_cards2._ohana", Effect(ohana)),
    ("custom_cards2._your_path", Effect(your_path)),
    ("custom_cards2._mystical_insight", Effect(mystical_insight)),
    ("custom_cards2._what_is_my_path", Effect(what_is_my_path)),
    ("custom_cards2._sorry_about_that", Effect(sorry_about_that)),
    ("custom_cards2._bottomless_pit", Effect(bottomless_pit)),
    ("custom_cards2._just_for_you", Effect(just_for_you)),
    ("custom_cards2._warm_heart", Effect(warm_heart)),
    ("custom_cards2._stroke_of_luck", Effect(stroke_of_luck)),
    ("custom_cards2._icy_blast", Effect(icy_blast)),
    ("custom_cards2._snowman", Effect(snowman)),
    ("custom_cards2._colors_of_the_wind", Effect(colors_of_the_wind)),
    ("custom_cards2._persistent_problem", Effect(persistent_problem)),
    ("custom_cards2._get_him", Effect(get_him)),
    ("custom_cards2._collateral_damage", Effect(collateral_damage)),
    ("custom_cards2._grave_outcome", Effect(grave_outcome)),
    ("custom_cards2._impressive_leaps", Effect(impressive_leaps)),
    ("custom_cards2._spirit_of_giving", Effect(spirit_of_giving)),
    ("custom_cards2._well_wishes", Effect(well_wishes)),
    ("custom_cards2._whos_comin", Effect(whos_comin)),
    ("custom_cards2._dynamic_maneuver", Effect(dynamic_maneuver)),
    ("custom_cards2._endless_winter", Effect(endless_winter)),
    ("custom_cards2._endless_winter_loc", Effect(endless_winter_loc)),
    ("custom_cards2._payment_due", Effect(payment_due)),
    ("custom_cards2._haunting_presence", Effect(haunting_presence)),
    ("custom_cards2._moment_of_inspiration", Effect(moment_of_inspiration)),
    ("custom_cards2._new_arrival", Effect(new_arrival)),
    ("custom_cards2._another_chance", Effect(another_chance)),
    ("custom_cards2._snowball_standoff", Effect(snowball_standoff)),
    ("custom_cards2._hopping_in", Effect(hopping_in)),
    ("custom_cards2._look_into_past", Effect(look_into_past)),
    ("custom_cards2._modern_marvel", Effect(modern_marvel)),
    ("custom_cards2._spreading_joy", Effect(spreading_joy)),
    ("custom_cards2._foreboding_glance", Effect(foreboding_glance)),
    ("custom_cards2._holiday_spirit", Effect(holiday_spirit)),
    ("custom_cards2._got_under", Effect(got_under)),
    // lambdas
    ("10-185:s.0.2", AFlag(|g, s, u, _c| u == s && my_turn(g, g.c(s).owner))),
    ("10-154:s.0.2", AFlag(|g, s, u, _c| g.c(s).exerted && g.c(u).owner != g.c(s).owner)),
    (
        "10-157:act0.cost.can",
        Can(|g, u| g.pl(g.c(u).owner).discard.iter().any(|&x| g.c(x).d.ctype == CardType::Item)),
    ),
    ("10-185:s.1.2", AFlag(|g, s, u, _c| u != s && g.c(u).owner == g.c(s).owner && is_char(g, u))),
    ("10-189:s.0.2", AFlag(|g, _s, _u, _c| g.pl(g.active).challenged_turn >= 1)),
    (
        "10-202:s.0.2",
        Stat(|g, s, u| {
            let o = g.c(s).owner;
            if u == s && g.chars(o).iter().any(|&x| g.c(x).at == s as i16) {
                locations(g, o).len() as i32 - 1
            } else {
                0
            }
        }),
    ),
    (
        "10-202:s.1.1",
        CostFn(|g, s, u, p| {
            if p == g.c(s).owner
                && g.c(u).d.ctype == CardType::Location
                && g.chars(p).iter().any(|&x| g.c(x).at == s as i16)
            {
                -1
            } else {
                0
            }
        }),
    ),
    (
        "11-16:play0.effects.0.1",
        Effect(|g, _s, p, _c| opp_reveals_discards(g, p, |d| d.ctype != CardType::Character).map(|_| ())),
    ),
    ("11-21:act0.cost.can", Can(|g, u| g.chars(g.c(u).owner).iter().any(|&x| g.c(x).damage != 0))),
    ("11-45:s.0.1", CostSelf(|g, _u, _p| -(g.all_chars().iter().filter(|&&x| g.c(x).exerted).count() as i32))),
    ("11-50:s.0.1", ShiftFn(|g, _u, base| if g.left_discard_turn != 0 { Some(0) } else { base })),
    (
        "11-51:play0.effects.0.1",
        Effect(|g, s, p, c| {
            if g.chars(p).iter().any(|&u| named(g.c(u).d, "Anna")) {
                bottom_from_discard(g, s, p, c)?;
            }
            Ok(())
        }),
    ),
    (
        "11-69:quest0.effects.0.1",
        Effect(|g, s, p, _c| {
            lore(g, p, strength(g, s).min(6));
            Ok(())
        }),
    ),
    (
        "11-85:play0.effects.0.1",
        Effect(|g, _s, p, _c| {
            let o = Game::opp(p);
            for u in g.pl(o).hand.clone() {
                g.plm(o).known_hand.add(u);
            }
            Ok(())
        }),
    ),
    ("11-91:play0.effects.0.1", Effect(|g, _s, p, _c| discard_own(g, Game::opp(p), 1, |_| true).map(|_| ()))),
    (
        "11-91:leaves_play0.effects.0.1",
        Effect(|g, _s, p, _c| discard_own(g, Game::opp(p), 1, |_| true).map(|_| ())),
    ),
    (
        "11-102:s.0.2",
        Stat(|g, s, u| (u == s && here(g, s).iter().any(|&x| ab::has_evasive(g, x))) as i32),
    ),
    ("11-104:s.0.2", Stat(under_len_if_self)),
    ("11-104:s.1.2", Stat(under_len_if_self)),
    ("11-112:s.0.2", AFlag(|g, s, u, _c| g.c(u).owner == g.c(s).owner)),
    ("11-126:f.cant_quest.1", Cond(|g, s, _c| g.c(s).tmp.get("got_under") == 0)),
    ("11-126:f.cant_challenge.1", Cond(|g, s, _c| g.c(s).tmp.get("got_under") == 0)),
    (
        "11-132:act0.cost.can",
        Can(|g, u| {
            let o = g.c(u).owner;
            !g.chars(o).is_empty() && !boost_targets(g, o, None).is_empty()
        }),
    ),
    ("11-134:s.0.2", Stat(under_len_if_self)),
    ("11-134:s.1.2", Stat(under_len_if_self)),
    ("11-137:act0.cost.can", Can(|g, u| !boost_targets(g, g.c(u).owner, Some(u)).is_empty())),
    ("11-148:s.0.1", CostSelf(|g, _u, p| -(g.pl(p).inkwell.len() as i32))),
];

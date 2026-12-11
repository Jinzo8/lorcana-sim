//! Port of lorcana/custom_cards4.py (Core sets 12-13).

use super::kit::*;
use super::{Entry, Native::*};
use crate::abilities as ab;
use crate::cards::{CardDef, CardType};
use crate::game::Game;
use crate::generic::{self as gn, AuraCtx, Ctx};
use crate::policy::AskInfo;
use crate::state::{Res, Uid, Zone};

fn is_char(g: &Game, u: Uid) -> bool {
    g.c(u).d.ctype == CardType::Character
}

fn fx(g: &Game, p: u8, name: &str) -> bool {
    g.turn_fx.iter().any(|&(q, n)| q == p && n == name)
}

fn own_healed(g: &Game, p: u8, c: &Ctx) -> bool {
    matches!(prev(c), Some(u) if g.c(u).owner == p && is_char(g, u))
}

fn look2_one_hand(g: &mut Game, p: u8, ink_other: bool) -> Res {
    let top: Vec<Uid> = g.pl(p).deck.iter().take(2).copied().collect();
    if top.is_empty() {
        return Ok(());
    }
    let info = AskInfo { allow_none: Some(false), ..Default::default() };
    let x = ab::py_or_first(g.ask_card_i(p, "look_take", &top, &info), &top);
    g.move_to(x, Zone::Hand)?;
    for &u in &top {
        if u != x {
            if ink_other {
                to_ink(g, u, true)?;
            } else {
                to_bottom(g, u)?;
            }
        }
    }
    Ok(())
}

fn free_from_hand(g: &mut Game, p: u8, pred: impl Fn(&CardDef) -> bool, may: bool) -> Res<Option<Uid>> {
    let opts: Vec<Uid> = g.pl(p).hand.iter().copied().filter(|&u| pred(g.c(u).d)).collect();
    let x = best_free(g, p, &opts, may);
    if x.is_some() {
        play_free(g, p, x)?;
    }
    Ok(x)
}

/// 'This character may enter play exerted to ...': do it when worth says so.
fn enter_exerted_for(g: &mut Game, s: Uid, worth: impl Fn(&Game) -> bool) -> bool {
    if g.c(s).exerted || !worth(g) {
        return false;
    }
    g.cm(s).exerted = true;
    true
}

// 12-123 Hercules - Young Rescuer
fn heroic_sacrifice(g: &mut Game, s: Uid, p: u8, _c: &mut Ctx) -> Res {
    if g.pl(p).discard.is_empty() {
        return Ok(());
    }
    // "you may discard your hand": the fixed rule (default) only does it with at most 1 card in hand
    let dflt = g.pl(p).hand.len() <= 1;
    if !decide_yes(g, p, "may_hoisted", dflt, AskInfo { uid: Some(s), effect: Some("discard_hand"), ..Default::default() }) {
        return Ok(());
    }
    for u in g.pl(p).hand.clone() {
        g.move_to(u, Zone::Discard)?;
    }
    discard_to_hand(g, p, |_| true)?;
    Ok(())
}

// 12-126 Sid Phillips
fn double_prizes(g: &mut Game, _s: Uid, p: u8, c: &mut Ctx) -> Res {
    if let Some(u) = prev(c) {
        if my_turn(g, p) && is_char(g, u) && g.c(u).d.has_class("Toy") {
            lore(g, p, 2);
        }
    }
    Ok(())
}

// 12-130 Firefly Swarm
fn firefly_swarm(g: &mut Game, _s: Uid, p: u8, _c: &mut Ctx) -> Res {
    let t = if g.pl(p).discarded_turn >= 2 {
        choose_char(g, p, Side::Opp, |_, _| true, Some("banish"), false, None, false)?
    } else {
        choose_char(g, p, Side::Opp, |g, u| strength(g, u) <= 2, Some("banish"), false, None, false)?
    };
    if let Some(t) = t {
        banish(g, t)?;
    }
    Ok(())
}

// 12-132 Hero Work
fn hero_work(g: &mut Game, _s: Uid, p: u8, _c: &mut Ctx) -> Res {
    for u in g.chars(p) {
        tmp(g, u, "str", 1);
        if ab::has_class(g, u, "Hero") {
            g.cm(u).tmp.set("ch_drain", 1);
        }
    }
    Ok(())
}

// 12-150 Zipper
fn buzzing(g: &mut Game, s: Uid, p: u8, _c: &mut Ctx) -> Res {
    let opts: Vec<Uid> = g.chars(p).into_iter().filter(|&u| u != s && !g.c(u).exerted).collect();
    if !opts.is_empty() {
        let dflt = max_by(&opts, |u| strength(g, u));
        let t = decide(g, p, "buff", &opts, dflt, false, AskInfo { uid: Some(s), effect: Some("mods"), ..Default::default() }).unwrap();
        let n = willpower(g, s);
        tmp(g, t, "str", n);
    }
    Ok(())
}

// 12-153 Isabela Madrigal
fn feel_better(g: &mut Game, s: Uid, p: u8, _c: &mut Ctx) -> Res {
    let room = willpower(g, s) - g.c(s).damage - 1;
    let opts: Vec<Uid> =
        g.chars(p).into_iter().filter(|&u| u != s && 0 < g.c(u).damage && g.c(u).damage <= room).collect();
    if !opts.is_empty() {
        let dflt = max_by(&opts, |u| g.c(u).damage);
        let info = AskInfo { uid: Some(s), effect: Some("move_damage_from"), ..Default::default() };
        let t = decide(g, p, "heal", &opts, dflt, false, info).unwrap();
        let n = g.c(t).damage;
        g.cm(t).damage = 0;
        g.put_damage(s, n);
    }
    Ok(())
}

// 12-154 Bruno Madrigal - Oasis Oracle
fn find_that_vision(g: &mut Game, s: Uid, p: u8, c: &mut Ctx) -> Res {
    if own_healed(g, p, c) && my_turn(g, p) && !g.c(s).used.has("once:vision") {
        g.cm(s).used.add("once:vision");
        look2_one_hand(g, p, false)?;
    }
    Ok(())
}

// 12-156 Bruno Madrigal - Seeing the Future
fn change_outcome(g: &mut Game, _s: Uid, p: u8, _c: &mut Ctx) -> Res {
    let o = Game::opp(p);
    if let Some(top) = reveal_top(g, o) {
        if g.c(top).d.cost <= g.pl(o).inkwell.len() as i32 + 1 {
            to_bottom(g, top)?;
        }
    }
    Ok(())
}

// 12-160 Kida
fn flood_of_power(g: &mut Game, _s: Uid, p: u8, _c: &mut Ctx) -> Res {
    for q in [p, Game::opp(p)] {
        let mut pool = g.pl(q).discard.clone();
        pool.sort_by_key(|&u| g.c(u).d.cost);
        pool.truncate(5);
        for u in pool {
            to_ink(g, u, true)?;
        }
    }
    Ok(())
}

// 12-163 What Else Can I Do?
fn what_else(g: &mut Game, _s: Uid, p: u8, _c: &mut Ctx) -> Res {
    look2_one_hand(g, p, true)?;
    if !g.singers.is_empty() {
        for u in g.chars(p) {
            until(g, u, "kw:ward", 1, p);
        }
    }
    Ok(())
}

// 12-164 Escape Plan
fn escape_plan(g: &mut Game, _s: Uid, p: u8, _c: &mut Ctx) -> Res {
    for q in [p, Game::opp(p)] {
        let mut v = g.chars(q);
        sort_by_f(&mut v, |x| char_val(g, x));
        v.truncate(2);
        for u in v {
            gn::leave_play(g, u, Zone::Inkwell, true)?;
            to_ink(g, u, true)?;
        }
    }
    Ok(())
}

// 12-169 Shepherd's Journal
fn margin_notes(g: &mut Game, _s: Uid, p: u8, _c: &mut Ctx) -> Res {
    if let Some(top) = reveal_top(g, p) {
        if g.c(top).d.cost > g.pl(p).inkwell.len() as i32 + 3 {
            g.move_to(top, Zone::Discard)?;
        }
    }
    Ok(())
}

// 12-172 Syndrome - Out for Revenge
fn monologuing(g: &mut Game, _s: Uid, p: u8, _c: &mut Ctx) -> Res {
    discard_to_hand(g, p, |d| d.ctype == CardType::Character && d.has_class("Robot"))?;
    let opts: Vec<Uid> = g
        .pl(p)
        .hand
        .iter()
        .copied()
        .filter(|&u| is_char(g, u) && g.c(u).d.has_class("Robot") && g.c(u).d.cost <= 8)
        .collect();
    let x = best_free(g, p, &opts, true);
    if x.is_some() {
        play_free(g, p, x)?;
    }
    Ok(())
}

// 12-181 Lord Macintosh
fn tough_it_out(g: &mut Game, s: Uid, p: u8, _c: &mut Ctx) -> Res {
    let others: Vec<Uid> = g.chars(p).into_iter().filter(|&u| u != s).collect();
    if !others.is_empty() && enter_exerted_for(g, s, |g| others.iter().any(|&u| g.c(u).exerted)) {
        let dflt = max_by(&others, |u| char_val(g, u));
        let t = decide(g, p, "buff", &others, dflt, false, AskInfo { uid: Some(s), effect: Some("mods"), ..Default::default() }).unwrap();
        until(g, t, "kw:resist", 2, p);
    }
    Ok(())
}

// 12-186 Lord Dingwall
fn fightin_talk(g: &mut Game, s: Uid, p: u8, _c: &mut Ctx) -> Res {
    let rdy: Vec<Uid> =
        g.chars(p).into_iter().filter(|&u| u != s && !g.c(u).exerted && g.can_challenge_now(u)).collect();
    if !rdy.is_empty() && !g.chars(Game::opp(p)).is_empty() && enter_exerted_for(g, s, |_| true) {
        let dflt = max_by(&rdy, |u| strength(g, u));
        let t = decide(g, p, "buff", &rdy, dflt, false, AskInfo { uid: Some(s), effect: Some("mods"), ..Default::default() }).unwrap();
        tmp(g, t, "kw:challenger", 3);
    }
    Ok(())
}

// 12-191 Merida - Formidable Archer
fn steady_aim(g: &mut Game, s: Uid, p: u8, c: &mut Ctx) -> Res {
    let (Some(src), Some(u)) = (c.source, prev(c)) else { return Ok(()) };
    if g.c(src).owner != p || g.c(src).d.ctype != CardType::Action || g.c(u).owner == p {
        return Ok(());
    }
    damage(g, u, 2, Some(s))?;
    Ok(())
}

// 12-194 Fergus
fn just_the_spot(g: &mut Game, s: Uid, p: u8, c: &mut Ctx) -> Res {
    if prev(c) != Some(s) || !my_turn(g, p) {
        return Ok(());
    }
    let mut pool = g.pl(p).hand.clone();
    pool.extend(g.pl(p).discard.iter().copied());
    let opts: Vec<Uid> =
        pool.into_iter().filter(|&u| g.c(u).d.ctype == CardType::Location && g.c(u).d.cost <= 4).collect();
    let x = best_free(g, p, &opts, true);
    if x.is_some() {
        play_free(g, p, x)?;
    }
    Ok(())
}

fn hold_fast(g: &mut Game, s: Uid, p: u8, c: &mut Ctx) -> Res {
    let Some(u) = prev(c) else { return Ok(()) };
    if at(g, s).is_none() || !c.in_challenge || g.c(u).d.ctype != CardType::Location {
        return Ok(());
    }
    if let Some(t) = choose_any(g, p, Side::Opp, true)? {
        damage(g, t, 4, Some(s))?;
    }
    Ok(())
}

// 12-195 Mrs. Incredible
fn regroup(g: &mut Game, s: Uid, p: u8, c: &mut Ctx) -> Res {
    let Some(u) = prev(c) else { return Ok(()) };
    if u == s || !my_turn(g, p) || !c.in_challenge || !is_char(g, u) {
        return Ok(());
    }
    let opts: Vec<Uid> =
        g.chars(p).into_iter().filter(|&x| g.c(x).exerted && ab::has_class(g, x, "Super")).collect();
    if let Some(t) = choose(g, p, opts, "ready_target", true)? {
        ready(g, t);
        cant(g, t, "quest", None);
    }
    Ok(())
}

// 12-199 Touch the Sky
fn touch_the_sky(g: &mut Game, s: Uid, p: u8, _c: &mut Ctx) -> Res {
    let loc = best_location(g, p);
    let mine = g.chars(p);
    let Some(loc) = loc else { return Ok(()) };
    if mine.is_empty() {
        return Ok(());
    }
    let dflt = max_by(&mine, |x| (g.c(x).at != loc as i16, g.c(x).d.lore));
    let u = decide(g, p, "move_to_location", &mine, dflt, false, AskInfo { uid: Some(s), ..Default::default() }).unwrap();
    move_to_loc(g, u, loc)?;
    let n = ab::lore_value(g, loc);
    draw(g, p, n.max(0) as usize)
}

// 12-201 Syndrome's Remote
fn learn_from_losses(g: &mut Game, s: Uid, p: u8, c: &mut Ctx) -> Res {
    let Some(u) = prev(c) else { return Ok(()) };
    if !is_char(g, u) || !ab::has_class(g, u, "Robot") || g.c(s).zone != Zone::Play {
        return Ok(());
    }
    if g.pl(p).hand.len() <= 1 {
        banish(g, s)?;
        for x in g.pl(p).hand.clone() {
            g.move_to(x, Zone::Discard)?;
        }
        draw(g, p, 2)?;
    }
    Ok(())
}

// 12-204 The Island of Nomanisan
fn cheap_shot(g: &mut Game, s: Uid, p: u8, c: &mut Ctx) -> Res {
    let Some(by) = c.by else { return Ok(()) };
    if !c.in_challenge || g.c(by).zone != Zone::Play || g.c(by).at != s as i16 {
        return Ok(());
    }
    if g.c(by).owner != p || !my_turn(g, p) || g.c(s).used.has("once:cheap") {
        return Ok(());
    }
    g.cm(s).used.add("once:cheap");
    if let Some(t) = choose_any(g, p, Side::Opp, true)? {
        damage(g, t, 2, Some(s))?;
    }
    Ok(())
}

// 13-1 Woody / 13-77 Buzz Lightyear
fn hang_on(g: &mut Game, s: Uid, p: u8, typ: CardType) -> Res {
    let both = g.chars(p).iter().any(|&u| u != s && ab::has_class(g, u, "Toy"));
    let ok = move |d: &CardDef| d.ctype == typ && d.cost <= 2;
    if both {
        discard_to_hand(g, p, ok)?;
        free_from_hand(g, p, ok, true)?;
    } else if g.pl(p).hand.iter().any(|&u| ok(g.c(u).d)) {
        free_from_hand(g, p, ok, true)?;
    } else {
        discard_to_hand(g, p, ok)?;
    }
    Ok(())
}

// 13-13 Woody - Town Sheriff
fn move_along(g: &mut Game, _s: Uid, p: u8, _c: &mut Ctx) -> Res {
    if let Some(t) = choose_any(g, p, Side::Opp, false)? {
        until(g, t, "cant_challenge", 1, p);
        until(g, t, "must_quest", 1, p);
    }
    Ok(())
}

// 13-14 Abby Park
fn rock_the_mic(g: &mut Game, s: Uid, _p: u8, _c: &mut Ctx) -> Res {
    if g.c(s).exerted && !g.c(s).used.has("once:mic") {
        g.cm(s).used.add("once:mic");
        ready(g, s);
        cant(g, s, "quest", None);
        cant(g, s, "challenge", None);
    }
    Ok(())
}

// 13-25 Mirabel Madrigal
fn miraculous_protection(g: &mut Game, _s: Uid, p: u8, c: &mut Ctx) -> Res {
    if !own_healed(g, p, c) {
        return Ok(());
    }
    let u = prev(c).unwrap();
    if g.c(u).zone == Zone::Play && g.c(u).exerted && !my_turn(g, p) {
        ready(g, u);
        cant(g, u, "quest", None);
        cant(g, u, "challenge", None);
    }
    Ok(())
}

// 13-27 Pocahontas & Meeko
fn welcome_return(g: &mut Game, s: Uid, p: u8, _c: &mut Ctx) -> Res {
    let opts: Vec<Uid> =
        g.chars(p).into_iter().filter(|&u| u != s && g.c(u).d.cost == 1 && g.c(u).exerted).collect();
    if let Some(&x) = opts.first() {
        to_hand(g, x)?;
        free_from_hand(g, p, |d| d.ctype == CardType::Character && d.cost == 1, true)?;
    }
    Ok(())
}

// 13-28 Woody & Buzz Lightyear
fn to_infinity(g: &mut Game, _s: Uid, p: u8, _c: &mut Ctx) -> Res {
    let n = g.pl(Game::opp(p)).hand.len() as i32 - g.pl(p).hand.len() as i32;
    if n > 0 {
        draw(g, p, n as usize)?;
    }
    Ok(())
}

// 13-29 Sulley & Boo
fn power_of_friendship(g: &mut Game, s: Uid, p: u8, _c: &mut Ctx) -> Res {
    let under = match &g.banish_info {
        Some(bi) if bi.0 == s => bi.1.clone(),
        _ => return Ok(()),
    };
    for u in under {
        if g.c(u).zone == Zone::Discard && is_char(g, u) {
            play_free(g, p, Some(u))?;
        }
    }
    Ok(())
}

// 13-33 I'm Never Not by Your Side
fn never_not(g: &mut Game, _s: Uid, p: u8, _c: &mut Ctx) -> Res {
    let mut left = 4;
    let mut v = g.chars(p);
    v.sort_by_key(|&x| -g.c(x).damage);
    for u in v {
        if left <= 0 {
            break;
        }
        let n = left.min(g.c(u).damage);
        if n != 0 {
            g.heal(u, n)?;
            left -= n;
            lore(g, p, n);
        }
    }
    Ok(())
}

// 13-36 Powhatan's Staff
fn staff_arm(g: &mut Game, s: Uid, _p: u8, _c: &mut Ctx) -> Res {
    g.cm(s).tmp.set("staff", 1);
    Ok(())
}

fn staff_apply(g: &mut Game, s: Uid, p: u8, c: &mut Ctx) -> Res {
    let Some(u) = c.played else { return Ok(()) };
    if g.c(s).tmp.get("staff") != 0 && g.c(u).zone == Zone::Play && is_char(g, u) {
        g.cm(s).tmp.set("staff", 0);
        g.cm(u).exerted = true;
        until(g, u, "kw:bodyguard", 1, p);
    }
    Ok(())
}

// 13-44 / 13-49 / 13-53
fn newfound_confidence(g: &mut Game, _s: Uid, p: u8, c: &mut Ctx) -> Res {
    if let Some(u) = prev(c) {
        until(g, u, "kw:evasive", 1, p);
    }
    Ok(())
}

fn youre_grounded(g: &mut Game, _s: Uid, p: u8, _c: &mut Ctx) -> Res {
    if let Some(t) = choose_char(g, p, Side::Opp, |g, u| g.c(u).exerted, None, false, None, false)? {
        let o = g.c(t).owner;
        until(g, t, "cant_ready", 1, o);
    }
    Ok(())
}

// 13-50 Merida - Wisp Conjurer
fn focused_energy(g: &mut Game, s: Uid, p: u8, _c: &mut Ctx) -> Res {
    if g.pl(p).hand.len() <= 3 && enter_exerted_for(g, s, |_| true) {
        draw(g, p, 1)?;
    }
    Ok(())
}

fn beckon(g: &mut Game, _s: Uid, p: u8, c: &mut Ctx) -> Res {
    if let Some(u) = c.played {
        if my_turn(g, p) && g.c(u).zone == Zone::Play && is_char(g, u) && g.c(u).exerted {
            draw(g, p, 1)?;
        }
    }
    Ok(())
}

// 13-51 Mrs. Incredible - Created by the Vine
fn torrent(g: &mut Game, _s: Uid, p: u8, _c: &mut Ctx) -> Res {
    if g.pl(p).hand.iter().any(|&u| g.c(u).d.shift.is_some()) {
        g.plm(p).discounts.push(1);
    }
    Ok(())
}

// 13-61 Christopher Robin
fn magical_summons(g: &mut Game, s: Uid, p: u8, _c: &mut Ctx) -> Res {
    let opts: Vec<Uid> = g
        .pl(p)
        .deck
        .iter()
        .copied()
        .filter(|&u| g.c(u).d.has_class("Hunny") || g.c(u).d.name.contains("Hunny"))
        .collect();
    if !opts.is_empty() {
        let dflt = max_by(&opts, |u| g.c(u).d.cost);
        let x = decide(g, p, "look_take", &opts, dflt, false, AskInfo { uid: Some(s), ..Default::default() }).unwrap();
        g.move_to(x, Zone::Hand)?;
        let Game { rng, players, .. } = &mut *g;
        rng.shuffle(&mut players[p as usize].deck);
            players[p as usize].known_bottom.clear();
            players[p as usize].known_top.clear();
    }
    Ok(())
}

// 13-62 Winnie the Pooh & Piglet
fn ink_types(g: &Game, p: u8) -> i32 {
    let mut m = 0u8;
    for u in g.chars(p) {
        m |= g.c(u).d.colors;
    }
    m.count_ones() as i32
}

// 13-63 Maleficent & Diablo
fn discard_chars(g: &Game, p: u8) -> Vec<Uid> {
    g.pl(p).discard.iter().copied().filter(|&x| is_char(g, x)).collect()
}

fn fools_pay(g: &mut Game, _s: Uid, p: u8, c: &mut Ctx) -> Res {
    if !c.shifted {
        return Ok(());
    }
    let chars = discard_chars(g, p);
    if chars.len() >= 5 {
        for &u in chars.iter().take(5) {
            to_bottom(g, u)?;
        }
    }
    Ok(())
}

fn ravens_call(g: &mut Game, s: Uid, p: u8, c: &mut Ctx) -> Res {
    if prev(c) == Some(s) && my_turn(g, p) {
        draw(g, p, 1)?;
    }
    Ok(())
}

// 13-67 One and Only
fn one_and_only(g: &mut Game, _s: Uid, p: u8, _c: &mut Ctx) -> Res {
    let mut names: Vec<(&'static str, Vec<Uid>)> = vec![];
    for u in g.all_chars() {
        let n = g.c(u).d.name;
        match names.iter_mut().find(|x| x.0 == n) {
            Some(x) => x.1.push(u),
            None => names.push((n, vec![u])),
        }
    }
    let sign_opp = |g: &Game, u: Uid| if g.c(u).owner != p { 1.0 } else { -1.0 };
    let sign_own = |g: &Game, u: Uid| if g.c(u).owner == p { 1.0 } else { -1.0 };
    let mut best: Option<Uid> = None;
    let mut best_v = 0.0f64;
    for (_, us) in &names {
        let mut v = 0.0f64;
        for &u in us {
            v += char_val(g, u) * sign_opp(g, u);
        }
        let keep = max_by(us, |u| char_val(g, u) * sign_own(g, u)).unwrap();
        v -= char_val(g, keep) * sign_opp(g, keep);
        if us.len() > 1 && v > best_v {
            best = Some(keep);
            best_v = v;
        }
    }
    let Some(best) = best else { return Ok(()) };
    let bn = g.c(best).d.name;
    let group = names.iter().find(|x| x.0 == bn).unwrap().1.clone();
    for u in group {
        if u != best {
            banish(g, u)?;
        }
    }
    Ok(())
}

// 13-69 Narrow Escape
fn narrow_escape(g: &mut Game, _s: Uid, p: u8, _c: &mut Ctx) -> Res {
    let o = Game::opp(p);
    let opts: Vec<Uid> = g.pl(o).play.iter().copied().filter(|&u| g.c(u).d.cost <= 2).collect();
    let mut opts = ab::choosable(g, p, opts);
    opts.sort_by_key(|&u| -g.c(u).d.cost);
    opts.truncate(2);
    for u in opts {
        to_hand(g, u)?;
    }
    Ok(())
}

// 13-70 Broken Pod
fn renewal(g: &mut Game, _s: Uid, p: u8, _c: &mut Ctx) -> Res {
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

// 13-72 Source of the Vine
fn siphon(g: &mut Game, _s: Uid, p: u8, c: &mut Ctx) -> Res {
    let Some(q) = c.player else { return Ok(()) };
    if q == p {
        return Ok(());
    }
    if g.ink_available(q) >= 1 && g.pl(p).lore < 18 {
        g.pay_ink(q, 1)?;
    } else {
        lore(g, p, 1);
    }
    Ok(())
}

// 13-74 Carl Fredricksen
fn ellie_used(g: &mut Game, s: Uid, _p: u8, c: &mut Ctx) -> Res {
    if let Some(u) = c.played {
        if named(g.c(u).d, "Ellie Fredricksen") {
            g.cm(s).tmp.set("ellie", 0);
        }
    }
    Ok(())
}

fn robot_here(g: &Game, s: Uid, u: Uid) -> i32 {
    (g.c(u).at == s as i16 && ab::has_class(g, u, "Robot")) as i32
}

pub static FNS: &[Entry] = &[
    ("custom_cards4._heroic_sacrifice", Effect(heroic_sacrifice)),
    ("custom_cards4._double_prizes", Effect(double_prizes)),
    ("custom_cards4._firefly_swarm", Effect(firefly_swarm)),
    ("custom_cards4._hero_work", Effect(hero_work)),
    ("custom_cards4._buzzing", Effect(buzzing)),
    ("custom_cards4._feel_better", Effect(feel_better)),
    ("custom_cards4._find_that_vision", Effect(find_that_vision)),
    ("custom_cards4._change_outcome", Effect(change_outcome)),
    ("custom_cards4._flood_of_power", Effect(flood_of_power)),
    ("custom_cards4._what_else", Effect(what_else)),
    ("custom_cards4._escape_plan", Effect(escape_plan)),
    ("custom_cards4._margin_notes", Effect(margin_notes)),
    ("custom_cards4._monologuing", Effect(monologuing)),
    ("custom_cards4._tough_it_out", Effect(tough_it_out)),
    ("custom_cards4._fightin_talk", Effect(fightin_talk)),
    ("custom_cards4._steady_aim", Effect(steady_aim)),
    ("custom_cards4._just_the_spot", Effect(just_the_spot)),
    ("custom_cards4._hold_fast", Effect(hold_fast)),
    ("custom_cards4._regroup", Effect(regroup)),
    ("custom_cards4._touch_the_sky", Effect(touch_the_sky)),
    ("custom_cards4._learn_from_losses", Effect(learn_from_losses)),
    ("custom_cards4._cheap_shot", Effect(cheap_shot)),
    ("custom_cards4._move_along", Effect(move_along)),
    ("custom_cards4._rock_the_mic", Effect(rock_the_mic)),
    ("custom_cards4._miraculous_protection", Effect(miraculous_protection)),
    ("custom_cards4._welcome_return", Effect(welcome_return)),
    ("custom_cards4._to_infinity", Effect(to_infinity)),
    ("custom_cards4._power_of_friendship", Effect(power_of_friendship)),
    ("custom_cards4._never_not", Effect(never_not)),
    ("custom_cards4._staff_arm", Effect(staff_arm)),
    ("custom_cards4._staff_apply", Effect(staff_apply)),
    ("custom_cards4._newfound_confidence", Effect(newfound_confidence)),
    ("custom_cards4._youre_grounded", Effect(youre_grounded)),
    ("custom_cards4._focused_energy", Effect(focused_energy)),
    ("custom_cards4._beckon", Effect(beckon)),
    ("custom_cards4._torrent", Effect(torrent)),
    ("custom_cards4._magical_summons", Effect(magical_summons)),
    ("custom_cards4._fools_pay", Effect(fools_pay)),
    ("custom_cards4._ravens_call", Effect(ravens_call)),
    ("custom_cards4._one_and_only", Effect(one_and_only)),
    ("custom_cards4._narrow_escape", Effect(narrow_escape)),
    ("custom_cards4._renewal", Effect(renewal)),
    ("custom_cards4._siphon", Effect(siphon)),
    ("custom_cards4._ellie_used", Effect(ellie_used)),
    // lambdas
    ("12-164:s.0.1", PlayIf(|g, _u, p| g.pl(p).discarded_turn >= 2)),
    (
        "12-166:act0.effects.0.1",
        Effect(|g, _s, p, _c| {
            lore(g, p, 1);
            Ok(())
        }),
    ),
    ("12-166:act0.cost.can", Can(|g, _u| fx(g, 0, "healed") || fx(g, 1, "healed"))),
    (
        "12-169:act0.effects.0.1",
        Effect(|g, _s, p, _c| discard_to_hand(g, p, |d| d.ctype == CardType::Item).map(|_| ())),
    ),
    (
        "12-169:act0.cost.can",
        Can(|g, u| g.pl(g.c(u).owner).discard.iter().any(|&x| g.c(x).d.ctype == CardType::Item)),
    ),
    (
        "12-193:s.0.2",
        AFlag(|g, s, u, c| {
            let o = g.c(s).owner;
            let p = match c {
                Some(AuraCtx::Player(q)) => Some(q),
                Some(AuraCtx::Attacker(a)) => Some(a),
                None => None,
            };
            p != Some(o)
                && g.pl(o).hand.is_empty()
                && g.c(u).d.ctype == CardType::Action
                && g.c(u).d.cost >= 4
        }),
    ),
    (
        "12-196:s.1.2",
        AFlag(|g, s, u, _c| g.c(s).exerted && g.c(u).owner == g.c(s).owner && ab::has_class(g, u, "Villain")),
    ),
    (
        "12-198:action0.effects.0.1",
        Effect(|g, _s, p, _c| {
            if fx(g, Game::opp(p), "ch_banished") {
                draw(g, p, 2)?;
            }
            Ok(())
        }),
    ),
    (
        "12-202:s.0.1",
        CostSelf(|g, u, p| {
            if g.chars(p).iter().any(|&x| named(g.c(x).d, "Fat Cat")) {
                -g.c(u).d.cost
            } else {
                0
            }
        }),
    ),
    (
        "12-202:s.1.2",
        AFlag(|g, s, u, c| {
            let att = match c {
                Some(AuraCtx::Attacker(a)) => Some(a),
                Some(AuraCtx::Player(q)) => Some(q),
                None => None,
            };
            matches!(att, Some(a) if g.c(u).owner == g.c(s).owner
                && g.c(u).d.ctype == CardType::Location && g.c(a).d.cost <= 2)
        }),
    ),
    ("12-204:s.0.2", Stat(robot_here)),
    ("12-204:s.1.2", Stat(robot_here)),
    ("13-1:play0.effects.0.1", Effect(|g, s, p, _c| hang_on(g, s, p, CardType::Character))),
    (
        "13-12:play0.effects.0.1",
        Effect(|g, _s, p, _c| {
            free_from_hand(g, p, |d| d.ctype == CardType::Character && d.cost == 1, true).map(|_| ())
        }),
    ),
    (
        "13-17:ev:sing0.effects.0.1",
        Effect(|g, s, p, c| {
            if prev(c) == Some(s) && c.together {
                draw(g, p, 1)?;
            }
            Ok(())
        }),
    ),
    (
        "13-19:f.cant_be_challenged.1",
        Cond(|g, s, _c| g.chars(g.c(s).owner).iter().any(|&u| named(g.c(u).d, "Sulley") && g.c(u).exerted)),
    ),
    ("13-22:f.play_from_discard.1", Cond(|g, s, _c| g.c(s).exerted)),
    (
        "13-30:ev:heal0.effects.0.1",
        Effect(|g, s, p, c| {
            if own_healed(g, p, c) && my_turn(g, p) && !g.c(s).used.has("once:fb") {
                g.cm(s).used.add("once:fb");
                ink_top(g, p, true)?;
            }
            Ok(())
        }),
    ),
    (
        "13-32:action0.effects.0.1",
        Effect(|g, _s, p, _c| {
            draw(g, p, 2)?;
            draw(g, Game::opp(p), 2)
        }),
    ),
    ("13-43:quest0.effects.0.1", Effect(|g, s, _p, _c| banish(g, s))),
    (
        "13-53:ev:shifted_on0.effects.0.1",
        Effect(|g, _s, p, _c| {
            lore(g, p, 1);
            Ok(())
        }),
    ),
    (
        "13-55:play0.effects.0.1",
        Effect(|g, _s, p, _c| {
            lore(g, p, 1);
            Ok(())
        }),
    ),
    (
        "13-55:you_play0.effects.0.1",
        Effect(|g, _s, p, _c| {
            lore(g, p, 1);
            Ok(())
        }),
    ),
    ("13-62:s.0.2", Stat(|g, s, u| if u == s { ink_types(g, g.c(s).owner) } else { 0 })),
    ("13-63:s.0.1", ShiftFn(|g, u, base| if discard_chars(g, g.c(u).owner).len() >= 5 { Some(0) } else { base })),
    ("13-65:action0.effects.0.1", Effect(|g, _s, p, _c| draw(g, p, ink_types(g, p) as usize))),
    (
        "13-71:act1.effects.0.1",
        Effect(|g, _s, p, _c| {
            if let Some(t) = choose_any(g, p, Side::Own, false)? {
                until(g, t, "cls:Hunny", 1, p);
            }
            Ok(())
        }),
    ),
    (
        "13-74:play0.effects.0.1",
        Effect(|g, s, _p, _c| {
            g.cm(s).tmp.set("ellie", 1);
            Ok(())
        }),
    ),
    (
        "13-74:s.0.1",
        CostFn(|g, s, u, p| {
            if g.c(s).tmp.get("ellie") != 0 && p == g.c(s).owner && named(g.c(u).d, "Ellie Fredricksen") {
                -2
            } else {
                0
            }
        }),
    ),
    ("13-76:s.0.2", AFlag(|_g, s, u, _c| u == s)),
    ("13-77:play0.effects.0.1", Effect(|g, s, p, _c| hang_on(g, s, p, CardType::Action))),
];

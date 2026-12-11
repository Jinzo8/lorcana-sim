//! Port of lorcana/custom.py.

use super::kit::*;
use super::{Entry, Native::*};
use crate::abilities as ab;
use crate::cards::CardType;
use crate::game::Game;
use crate::generic::{self as gn, Ctx};
use crate::policy::AskInfo;
use crate::state::{remove_val, Res, Uid, Zone};

fn no_none() -> AskInfo<'static> {
    AskInfo { allow_none: Some(false), ..Default::default() }
}

fn sleight_of_hand(g: &mut Game, s: Uid, p: u8, _c: &mut Ctx) -> Res {
    let ink = g.pl(p).inkwell.len() as i32;
    let rule: Vec<Uid> = g.pl(p).hand.iter().copied().filter(|&u| g.c(u).d.cost > ink + 3).collect();
    // "any number of cards": one card at a time, until the player stops (the fixed rule's picks are the defaults)
    let mut bottom: Vec<Uid> = vec![];
    loop {
        let opts: Vec<Uid> = g.pl(p).hand.iter().copied().filter(|u| !bottom.contains(u)).collect();
        let nxt = rule.iter().copied().find(|u| !bottom.contains(u));
        let info = AskInfo { uid: Some(s), ..Default::default() };
        let Some(x) = decide(g, p, "bottom_from_hand", &opts, nxt, true, info) else { break };
        bottom.push(x);
    }
    if bottom.is_empty() {
        return Ok(());
    }
    for &u in &bottom {
        remove_val(&mut g.plm(p).hand, u);
        g.cm(u).zone = Zone::Deck;
        g.plm(p).deck.push(u);
        g.plm(p).bottomed(u, false);
    }
    g.draw(p, bottom.len() + 1)
}

fn winter_stockpile(g: &mut Game, s: Uid, p: u8, c: &mut Ctx) -> Res {
    for u in c.prev.clone() {
        // "you may put that card into your inkwell": the fixed rule always does
        if g.c(u).zone == Zone::Discard
            && g.c(u).owner == p
            && decide_yes(g, p, "may_ink_card", true, AskInfo { uid: Some(s), ..Default::default() })
        {
            g.move_to(u, Zone::Inkwell)?;
            g.cm(u).exerted = true;
        }
    }
    Ok(())
}

fn hades_deal(g: &mut Game, _s: Uid, p: u8, _c: &mut Ctx) -> Res {
    let o = Game::opp(p);
    let opts = ab::choosable(g, p, g.chars(o).into_vec());
    if opts.is_empty() {
        return Ok(());
    }
    let Some(t) = g.ask_card(p, "debuff", &opts, true) else { return Ok(()) };
    let dflt = char_val(g, t) > 2.0 * 1.2;
    if decide_yes(g, o, "hades_tuck", dflt, AskInfo { uid: Some(t), ..Default::default() }) {
        gn::leave_play(g, t, Zone::Deck, true)?;
        g.move_to(t, Zone::Deck)?;
        g.put_bottom(o, &[t]);
    } else {
        g.draw(p, 2)?;
    }
    Ok(())
}

fn filing_system(g: &mut Game, _s: Uid, p: u8, _c: &mut Ctx) -> Res {
    let top: Vec<Uid> = g.pl(p).deck.iter().take(2).copied().collect();
    if top.is_empty() {
        return Ok(());
    }
    let keep = ab::py_or_first(g.ask_card_i(p, "look_take", &top, &no_none()), &top);
    g.move_to(keep, Zone::Hand)?;
    for &u in &top {
        if u != keep {
            g.move_to(u, Zone::Inkwell)?;
            g.cm(u).exerted = true;
        }
    }
    Ok(())
}

fn dino_options(g: &Game, p: u8) -> Vec<(Uid, Uid)> {
    let hand: Vec<Uid> = g.pl(p).hand.iter().copied().filter(|&h| g.c(h).d.ctype == CardType::Character).collect();
    let mut v = vec![];
    for u in g.chars(p) {
        for &h in &hand {
            if g.c(h).d.cost <= g.c(u).d.cost + 2 {
                v.push((u, h));
            }
        }
    }
    v
}

fn dino_can(g: &Game, src: Uid) -> bool {
    !dino_options(g, g.c(src).owner).is_empty()
}

fn turn_into_dinosaur(g: &mut Game, _s: Uid, p: u8, _c: &mut Ctx) -> Res {
    let opts = dino_options(g, p);
    if opts.is_empty() {
        return Ok(());
    }
    let mut banishable: Vec<Uid> = vec![];
    for &(u, _) in &opts {
        if !banishable.contains(&u) {
            banishable.push(u);
        }
    }
    let info = AskInfo { pairs: Some(&opts), ..no_none() };
    let u = g.ask_card_i(p, "dino_banish", &banishable, &info).unwrap_or(banishable[0]);
    let cost = g.c(u).d.cost;
    g.banish(u)?;
    let hand: Vec<Uid> = g
        .pl(p)
        .hand
        .iter()
        .copied()
        .filter(|&h| g.c(h).d.ctype == CardType::Character && g.c(h).d.cost <= cost + 2)
        .collect();
    if hand.is_empty() {
        return Ok(());
    }
    let up = g.ask_card_i(p, "dino_play", &hand, &no_none()).unwrap_or(hand[0]);
    g.play_for_free(p, up)
}

fn weaken_cauldron(g: &mut Game, _s: Uid, p: u8, _c: &mut Ctx) -> Res {
    let mut pool = g.pl(0).discard.clone();
    pool.extend(g.pl(1).discard.iter().copied());
    let mut owner: Option<u8> = None;
    for _ in 0..2 {
        let opts: Vec<Uid> = pool
            .iter()
            .copied()
            .filter(|&u| g.c(u).zone == Zone::Discard && owner.map_or(true, |o| g.c(u).owner == o))
            .collect();
        if opts.is_empty() {
            return Ok(());
        }
        let Some(pick) = g.ask_card(p, "cauldron", &opts, true) else { return Ok(()) };
        let o = g.c(pick).owner;
        owner = Some(o);
        g.move_to(pick, Zone::Deck)?;
        g.put_bottom(o, &[pick]);
    }
    Ok(())
}

fn its_a_machine(g: &mut Game, _s: Uid, p: u8, _c: &mut Ctx) -> Res {
    if g.pl(p).discarded_turn < 2 {
        return Ok(());
    }
    let o = Game::opp(p);
    let mut opts = ab::choosable(g, p, g.chars(o).into_vec());
    sort_by_f(&mut opts, |u| -char_val(g, u));
    let mut budget = 10;
    let mut chosen = vec![];
    for u in opts {
        let s = strength(g, u);
        if s <= budget {
            budget -= s;
            chosen.push(u);
        }
    }
    g.banish_together(&chosen)
}

fn mend_the_photo(g: &mut Game, s: Uid, p: u8, _c: &mut Ctx) -> Res {
    if g.c(s).zone == Zone::Discard && g.pl(p).play.iter().any(|&u| g.c(u).d.name == "Rivera Family Photo") {
        g.play_for_free(p, s)?;
    }
    Ok(())
}

fn calming_words(g: &mut Game, _s: Uid, p: u8, c: &mut Ctx) -> Res {
    if c.shifted && g.pl(p).challenged_turn == 0 {
        g.plm(p).no_challenges_until = p as i8;
    }
    Ok(())
}

pub static FNS: &[Entry] = &[
    ("custom._sleight_of_hand", Effect(sleight_of_hand)),
    ("custom._winter_stockpile", Effect(winter_stockpile)),
    ("custom._hades_deal", Effect(hades_deal)),
    ("custom._filing_system", Effect(filing_system)),
    ("custom._dino_can", Can(dino_can)),
    ("custom._turn_into_dinosaur", Effect(turn_into_dinosaur)),
    ("custom._weaken_cauldron", Effect(weaken_cauldron)),
    ("custom._its_a_machine", Effect(its_a_machine)),
    ("custom._mend_the_photo", Effect(mend_the_photo)),
    ("custom._calming_words", Effect(calming_words)),
];

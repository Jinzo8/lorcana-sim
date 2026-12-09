//! Hand-written card abilities and keyword logic: a port of lorcana/abilities.py, restricted to the cards
//! in the generated card table. Function names follow the Python file.
//!
//! PY_QUIRK marks places that copy a Python behaviour on purpose, so the parity harness can match it.

use crate::cards::*;
use crate::game::{AbilityId, Action, Game, Res, Uid, Zone};

// ------------------------------------------------------------- static values
#[inline]
fn others_with_class(g: &Game, p: u8, cls: u32, exclude: Uid) -> bool {
    g.pl(p)
        .play
        .iter()
        .any(|&u| u != exclude && g.c(u).d.is_char() && g.c(u).d.has_class(cls))
}

fn lead_detective_active(g: &Game, uid: Uid) -> bool {
    let c = g.c(uid);
    c.zone == Zone::Play
        && g.active == c.owner
        && c.d.has_class(CLS_DETECTIVE)
        && g.pl(c.owner)
            .play
            .iter()
            .any(|&u| g.c(u).d.idx == C10_235 && g.c(u).d.is_char())
}

pub fn challenger_bonus(g: &Game, uid: Uid) -> i32 {
    let c = g.c(uid);
    c.d.challenger + c.tmp.challenger
}

pub fn strength(g: &Game, uid: Uid, challenging: bool) -> i32 {
    let c = g.c(uid);
    let mut s = c.d.strength + c.tmp.strength;
    s += c.mods.iter().map(|m| m.amount).sum::<i32>(); // every ported mod is a strength mod
    if challenging {
        s += challenger_bonus(g, uid);
    }
    s.max(0)
}

pub fn willpower(g: &Game, uid: Uid) -> i32 {
    let c = g.c(uid);
    let mut w = c.d.willpower;
    if c.zone == Zone::Play && c.d.has_color(INK_AMBER) {
        // Mickey Mouse - Amber Champion: your other Amber characters get +2 willpower
        for &u in g.pl(c.owner).play.iter() {
            let o = g.c(u);
            if o.d.idx == C10_DIS_6 && u != uid && o.d.is_char() {
                w += 2;
            }
        }
    }
    w
}

/// Damage this character deals in a challenge (Dale - Ready for His Shot: use willpower).
pub fn challenge_damage(g: &Game, uid: Uid, challenging: bool) -> i32 {
    let owner = g.c(uid).owner;
    if g.pl(owner)
        .play
        .iter()
        .any(|&u| g.c(u).d.idx == C12_22 && g.c(u).d.is_char())
    {
        return (willpower(g, uid)
            + if challenging {
                challenger_bonus(g, uid)
            } else {
                0
            })
        .max(0);
    }
    strength(g, uid, challenging)
}

pub fn singer_value(g: &Game, uid: Uid) -> i32 {
    let c = g.c(uid);
    let mut v = c.d.singer.unwrap_or(c.d.cost);
    if c.d.idx == C10_DIS_6 {
        let others = g
            .chars(c.owner)
            .iter()
            .filter(|&&u| u != uid && g.c(u).d.has_color(INK_AMBER))
            .count();
        if others >= 2 {
            v = v.max(8);
        }
    }
    v
}

fn has_named(g: &Game, p: u8, name: &str) -> bool {
    g.pl(p)
        .play
        .iter()
        .any(|&u| g.c(u).d.is_char() && g.c(u).d.named(name))
}

pub fn can_play_char(g: &Game, p: u8, uid: Uid) -> bool {
    if g.c(uid).d.idx == C14_15 {
        return g.pl(p).chars_played >= 1; // Clawhauser: only if you played another character this turn
    }
    true
}

pub fn lore_value(g: &Game, uid: Uid) -> i32 {
    let c = g.c(uid);
    let mut n = c.d.lore;
    if c.d.idx == C11_2
        && g.pl(c.owner)
            .play
            .iter()
            .any(|&u| u != uid && g.c(u).d.is_char() && g.c(u).d.named("Stitch"))
    {
        n += 1; // Lilo - Snow Artist
    }
    // Max Goof - Karaoke Star / Don Karnage: not in the ported pool
    n.max(0)
}

pub fn resist(g: &Game, uid: Uid) -> i32 {
    let mut r = g.c(uid).d.resist;
    if lead_detective_active(g, uid) {
        r += 2;
    }
    r
}

pub fn has_support(g: &Game, uid: Uid) -> bool {
    let c = g.c(uid);
    c.d.support || (c.d.idx == C14_RPH_5 && others_with_class(g, c.owner, CLS_DETECTIVE, uid))
}

pub fn has_alert(g: &Game, uid: Uid) -> bool {
    g.c(uid).d.alert || lead_detective_active(g, uid)
}
pub fn has_evasive(g: &Game, uid: Uid) -> bool {
    g.c(uid).d.evasive
}
pub fn has_rush(g: &Game, uid: Uid) -> bool {
    g.c(uid).d.rush
}
pub fn has_ward(g: &Game, uid: Uid) -> bool {
    g.c(uid).d.ward
}
pub fn has_bodyguard(g: &Game, uid: Uid) -> bool {
    g.c(uid).d.bodyguard
}
pub fn has_reckless(g: &Game, uid: Uid) -> bool {
    g.c(uid).d.reckless
}
pub fn can_challenge_ready(g: &Game, uid: Uid) -> bool {
    g.c(uid).tmp.challenge_ready
}
pub fn can_quest(_g: &Game, _uid: Uid) -> bool {
    true
}
pub fn can_challenge(_g: &Game, _uid: Uid) -> bool {
    true // NOT PORTED: Pocahontas - Peacekeeper
}
pub fn can_be_challenged(_g: &Game, _uid: Uid) -> bool {
    true
}
pub fn can_ready(_g: &Game, _uid: Uid) -> bool {
    true // NOT PORTED: Goliath STONE BY DAY, Vincenzo
}

pub fn cost_modifier(g: &Game, p: u8, uid: Uid) -> i32 {
    let d = g.c(uid).d;
    if d.idx == C11_3 && has_named(g, p, "Lilo") {
        return -d.cost; // Pudge: GOOD FRIEND
    }
    0
}

/// 'Would take damage' replacements (Lilo - Bundled Up: EXTRA LAYERS).
pub fn prevent_take(g: &mut Game, uid: Uid) -> bool {
    let active = g.active;
    let c = g.cm(uid);
    if c.d.idx == C11_195 && active != c.owner && c.used & crate::game::used::EXTRA_LAYERS == 0 {
        c.used |= crate::game::used::EXTRA_LAYERS;
        return true;
    }
    false
}

pub fn prevent_damage(g: &mut Game, uid: Uid) -> bool {
    if prevent_take(g, uid) {
        return true;
    }
    let c = g.cm(uid);
    if c.tmp.shield {
        c.tmp.shield = false;
        return true;
    }
    false
}

// ------------------------------------------------------------ choice helpers
/// Filter out opposing characters with Ward.
pub fn choosable(g: &Game, chooser: u8, uids: Vec<Uid>) -> Vec<Uid> {
    uids.into_iter()
        .filter(|&u| !(g.c(u).owner != chooser && has_ward(g, u)))
        .collect()
}

/// PY_QUIRK: Python writes `g.ask(...) or opts[0]`, which also replaces a pick of uid 0 (falsy) by opts[0].
#[inline]
fn py_or_first(pick: Option<Uid>, opts: &[Uid]) -> Uid {
    match pick {
        Some(u) if u != 0 => u,
        _ => opts[0],
    }
}

pub fn look_and_take(
    g: &mut Game,
    p: u8,
    n: usize,
    pred: impl Fn(&Game, Uid) -> bool,
    max_take: usize,
    kind: &'static str,
) -> Res {
    let top: Vec<Uid> = g.pl(p).deck.iter().take(n).copied().collect();
    let mut taken: Vec<Uid> = Vec::new();
    for _ in 0..max_take {
        let opts: Vec<Uid> = top
            .iter()
            .copied()
            .filter(|&u| pred(g, u) && !taken.contains(&u))
            .collect();
        if opts.is_empty() {
            break;
        }
        match g.ask_card(p, kind, &opts, true) {
            None => break,
            Some(u) => taken.push(u),
        }
    }
    for &u in taken.iter() {
        g.move_to(u, Zone::Hand)?;
    }
    let rest: Vec<Uid> = top.into_iter().filter(|u| !taken.contains(u)).collect();
    g.put_bottom(p, &rest);
    Ok(())
}

pub fn banish_chosen(g: &mut Game, p: u8, pred: impl Fn(&Game, Uid) -> bool, may: bool) -> Res {
    let all: Vec<Uid> = g.all_chars().into_iter().filter(|&u| pred(g, u)).collect();
    let opts = choosable(g, p, all);
    if opts.is_empty() {
        return Ok(());
    }
    let mut pick = g.ask_card(p, "banish", &opts, may);
    if pick.is_none() && !may {
        pick = Some(opts[0]);
    }
    if let Some(u) = pick {
        g.banish(u)?;
    }
    Ok(())
}

pub fn damage_chosen(g: &mut Game, p: u8, amount: i32) {
    let all = g.all_chars();
    let opts = choosable(g, p, all);
    if opts.is_empty() {
        return;
    }
    let pick = g.ask_card(p, "damage", &opts, false).unwrap_or(opts[0]);
    g.deal_damage(pick, amount, false);
}

// -------------------------------------------------------------- on play
pub fn on_play(g: &mut Game, uid: Uid, _shifted: bool) -> Res {
    let c = g.c(uid);
    let p = c.owner;
    let o = Game::opp(p);
    match c.d.idx {
        C14_16 => {
            // Elisa Maza: FOLLOW THE TRAIL
            if others_with_class(g, p, CLS_DETECTIVE, uid) {
                let opts: Vec<Uid> = g
                    .pl(o)
                    .hand
                    .iter()
                    .copied()
                    .filter(|&u| !g.c(u).d.is_char())
                    .collect();
                if !opts.is_empty() {
                    let pick =
                        py_or_first(g.ask_card(p, "discard_from_opponent", &opts, false), &opts);
                    g.move_to(pick, Zone::Discard)?;
                }
            }
        }
        C11_10 => {
            // Fangmeyer: may return a Detective character card from discard
            let opts: Vec<Uid> = g
                .pl(p)
                .discard
                .iter()
                .copied()
                .filter(|&u| g.c(u).d.is_char() && g.c(u).d.has_class(CLS_DETECTIVE))
                .collect();
            if !opts.is_empty() {
                if let Some(pick) = g.ask_card(p, "return_to_hand", &opts, true) {
                    g.move_to(pick, Zone::Hand)?;
                }
            }
        }
        C13_15 => banish_chosen(g, p, |g, u| strength(g, u, false) >= 5, true)?, // Gaston
        C14_206 => {
            // Judy Hopps - Always Vigilant: GOT YOU NOW
            if g.pl(p).chars_played >= 2 {
                banish_chosen(g, p, |g, u| strength(g, u, false) >= 5, true)?;
            }
        }
        C14_PD1_13 => {
            // Judy Hopps - Day Camp Instructor: LEND A PAW. PY_QUIRK: `ask(...) is not False`
            if g.pl(p).chars_played >= 2
                && !g.pl(p).deck.is_empty()
                && g.ask_yes_no(p, "may_ink_top") != Some(false)
            {
                g.ink_top_of_deck(p, true)?;
            }
        }
        C14_9 => {
            // Judy Hopps - Helpful Officer: remove up to 2 damage from chosen character
            let opts: Vec<Uid> = g
                .all_chars()
                .into_iter()
                .filter(|&u| g.c(u).damage > 0)
                .collect();
            if !opts.is_empty() {
                if let Some(pick) = g.ask_card(p, "heal", &opts, false) {
                    g.heal(pick, 2);
                }
            }
        }
        C10_D23_14 => thorough_investigation(g, p)?, // Judy Hopps - Uncovering Clues
        C10_207 => {
            // The Horseman Strikes!
            g.draw(p, 1)?;
            banish_chosen(g, p, has_evasive, true)?;
        }
        C10_137 => {
            // Judy Hopps - On the Case: HIDDEN CLUES (chosen item into its player's inkwell)
            if others_with_class(g, p, CLS_DETECTIVE, uid) {
                let any_item = [p, o].iter().any(|&q| {
                    g.pl(q)
                        .play
                        .iter()
                        .any(|&u| g.c(u).d.ctype == CardType::Item)
                });
                assert!(!any_item, "NOT PORTED: items");
            }
        }
        C13_18 => find_a_friend(g, p)?, // Mike Wazowski: FIND A FRIEND
        C11_20 => look_and_take(
            g,
            p,
            4,
            |g, u| g.c(u).d.is_char() && g.c(u).d.cost <= 2,
            1,
            "look_take",
        )?, // Nani
        C11_13 => {
            // Grandmother Willow: once during your turn, next character costs 1 less
            if g.c(uid).used & crate::game::used::SMOOTH == 0 {
                g.cm(uid).used |= crate::game::used::SMOOTH;
                g.plm(p).discounts.push(1);
            }
        }
        C14_182 => g.plm(o).no_actions_until = p as i8, // Toulouse: UNBECOMING BEHAVIOR
        C9_P3_8 => {
            // Strength of a Raging Fire
            let n = g.chars(p).len() as i32;
            damage_chosen(g, p, n);
        }
        _ => {}
    }
    Ok(())
}

fn find_a_friend(g: &mut Game, p: u8) -> Res {
    for q in [p, Game::opp(p)] {
        let Some(&top) = g.pl(q).deck.first() else {
            continue;
        };
        // PY_QUIRK: `ask(...) is not False`
        if g.c(top).d.is_char() && g.ask_yes_no(q, "may_take_revealed") != Some(false) {
            g.move_to(top, Zone::Hand)?;
        } else {
            g.put_bottom(q, &[top]);
        }
    }
    Ok(())
}

/// Triggers on other characters when uid quests.
pub fn on_other_quest(g: &mut Game, uid: Uid) {
    let p = g.c(uid).owner;
    let o = Game::opp(p);
    for u in g.chars(p) {
        if u != uid && g.c(u).d.idx == C12_26 && g.c(u).exerted {
            // Mickey Mouse - Expedition Leader: SECRET PATH
            let opts = choosable(g, p, g.chars(o));
            if !opts.is_empty() {
                let pick = py_or_first(g.ask_card(p, "debuff_strength", &opts, false), &opts);
                g.cm(pick).mods.push(crate::game::Mod {
                    stat: crate::game::ModStat::Strength,
                    amount: -2,
                    until: p,
                });
            }
        }
    }
}

fn thorough_investigation(g: &mut Game, p: u8) -> Res {
    look_and_take(
        g,
        p,
        3,
        |g, u| g.c(u).d.is_char() && g.c(u).d.has_class(CLS_DETECTIVE),
        1,
        "look_take",
    )
}

pub fn start_of_turn(g: &mut Game, p: u8) {
    for u in g.chars(p) {
        if g.c(u).d.idx == C11_13 {
            g.cm(u).used |= crate::game::used::SMOOTH;
            g.plm(p).discounts.push(1);
        }
    }
}

// -------------------------------------------------------------- on quest
pub fn on_quest(g: &mut Game, uid: Uid) -> Res {
    let p = g.c(uid).owner;
    match g.c(uid).d.idx {
        C10_D23_14 => thorough_investigation(g, p),
        C13_18 => find_a_friend(g, p),
        _ => Ok(()),
    }
}

/// Support: another chosen character (an opposing one too, not one with Ward) gets +strength this turn.
pub fn support(g: &mut Game, uid: Uid) {
    let p = g.c(uid).owner;
    let all: Vec<Uid> = g.all_chars().into_iter().filter(|&u| u != uid).collect();
    let opts = choosable(g, p, all);
    if opts.is_empty() {
        return;
    }
    if let Some(pick) = g.ask_card(p, "support", &opts, true) {
        let s = strength(g, uid, false);
        g.cm(pick).tmp.strength += s;
    }
}

// -------------------------------------------------------------- end of turn
pub fn end_of_turn(g: &mut Game, p: u8) -> Res {
    let chars = g.chars(p);
    for &u in chars.iter() {
        if g.c(u).d.idx == C14_23 && g.c(u).exerted {
            // Mickey Mouse - Best in Town: HOT DOG
            g.plm(0).ink_drops += 1;
            g.plm(1).ink_drops += 1;
        }
    }
    for &u in chars.iter() {
        if g.c(u).d.idx == C14_14 && g.pl(p).chars_played >= 2 {
            g.draw(p, 1)?; // Nick Wilde - Toy Drive Officer: COMMUNITY OUTREACH
        }
    }
    Ok(())
}

// -------------------------------------------------------------- activated
pub fn activated_abilities(g: &Game, p: u8, acts: &mut Vec<Action>) {
    for &u in g.pl(p).play.iter() {
        let c = g.c(u);
        if c.d.is_char() && (c.d.idx == C12_11 || c.d.idx == C9_21) && !c.exerted && g.is_dry(u) {
            acts.push(Action::Ability(u, AbilityId::LooseChange)); // Hamm / Pluto: next character costs 1 less
        }
    }
}

pub fn use_ability(g: &mut Game, act: &Action) {
    if let Action::Ability(u, AbilityId::LooseChange) = *act {
        let p = g.c(u).owner;
        g.cm(u).exerted = true;
        g.plm(p).discounts.push(1);
    }
}

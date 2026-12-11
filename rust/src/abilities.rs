//! Hand-written card abilities and keyword logic: a port of lorcana/abilities.py (function names follow it).
//! Every function takes the game first. PY_QUIRK marks Python behaviour copied on purpose for parity.

use crate::cards::*;
use crate::game::{Action, Game, Mod, Res, Uid, Zone};
use crate::generic as gn;
use crate::policy::AskInfo;

pub const LEAD_DETECTIVE: u16 = C10_235;

/// PY_QUIRK: Python writes `g.ask(...) or opts[0]`, which also replaces a pick of uid 0 (falsy) by opts[0].
#[inline]
pub fn py_or_first(pick: Option<Uid>, opts: &[Uid]) -> Uid {
    match pick {
        Some(u) if u != 0 => u,
        _ => opts[0],
    }
}

#[inline]
fn is(g: &Game, u: Uid, idx: u16) -> bool {
    g.c(u).d.idx == idx
}

// ------------------------------------------------------------- static values
pub fn has_class(g: &Game, uid: Uid, cls: &str) -> bool {
    let c = g.c(uid);
    if c.d.has_class(cls) {
        return true;
    }
    if !c.tmp.is_empty()
        && c.tmp
            .0
            .iter()
            .any(|(k, v)| *v != 0 && k.strip_prefix("cls:") == Some(cls))
    {
        return true;
    }
    if !c.mods.is_empty()
        && c.mods
            .iter()
            .any(|m| m.key.strip_prefix("cls:") == Some(cls))
    {
        return true;
    }
    g.has_auras() && gn::aura_flag(g, uid, &format!("cls:{cls}"), None)
}

fn others_with_class(g: &Game, p: u8, cls: u16, exclude: Option<Uid>) -> Vec<Uid> {
    g.chars(p)
        .into_iter()
        .filter(|&u| Some(u) != exclude && g.c(u).d.has_cls(cls))
        .collect()
}

fn lead_detective_active(g: &Game, uid: Uid) -> bool {
    let c = g.c(uid);
    c.zone == Zone::Play
        && g.active == c.owner
        && c.d.has_cls(CLS_DETECTIVE)
        && g.chars(c.owner).iter().any(|&u| is(g, u, LEAD_DETECTIVE))
}

pub fn challenger_bonus(g: &Game, uid: Uid) -> i32 {
    let c = g.c(uid);
    let mut n = c.d.challenger + c.tmp.get("challenger");
    if !c.mods.is_empty() || c.tmp.len() > 1 {
        n += gn::temp_total(c, "kw:challenger");
    }
    if g.has_auras() {
        n += gn::static_total(g, uid, "kw:challenger");
    }
    n
}

pub fn strength(g: &Game, uid: Uid, challenging: bool) -> i32 {
    let c = g.c(uid);
    let mut s = c.d.strength + c.tmp.get("str");
    if !c.mods.is_empty() {
        s += c.mods_sum("str");
    }
    if g.has_auras() {
        s += gn::static_total(g, uid, "str");
    }
    if g.has_auras() && s < c.d.strength && gn::aura_flag(g, uid, "str_floor", None) {
        s = c.d.strength;
    }
    if challenging {
        s += challenger_bonus(g, uid);
    }
    s.max(0)
}

pub fn willpower(g: &Game, uid: Uid) -> i32 {
    let c = g.c(uid);
    let d = c.d;
    let mut w = d.willpower;
    if !c.tmp.is_empty() || !c.mods.is_empty() {
        w += gn::temp_total(c, "wp");
    }
    if g.has_auras() {
        w += gn::static_total(g, uid, "wp");
    }
    if c.zone == Zone::Play && d.has_color(INK_AMBER) {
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
    if g.chars(owner).iter().any(|&u| is(g, u, C12_22)) {
        // Spike Suit swaps the stat the damage is read from, so strength modifiers (Challenger +N is one) don't
        // count; willpower modifiers do (Wilds Unknown release notes)
        return willpower(g, uid).max(0);
    }
    strength(g, uid, challenging)
}

pub fn singer_value(g: &Game, uid: Uid) -> i32 {
    let c = g.c(uid);
    let mut v = c.d.singer.unwrap_or(c.d.cost);
    if g.has_auras() {
        v += gn::static_total(g, uid, "sing");
    }
    if !c.tmp.is_empty() || !c.mods.is_empty() {
        v += gn::temp_total(c, "sing");
    }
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

fn has_named(g: &Game, p: u8, name: &str, exclude: Option<Uid>) -> bool {
    g.chars(p)
        .iter()
        .any(|&u| Some(u) != exclude && g.c(u).d.named(name))
}

pub fn can_play_char(g: &Game, p: u8, uid: Uid) -> bool {
    // Remember Me: no character with the name of one played from the discard with it this turn
    if !g.turn_fx.is_empty() && g.turn_fx.iter().any(|&(q, n)| q == p + 2 && n == g.c(uid).d.name) {
        return false;
    }
    if is(g, uid, C14_15) {
        return g.pl(p).chars_played >= 1; // Clawhauser: only if you played another character this turn
    }
    true
}

pub fn lore_value(g: &Game, uid: Uid) -> i32 {
    let c = g.c(uid);
    let mut n = c.d.lore;
    if !c.tmp.is_empty() || !c.mods.is_empty() {
        n += gn::temp_total(c, "lore");
    }
    if g.has_auras() {
        n += gn::static_total(g, uid, "lore");
    }
    let idx = c.d.idx;
    if c.damage == 0 && idx != C11_2 && idx != C14_89 {
        return n.max(0); // fast path: none of the modifiers below can apply
    }
    if idx == C11_2
        && g.chars(c.owner)
            .iter()
            .any(|&u| u != uid && g.c(u).d.named("Stitch"))
    {
        n += 1;
    }
    if idx == C14_89
        && g.pl(c.owner)
            .discard
            .iter()
            .filter(|&&u| g.c(u).d.song)
            .count()
            >= 5
    {
        n += 3; // Max Goof Karaoke Star: BRAND-NEW PLAYLIST
    }
    if c.damage > 0
        && g.chars(Game::opp(c.owner))
            .iter()
            .any(|&u| is(g, u, C14_88) && g.c(u).exerted)
    {
        n -= 1; // Don Karnage Debonair Pirate: SO SUAVE
    }
    n.max(0)
}

pub fn resist(g: &Game, uid: Uid) -> i32 {
    let c = g.c(uid);
    let mut r = c.d.resist;
    if !c.tmp.is_empty() || !c.mods.is_empty() {
        r += gn::temp_total(c, "kw:resist");
    }
    if g.has_auras() {
        r += gn::static_total(g, uid, "kw:resist");
    }
    if lead_detective_active(g, uid) {
        r += 2;
    }
    if c.d.idx == C11_191 && g.pl(c.owner).hand.is_empty() {
        r += 2;
    }
    r
}

/// Python _kw: has keyword `kw` (a CardDef field name).
fn kw(g: &Game, uid: Uid, kw: &str, base: bool) -> bool {
    let c = g.c(uid);
    if g.has_auras() && gn::aura_flag(g, uid, &gn::kw_key("no_kw:", kw), None) {
        return false;
    }
    if base {
        return true;
    }
    if c.tmp.is_empty() && c.mods.is_empty() && !g.has_auras() {
        return false;
    }
    gn::granted(g, uid, kw)
}

pub fn has_support(g: &Game, uid: Uid) -> bool {
    let c = g.c(uid);
    if kw(g, uid, "support", c.d.support) {
        return true;
    }
    c.d.idx == C14_RPH_5 && !others_with_class(g, c.owner, CLS_DETECTIVE, Some(uid)).is_empty()
}
pub fn has_alert(g: &Game, uid: Uid) -> bool {
    kw(g, uid, "alert", g.c(uid).d.alert) || lead_detective_active(g, uid)
}
pub fn has_evasive(g: &Game, uid: Uid) -> bool {
    kw(g, uid, "evasive", g.c(uid).d.evasive)
}
pub fn has_rush(g: &Game, uid: Uid) -> bool {
    kw(g, uid, "rush", g.c(uid).d.rush)
}
pub fn has_ward(g: &Game, uid: Uid) -> bool {
    kw(g, uid, "ward", g.c(uid).d.ward)
}
pub fn has_bodyguard(g: &Game, uid: Uid) -> bool {
    kw(g, uid, "bodyguard", g.c(uid).d.bodyguard)
}
pub fn has_reckless(g: &Game, uid: Uid) -> bool {
    kw(g, uid, "reckless", g.c(uid).d.reckless)
}

pub fn can_challenge_ready(g: &Game, uid: Uid) -> bool {
    let c = g.c(uid);
    if c.tmp.get("challenge_ready") != 0 {
        return true;
    }
    !c.d.handwritten && gn::flag(g, uid, "challenge_ready")
}

fn gen_flag(g: &Game, uid: Uid, name: &str) -> bool {
    let c = g.c(uid);
    if g.has_auras() && gn::aura_flag(g, uid, name, None) {
        return true;
    }
    if c.d.handwritten && c.tmp.is_empty() && c.mods.is_empty() {
        return false;
    }
    gn::flag(g, uid, name)
}

pub fn can_quest(g: &Game, uid: Uid) -> bool {
    !gen_flag(g, uid, "cant_quest")
}

pub fn can_challenge(g: &Game, uid: Uid) -> bool {
    if g.pl(0).no_challenges_until != -1 || g.pl(1).no_challenges_until != -1 {
        return false; // Pocahontas - Peacekeeper: "characters can't challenge"
    }
    !gen_flag(g, uid, "cant_challenge")
}

pub fn can_be_challenged(g: &Game, uid: Uid, attacker: Option<Uid>) -> bool {
    if g.has_auras() {
        if let Some(a) = attacker {
            if gn::aura_flag(
                g,
                uid,
                "cant_be_challenged_by",
                Some(gn::AuraCtx::Attacker(a)),
            ) {
                return false;
            }
        }
    }
    !gen_flag(g, uid, "cant_be_challenged")
}

pub fn can_ready(g: &Game, uid: Uid) -> bool {
    let c = g.c(uid);
    if c.d.is(CardType::Item) {
        for &u in g.pl(1 - c.owner).play.iter() {
            if g.c(u).d.id == "12-124" && g.c(u).d.is_char() {
                return false; // Vincenzo: NEUTRALIZE
            }
        }
    }
    if (!c.mods.is_empty() || !c.d.handwritten) && gen_flag(g, uid, "cant_ready") {
        return false;
    }
    if c.d.idx == C10_173
        && g.pl(c.owner).hand.len() >= 3
        && !(g.has_auras() && gn::aura_flag(g, uid, "no_stone", None))
    {
        return false; // Goliath: STONE BY DAY
    }
    true
}

pub fn cost_modifier(g: &Game, p: u8, uid: Uid) -> i32 {
    let c = g.c(uid);
    if !c.d.handwritten {
        return gn::cost_mod(g, p, uid);
    }
    if c.d.idx == C11_25 && p != g.first && g.pl(p).turns_taken == 1 {
        return -1; // Angel: UNDERDOG
    }
    if c.d.idx == C11_3 && has_named(g, p, "Lilo", None) {
        return -c.d.cost; // Pudge: GOOD FRIEND
    }
    0
}

/// 'Would take damage' replacements (Lilo - Bundled Up: EXTRA LAYERS).
pub fn prevent_take(g: &mut Game, uid: Uid) -> bool {
    let active = g.active;
    let c = g.cm(uid);
    if c.d.idx == C11_195 && active != c.owner && !c.used.has("extra_layers") {
        c.used.add("extra_layers");
        return true;
    }
    false
}

/// The next damage dealt to this character is prevented (what `prevent_damage` would answer, without using it up).
pub fn shielded(g: &Game, uid: Uid) -> bool {
    let c = g.c(uid);
    (c.d.idx == C11_195 && g.active != c.owner && !c.used.has("extra_layers"))
        || c.tmp.get("shield") != 0
        || c.has_mod("shield")
        || (g.has_auras() && gn::aura_flag(g, uid, "no_damage", None))
}

pub fn prevent_damage(g: &mut Game, uid: Uid) -> bool {
    if prevent_take(g, uid) {
        return true;
    }
    let c = g.cm(uid);
    if c.tmp.get("shield") != 0 {
        c.tmp.set("shield", 0);
        return true;
    }
    if c.has_mod("shield") {
        c.mods.retain(|m| m.key != "shield");
        return true;
    }
    g.has_auras() && gn::aura_flag(g, uid, "no_damage", None)
}

// ------------------------------------------------------------ choice helpers
/// Filter out opposing characters with Ward.
pub fn choosable(g: &Game, chooser: u8, uids: Vec<Uid>) -> Vec<Uid> {
    uids.into_iter()
        .filter(|&u| !(g.c(u).owner != chooser && has_ward(g, u)))
        .collect()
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
        match g.ask_card_i(
            p,
            kind,
            &opts,
            &AskInfo {
                allow_none: Some(true),
                ..Default::default()
            },
        ) {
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

pub fn damage_chosen(g: &mut Game, p: u8, amount: i32) -> Res {
    let all = g.all_chars();
    let opts = choosable(g, p, all);
    if opts.is_empty() {
        return Ok(());
    }
    let pick = g
        .ask_card_i(
            p,
            "damage",
            &opts,
            &AskInfo {
                amount: Some(amount),
                ..Default::default()
            },
        )
        .unwrap_or(opts[0]);
    g.deal_damage(pick, amount, None, false)?;
    Ok(())
}

/// Player q reveals their hand: the opponent now knows every card in it.
fn reveal_hand(g: &mut Game, q: u8) {
    let hand = g.pl(q).hand.clone();
    for u in hand {
        g.plm(q).known_hand.add(u);
    }
}

fn items_of(g: &Game, ps: [u8; 2]) -> Vec<Uid> {
    ps.iter()
        .flat_map(|&q| {
            g.pl(q)
                .play
                .iter()
                .copied()
                .filter(|&u| g.c(u).d.is(CardType::Item))
        })
        .collect()
}

// -------------------------------------------------------------- on play
/// The card's hand-written on_play ability, counted by `stats` (generic cards are counted in `generic::run`).
pub fn on_play(g: &mut Game, uid: Uid, shifted: bool) -> Res {
    if g.c(uid).d.handwritten {
        let idx = g.c(uid).d.idx;
        return crate::stats::around(g, idx, crate::stats::Hook::Play, |g| on_play_0(g, uid, shifted));
    }
    on_play_0(g, uid, shifted)
}

fn on_play_0(g: &mut Game, uid: Uid, shifted: bool) -> Res {
    let p = g.c(uid).owner;
    let o = Game::opp(p);
    if !g.c(uid).d.handwritten {
        return gn::on_play(g, uid, shifted);
    }
    let did = g.c(uid).d.idx;
    match did {
        C14_16 => {
            // Elisa Maza: FOLLOW THE TRAIL
            if !others_with_class(g, p, CLS_DETECTIVE, Some(uid)).is_empty() {
                let opts: Vec<Uid> = g
                    .pl(o)
                    .hand
                    .iter()
                    .copied()
                    .filter(|&u| !g.c(u).d.is_char())
                    .collect();
                reveal_hand(g, o);
                if !opts.is_empty() {
                    let pick =
                        py_or_first(g.ask_card(p, "discard_from_opponent", &opts, false), &opts);
                    g.move_to(pick, Zone::Discard)?;
                }
            }
        }
        C10_19 => {
            // Mowgli: opponent discards a non-character card of their choice
            let opts: Vec<Uid> = g
                .pl(o)
                .hand
                .iter()
                .copied()
                .filter(|&u| !g.c(u).d.is_char())
                .collect();
            reveal_hand(g, o);
            if !opts.is_empty() {
                let pick = py_or_first(g.ask_card(o, "discard_own", &opts, false), &opts);
                g.move_to(pick, Zone::Discard)?;
            }
        }
        C11_10 => {
            // Fangmeyer: may return a Detective character card from discard
            let opts: Vec<Uid> = g
                .pl(p)
                .discard
                .iter()
                .copied()
                .filter(|&u| g.c(u).d.is_char() && g.c(u).d.has_cls(CLS_DETECTIVE))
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
                && g.ask_yes_no(p, "may_ink_top", &AskInfo::default()) != Some(false)
            {
                g.ink_top_of_deck(p, true)?;
            }
        }
        C14_9 => {
            // Judy Hopps - Helpful Officer: remove up to 2 damage from chosen character
            let hurt: Vec<Uid> = g
                .all_chars()
                .into_iter()
                .filter(|&u| g.c(u).damage > 0)
                .collect();
            let opts = choosable(g, p, hurt);
            if !opts.is_empty() {
                if let Some(pick) = g.ask_card_i(
                    p,
                    "heal",
                    &opts,
                    &AskInfo {
                        amount: Some(2),
                        ..Default::default()
                    },
                ) {
                    g.heal(pick, 2)?;
                }
            }
        }
        C10_D23_14 => thorough_investigation(g, p)?, // Judy Hopps - Uncovering Clues
        C13_34 => look_and_take(g, p, 4, |g, u| g.c(u).d.is_char(), 1, "look_take")?, // Besties, Assemble!
        C10_207 => {
            // The Horseman Strikes!
            g.draw(p, 1)?;
            banish_chosen(g, p, has_evasive, true)?;
        }
        C10_137 => {
            // Judy Hopps - On the Case: HIDDEN CLUES - another Detective: chosen item into its player's inkwell
            if !others_with_class(g, p, CLS_DETECTIVE, Some(uid)).is_empty() {
                let items = items_of(g, [p, o]);
                if !items.is_empty() {
                    if let Some(pick) = g.ask_card(p, "debuff", &items, true) {
                        gn::leave_play(g, pick, Zone::Inkwell, true)?;
                        g.move_to(pick, Zone::Inkwell)?;
                        g.cm(pick).exerted = true;
                    }
                }
            }
        }
        C9_174 => {
            // Lilo Best Explorer Ever: other characters gain Challenger +2 this turn
            for u in g.chars(p) {
                if u != uid {
                    g.cm(u).tmp.add("challenger", 2);
                }
            }
        }
        C13_16 => look_and_take(
            g,
            p,
            4,
            |g, u| (g.c(u).d.is_char() && g.c(u).d.has_class("Red Panda")) || g.c(u).d.song,
            1,
            "look_take",
        )?, // Meilin Lee
        C11_18 => {
            // Pleakley: draw if another Alien
            if !others_with_class(g, p, CLS_ALIEN, Some(uid)).is_empty() {
                g.draw(p, 1)?;
            }
        }
        C11_13 => {
            // Grandmother Willow: once during your turn, next character costs 1 less
            if !g.c(uid).used.has("smooth") {
                g.cm(uid).used.add("smooth");
                g.plm(p).discounts.push(1);
            }
        }
        C11_29 => {
            // Akood et Emuti
            g.plm(p).discounts.push(2);
            g.draw(p, 1)?;
        }
        C14_182 => g.plm(o).no_actions_until = p as i8, // Toulouse: UNBECOMING BEHAVIOR
        C13_18 => find_a_friend(g, p)?,                 // Mike Wazowski: FIND A FRIEND
        C11_20 => look_and_take(
            g,
            p,
            4,
            |g, u| g.c(u).d.is_char() && g.c(u).d.cost <= 2,
            1,
            "look_take",
        )?, // Nani
        C2_201 | C9_P3_8 => {
            // Strength of a Raging Fire
            let n = g.chars(p).len() as i32;
            damage_chosen(g, p, n)?;
        }
        C2_31 => banish_chosen(g, p, |g, u| strength(g, u, false) >= 5, false)?, // World's Greatest Criminal Mind
        C10_197 => {
            // He Hurled His Thunderbolt: 4 damage, then your Deity characters gain Challenger +2 this turn
            damage_chosen(g, p, 4)?;
            for u in g.chars(p) {
                if g.c(u).d.has_cls(CLS_DEITY) {
                    g.cm(u).tmp.add("challenger", 2);
                }
            }
        }
        C4_28 => look_and_take(g, p, 5, |g, u| g.c(u).d.is_char(), 2, "look_take")?, // Look at This Family
        // ---- Emerald/Amber "Circle of Life" (Worlds 2026 #1)
        C13_85 => {
            // Aladdin Doing His Part: CLEAR IT OUT - may pay 1 to banish chosen item
            let items = items_of(g, [p, o]);
            if !items.is_empty() && g.ink_available(p) >= 1 {
                if let Some(pick) = g.ask_card(p, "debuff", &items, true) {
                    g.pay_ink(p, 1)?;
                    g.banish(pick)?;
                }
            }
        }
        C12_79 => {
            // Lenny: TAKE A GOOD LOOK
            let opts: Vec<Uid> = g
                .pl(o)
                .hand
                .iter()
                .copied()
                .filter(|&u| g.c(u).d.is(CardType::Action))
                .collect();
            reveal_hand(g, o);
            if !opts.is_empty() {
                let pick = py_or_first(g.ask_card(p, "discard_from_opponent", &opts, false), &opts);
                g.move_to(pick, Zone::Discard)?;
            }
        }
        C13_81 | C11_94 => {
            // Tod: PROBLEM SOLVING / Strike a Good Match: draw 2, discard 1
            g.draw(p, 2)?;
            if !g.pl(p).hand.is_empty() {
                let hand = g.pl(p).hand.clone();
                let pick = py_or_first(g.ask_card(p, "discard_own", &hand, false), &hand);
                g.move_to(pick, Zone::Discard)?;
            }
        }
        C14_89 => {
            // Max Goof Karaoke Star: SWEET REMIX
            let opts: Vec<Uid> = g
                .pl(p)
                .hand
                .iter()
                .copied()
                .filter(|&u| g.c(u).d.song)
                .collect();
            if !opts.is_empty() {
                if let Some(pick) = g.ask_card(p, "discard_song_draw2", &opts, true) {
                    g.move_to(pick, Zone::Discard)?;
                    g.draw(p, 2)?;
                }
            }
        }
        C9_75 => {
            // Max Goof Rebellious Teen: PERSONAL SOUNDTRACK
            let opts: Vec<Uid> = g
                .pl(p)
                .discard
                .iter()
                .copied()
                .filter(|&u| g.c(u).d.song && g.c(u).d.cost <= 3)
                .collect();
            if !opts.is_empty() && g.ink_available(p) >= 1 {
                if let Some(pick) = g.ask_card(p, "return_song", &opts, true) {
                    g.pay_ink(p, 1)?;
                    g.move_to(pick, Zone::Hand)?;
                }
            }
        }
        C11_77 => {
            // Chernabog: DARK DANCE
            let opts = choosable(g, p, g.chars(o).into_vec());
            if !opts.is_empty() {
                if let Some(pick) = g.ask_card(p, "shuffle_away", &opts, true) {
                    gn::leave_play(g, pick, Zone::Deck, true)?; // the whole stack goes into the deck
                    g.move_to(pick, Zone::Deck)?;
                    let mut deck = std::mem::take(&mut g.plm(o).deck);
                    g.rng.shuffle(&mut deck);
                    g.plm(o).deck = deck;
                    g.plm(o).known_bottom.clear();
                    g.plm(o).known_top.clear();
                    play_from_discard(g, o)?;
                }
            }
        }
        C14_88 => {
            // Don Karnage: LASTING IMPRESSION
            for u in g.chars(o) {
                g.deal_damage(u, 1, None, true)?;
            }
        }
        C12_82 => {
            // Milo Thatch: SCHOLAR'S GAMBIT
            let all: Vec<Uid> = g.all_chars().into_iter().filter(|&u| u != uid).collect();
            let targets = choosable(g, p, all);
            if !targets.is_empty() && !g.pl(p).hand.is_empty() {
                if let Some(pick) = g.ask_card(p, "bounce", &targets, true) {
                    let hand = g.pl(p).hand.clone();
                    let disc = py_or_first(g.ask_card(p, "discard_own", &hand, false), &hand);
                    g.move_to(disc, Zone::Discard)?;
                    gn::leave_play(g, pick, Zone::Hand, true)?; // the whole stack returns to hand
                    g.move_to(pick, Zone::Hand)?;
                }
            }
        }
        C9_73 => {
            // Prince Phillip: SWIFT AND SURE
            for u in g.chars(o) {
                if g.c(u).damage > 0 {
                    g.banish(u)?;
                }
            }
        }
        C10_97 => {
            // Malicious, Mean, and Scary: 1 damage counter on each opposing character
            for u in g.chars(o) {
                g.put_damage(u, 1);
            }
        }
        C13_101 => {
            // To Wither a Flower: 2 damage to each damaged opposing character
            for u in g.chars(o) {
                if g.c(u).damage > 0 {
                    g.deal_damage(u, 2, None, false)?;
                }
            }
        }
        C9_26 => play_from_discard(g, p)?, // Circle of Life
        _ => {}
    }
    Ok(())
}

/// Player p may play a character card from their discard for free.
fn play_from_discard(g: &mut Game, p: u8) -> Res {
    let opts: Vec<Uid> = g
        .pl(p)
        .discard
        .iter()
        .copied()
        .filter(|&u| g.c(u).d.is_char() && can_play_char(g, p, u))
        .collect();
    if opts.is_empty() {
        return Ok(());
    }
    if let Some(pick) = g.ask_card(p, "play_from_discard", &opts, true) {
        g.enter_play(pick, None)?;
    }
    Ok(())
}

/// Max Goof Chart Topper: play song u from discard for free, then put it on the bottom of the deck.
pub fn replay_song_from_discard(g: &mut Game, p: u8, u: Uid) -> Res {
    crate::state::remove_val(&mut g.plm(p).discard, u);
    g.cm(u).zone = Zone::Resolving;
    let d = g.c(u).d;
    g.count_play(p, d);
    on_play(g, u, false)?;
    g.put_bottom(p, &[u]);
    after_song(g, u)?;
    on_action_played(g, p);
    gn::after_play_any(g, u)
}

pub fn on_action_played(g: &mut Game, p: u8) {
    for u in g.chars(p) {
        let active = g.active;
        let c = g.cm(u);
        if c.d.idx == C12_79 && active == p && !c.used.has("comin_up") && c.exerted {
            // Lenny
            c.used.add("comin_up");
            c.exerted = false;
        }
    }
}

fn find_a_friend(g: &mut Game, p: u8) -> Res {
    for q in [p, Game::opp(p)] {
        let Some(&top) = g.pl(q).deck.first() else {
            continue;
        };
        // PY_QUIRK: `ask(...) is not False`
        if g.c(top).d.is_char()
            && g.ask_yes_no(
                q,
                "may_take_revealed",
                &AskInfo {
                    uid: Some(top),
                    ..Default::default()
                },
            ) != Some(false)
        {
            g.move_to(top, Zone::Hand)?;
        } else {
            g.put_bottom(q, &[top]);
            // revealed to both players
            let kb = &mut g.plm(q).known_bottom;
            match kb.last_mut() {
                Some(x) => *x = top,
                None => kb.push(top),
            }
        }
    }
    Ok(())
}

/// Triggers on other characters when uid quests.
pub fn on_other_quest(g: &mut Game, uid: Uid) -> Res {
    let p = g.c(uid).owner;
    let o = Game::opp(p);
    for u in g.chars(p) {
        if u != uid && is(g, u, C12_26) && g.c(u).exerted {
            // Mickey Mouse - Expedition Leader: SECRET PATH
            let opts = choosable(g, p, g.chars(o).into_vec());
            if !opts.is_empty() {
                let pick = py_or_first(
                    g.ask_card_i(
                        p,
                        "debuff_strength",
                        &opts,
                        &AskInfo {
                            amount: Some(2),
                            ..Default::default()
                        },
                    ),
                    &opts,
                );
                g.cm(pick).mods.push(Mod {
                    key: "str",
                    amount: -2,
                    until: p as i8,
                });
            }
        }
    }
    Ok(())
}

fn thorough_investigation(g: &mut Game, p: u8) -> Res {
    look_and_take(
        g,
        p,
        3,
        |g, u| g.c(u).d.is_char() && g.c(u).d.has_cls(CLS_DETECTIVE),
        1,
        "look_take",
    )
}

pub fn start_of_turn(g: &mut Game, p: u8) {
    for u in g.chars(p) {
        if is(g, u, C11_13) {
            // Grandmother Willow
            g.cm(u).used.add("smooth");
            g.plm(p).discounts.push(1);
        }
    }
}

// -------------------------------------------------------------- on quest
/// The card's hand-written on_quest ability, counted by `stats` (generic cards are counted in `generic::run`).
pub fn on_quest(g: &mut Game, uid: Uid) -> Res {
    if g.c(uid).d.handwritten {
        let idx = g.c(uid).d.idx;
        return crate::stats::around(g, idx, crate::stats::Hook::Quest, |g| on_quest_0(g, uid));
    }
    on_quest_0(g, uid)
}

fn on_quest_0(g: &mut Game, uid: Uid) -> Res {
    let p = g.c(uid).owner;
    match g.c(uid).d.idx {
        C10_D23_14 => thorough_investigation(g, p)?,
        C13_18 => find_a_friend(g, p)?,
        C9_174 => {
            // Lilo Best Explorer: GO GET 'EM
            let opts: Vec<Uid> = g
                .chars(p)
                .into_iter()
                .filter(|&u| g.c(u).d.has_cls(CLS_ALIEN))
                .collect();
            if !opts.is_empty() {
                if let Some(pick) = g.ask_card(p, "pump_alien", &opts, true) {
                    let t = g.cm(pick);
                    t.tmp.add("challenger", 2);
                    t.tmp.set("challenge_ready", 1);
                }
            }
        }
        C9_77 => {
            // Max Goof Chart Topper: NUMBER ONE HIT
            let opts: Vec<Uid> = g
                .pl(p)
                .discard
                .iter()
                .copied()
                .filter(|&u| g.c(u).d.song && g.c(u).d.cost <= 4)
                .collect();
            if !opts.is_empty() {
                if let Some(pick) = g.ask_card(p, "song_from_discard", &opts, true) {
                    replay_song_from_discard(g, p, pick)?;
                }
            }
        }
        C11_7 => {
            // Stitch Carefree Snowboarder: BRING YOUR FRIENDS
            if g.chars(p).iter().filter(|&&u| u != uid).count() >= 2
                && g.ask_yes_no(p, "may_draw", &AskInfo::default()) != Some(false)
            {
                g.draw(p, 1)?;
            }
        }
        _ => {}
    }
    Ok(())
}

/// Support: another chosen character (an opposing one too, not one with Ward) gets +strength this turn.
pub fn support(g: &mut Game, uid: Uid) -> Res {
    let p = g.c(uid).owner;
    let all: Vec<Uid> = g.all_chars().into_iter().filter(|&u| u != uid).collect();
    let opts = choosable(g, p, all);
    if opts.is_empty() {
        return Ok(());
    }
    let amount = strength(g, uid, false);
    if let Some(pick) = g.ask_card_i(
        p,
        "support",
        &opts,
        &AskInfo {
            amount: Some(amount),
            may: true,
            ..Default::default()
        },
    ) {
        let s = strength(g, uid, false);
        g.cm(pick).tmp.add("str", s);
        if g.has_evs() {
            gn::emit(g, "support", gn::Ctx::ev(vec![pick], p))?;
        }
    }
    Ok(())
}

pub fn after_song(g: &mut Game, uid: Uid) -> Res {
    if !g.c(uid).d.song {
        return Ok(());
    }
    let p = g.c(uid).owner;
    for u in g.chars(p) {
        let a = g.c(u);
        if a.d.idx == C10_17 && !a.under.is_empty() && !a.used.has("command") {
            // Ariel: COMMAND PERFORMANCE
            g.cm(u).used.add("command");
            g.draw(p, 1)?;
        }
    }
    Ok(())
}

// -------------------------------------------------------------- end of turn
pub fn end_of_turn(g: &mut Game, p: u8) -> Res {
    for u in g.chars(p) {
        if is(g, u, C14_23) && g.c(u).exerted {
            // Mickey Mouse - Best in Town: HOT DOG
            g.get_drop(0, 1)?;
            g.get_drop(1, 1)?;
        }
    }
    for u in g.chars(p) {
        if is(g, u, C14_14) && g.pl(p).chars_played >= 2 {
            g.draw(p, 1)?; // Nick Wilde - Toy Drive Officer: COMMUNITY OUTREACH
        }
    }
    if g.pl(p).discarded_turn >= 2 {
        for u in g.chars(p) {
            if is(g, u, C12_82) {
                g.draw(p, 1)?; // Milo Thatch: PRACTICAL KNOWLEDGE
            }
        }
    }
    goliath_end(g, p, p)
}

/// Goliath - Clan Leader: DUSK TO DAWN, for each Goliath `controller` has in play (affects p, whose turn ends).
pub fn goliath_end(g: &mut Game, p: u8, controller: u8) -> Res {
    for u in g.chars(controller) {
        if is(g, u, C10_173) {
            if g.pl(p).hand.len() > 2 {
                let mut keep: Vec<Uid> = Vec::new();
                for _ in 0..2 {
                    let opts: Vec<Uid> = g
                        .pl(p)
                        .hand
                        .iter()
                        .copied()
                        .filter(|h| !keep.contains(h))
                        .collect();
                    let pick = py_or_first(g.ask_card(p, "keep_card", &opts, false), &opts);
                    keep.push(pick);
                }
                let hand = g.pl(p).hand.clone();
                for h in hand {
                    if !keep.contains(&h) {
                        g.move_to(h, Zone::Discard)?;
                    }
                }
            } else if g.pl(p).hand.len() < 2 {
                let n = 2 - g.pl(p).hand.len();
                g.draw(p, n)?;
            }
        }
    }
    Ok(())
}

// -------------------------------------------------------------- activated
pub fn activated_abilities(g: &Game, p: u8, acts: &mut Vec<Action>) {
    let pl = g.pl(p);
    for u in g.chars(p) {
        let c = g.c(u);
        if (c.d.idx == C12_11 || c.d.idx == C9_21) && !c.exerted && g.is_dry(u) {
            acts.push(Action::Ability(u, "loose_change", None)); // Hamm / Pluto: next character costs 1 less
        }
        if c.d.idx == C11_191 && !c.used.has("good_aim") && !pl.hand.is_empty() {
            acts.push(Action::Ability(u, "good_aim", None)); // Angel 624: GOOD AIM
        }
    }
    let ink = g.ink_available(p);
    for &u in pl.play.iter() {
        let c = g.c(u);
        if c.d.idx == C9_134 && !c.exerted && ink >= 2 {
            // Medallion Weights: only worth it on a character that can still challenge this turn
            for t in g.chars(p) {
                let tc = g.c(t);
                if !tc.exerted
                    && g.can_challenge_now(t)
                    && !tc.d.cant_challenge
                    && !g.challenge_targets(t).is_empty()
                {
                    acts.push(Action::Ability(u, "discipline_and_strength", Some(t)));
                }
            }
        }
    }
}

/// After a challenge resolves (attacker may have been banished).
/// The card's hand-written on_challenge ability, counted by `stats` (generic cards are counted in `generic::run`).
pub fn on_challenge(g: &mut Game, att: Uid) -> Res {
    if g.c(att).d.handwritten {
        let idx = g.c(att).d.idx;
        return crate::stats::around(g, idx, crate::stats::Hook::Challenge, |g| on_challenge_0(g, att));
    }
    on_challenge_0(g, att)
}

fn on_challenge_0(g: &mut Game, att: Uid) -> Res {
    let c = g.c(att);
    let owner = c.owner;
    if c.tmp.get("medallion_draw") != 0
        && !g.pl(owner).deck.is_empty()
        && g.ask_yes_no(owner, "may_draw", &AskInfo::default()) == Some(true)
    {
        g.draw(owner, 1)?;
    }
    Ok(())
}

pub fn use_ability(g: &mut Game, act: &Action) -> Res {
    let Action::Ability(uid, ..) = *act else { unreachable!() };
    let idx = g.c(uid).d.idx;
    crate::stats::around(g, idx, crate::stats::Hook::Activated, |g| use_ability_0(g, act))
}

fn use_ability_0(g: &mut Game, act: &Action) -> Res {
    let Action::Ability(uid, name, extra) = *act else {
        unreachable!()
    };
    let p = g.c(uid).owner;
    match name {
        "loose_change" => {
            g.cm(uid).exerted = true;
            g.plm(p).discounts.push(1);
        }
        "discipline_and_strength" => {
            let t = extra.unwrap();
            g.cm(uid).exerted = true;
            g.pay_ink(p, 2)?;
            let tc = g.cm(t);
            tc.tmp.add("str", 2);
            tc.tmp.add("medallion_draw", 1);
        }
        "good_aim" => {
            g.cm(uid).used.add("good_aim");
            let hand = g.pl(p).hand.clone();
            let pick = py_or_first(g.ask_card(p, "discard_own", &hand, false), &hand);
            g.move_to(pick, Zone::Discard)?;
            damage_chosen(g, p, 2)?;
        }
        _ => unreachable!("ability {name}"),
    }
    Ok(())
}

//! What player p can see of a position, as the value model's inputs: dense numbers and a bag of (zone, card id).
//! See the module comment in value/mod.rs for exactly what counts as visible.

use crate::abilities as ab;
use crate::bot::eval;
use crate::cards::CardType;
use crate::game::{Game, WIN_LORE};
use crate::state::Uid;

/// Card zones of the bag. Hidden cards never appear: the opponent's hand shows only the cards p saw go there.
/// `my_deck` is what is left in p's own deck, as a set (p built the deck, so p knows its contents, never its order):
/// combo pieces still to draw. Models trained before it existed simply don't read it (see ValueModel::zone_map).
pub const ZONE_NAMES: [&str; 11] = [
    "my_hand",
    "my_play_ready",
    "my_play_exerted",
    "opp_play_ready",
    "opp_play_exerted",
    "my_discard",
    "opp_discard",
    "my_ink",
    "opp_ink_revealed",
    "opp_hand_known",
    "my_deck",
];
pub const N_ZONES: usize = ZONE_NAMES.len();

/// Numbers per side (p's side first, then the opponent's).
const SIDE: [&str; 30] = [
    "lore",
    "lore_over14",
    "need",
    "clock",
    "chars",
    "chars_ready",
    "board_lore",
    "quest_lore_now",
    "strength",
    "willpower_left",
    "damage",
    "exerted",
    "threatened",
    "threatened_lore",
    "evasive",
    "evasive_lore",
    "bodyguard",
    "ward",
    "items",
    "locations",
    "location_lore",
    "cards_under",
    "ink",
    "ink_ready",
    "hand",
    "deck",
    "deck_low",
    "discard",
    "turns_taken",
    "play_cost",
];
/// Numbers about p's own hand.
const HAND: [&str; 11] = [
    "hand_chars",
    "hand_lore",
    "hand_inkable",
    "hand_playable_now",
    "hand_playable_next",
    "hand_cost_mean",
    "hand_cost_max",
    "hand_songs",
    "hand_shifts",
    "hand_actions",
    "can_ink_now",
];
const GLOBAL: [&str; 7] = ["turn", "me_to_move", "opp_hand_known", "clock_gap", "lore_gap", "eval", "learned_logit"];

pub const N_DENSE: usize = 2 * SIDE.len() + HAND.len() + GLOBAL.len();

/// Feature names in order (the model file stores them and must match).
pub static DENSE_NAMES: std::sync::LazyLock<Vec<String>> = std::sync::LazyLock::new(|| {
    let mut v: Vec<String> = SIDE.iter().map(|s| format!("me_{s}")).collect();
    v.extend(SIDE.iter().map(|s| format!("opp_{s}")));
    v.extend(HAND.iter().map(|s| s.to_string()));
    v.extend(GLOBAL.iter().map(|s| s.to_string()));
    v
});

#[derive(Clone, Debug, PartialEq)]
pub struct Obs {
    pub dense: [f32; N_DENSE],
    /// (zone, card id), in a fixed order
    pub cards: Vec<(u8, &'static str)>,
}

fn clock(need: i32, lore: i32) -> f64 {
    if need <= 0 {
        0.0
    } else {
        10.0f64.min(need as f64 / (lore as f64 + 0.6))
    }
}

fn side(g: &Game, q: u8, out: &mut Vec<f64>) {
    let pl = g.pl(q);
    let chars: Vec<Uid> = g.chars(q).into_vec();
    let lv: Vec<i32> = chars.iter().map(|&u| ab::lore_value(g, u)).collect();
    let board_lore: i32 = lv.iter().sum();
    let need = (WIN_LORE - pl.lore).max(0);
    let (mut ready, mut quest_now, mut strength, mut wp_left, mut damage, mut exerted) = (0, 0, 0, 0, 0, 0);
    let (mut thr, mut thr_lore, mut ev, mut ev_lore, mut guard, mut ward, mut under, mut cost) = (0, 0, 0, 0, 0, 0, 0, 0);
    for (&u, &l) in chars.iter().zip(lv.iter()) {
        let c = g.c(u);
        if c.exerted {
            exerted += 1;
            if eval::threatened(g, u) {
                thr += 1;
                thr_lore += l;
            }
        } else {
            ready += 1;
            if g.is_dry(u) && ab::can_quest(g, u) {
                quest_now += l;
            }
        }
        strength += ab::strength(g, u, false).max(0);
        wp_left += (ab::willpower(g, u) - c.damage).max(0);
        damage += c.damage;
        if ab::has_evasive(g, u) {
            ev += 1;
            ev_lore += l;
        }
        guard += ab::has_bodyguard(g, u) as i32;
        ward += ab::has_ward(g, u) as i32;
    }
    let (mut items, mut locs, mut loc_lore) = (0, 0, 0);
    for &u in pl.play.iter() {
        let c = g.c(u);
        under += c.under.len() as i32;
        cost += c.d.cost;
        match c.d.ctype {
            CardType::Item => items += 1,
            CardType::Location => {
                locs += 1;
                loc_lore += ab::lore_value(g, u);
            }
            _ => {}
        }
    }
    out.extend_from_slice(&[
        pl.lore as f64,
        (pl.lore - 14).max(0) as f64,
        need as f64,
        clock(need, board_lore + loc_lore),
        chars.len() as f64,
        ready as f64,
        board_lore as f64,
        quest_now as f64,
        strength as f64,
        wp_left as f64,
        damage as f64,
        exerted as f64,
        thr as f64,
        thr_lore as f64,
        ev as f64,
        ev_lore as f64,
        guard as f64,
        ward as f64,
        items as f64,
        locs as f64,
        loc_lore as f64,
        under as f64,
        pl.inkwell.len() as f64,
        g.ink_available(q) as f64,
        pl.hand.len() as f64,
        pl.deck.len() as f64,
        (5 - pl.deck.len() as i32).max(0) as f64,
        pl.discard.len() as f64,
        pl.turns_taken as f64,
        cost as f64,
    ]);
}

fn own_hand(g: &Game, p: u8, out: &mut Vec<f64>) {
    let pl = g.pl(p);
    let ink_now = g.ink_available(p);
    let ink_next = pl.inkwell.len() as i32 + 1;
    let in_play: Vec<&str> = g.chars(p).iter().map(|&u| g.c(u).d.name).collect();
    let (mut chars, mut lore, mut inkable, mut now, mut next, mut sum, mut max, mut songs, mut shifts, mut actions) =
        (0, 0, 0, 0, 0, 0, 0, 0, 0, 0);
    for &u in pl.hand.iter() {
        let d = g.c(u).d;
        if d.is_char() {
            chars += 1;
            lore += d.lore;
            if d.shift.is_some() && d.shift_names.iter().any(|n| in_play.contains(n)) {
                shifts += 1;
            }
        }
        if d.ctype == CardType::Action {
            actions += 1;
        }
        inkable += d.inkable as i32;
        now += (d.cost <= ink_now) as i32;
        next += (d.cost <= ink_next) as i32;
        sum += d.cost;
        max = max.max(d.cost);
        songs += d.song as i32;
    }
    let n = pl.hand.len().max(1) as f64;
    out.extend_from_slice(&[
        chars as f64,
        lore as f64,
        inkable as f64,
        now as f64,
        next as f64,
        sum as f64 / n,
        max as f64,
        songs as f64,
        shifts as f64,
        actions as f64,
        (g.active == p && !pl.inked && inkable > 0) as i32 as f64,
    ]);
}

/// Everything p can see, as the model's inputs.
pub fn observe(g: &Game, p: u8) -> Obs {
    let o = Game::opp(p);
    let mut v: Vec<f64> = Vec::with_capacity(N_DENSE);
    side(g, p, &mut v);
    side(g, o, &mut v);
    own_hand(g, p, &mut v);
    let (me, op) = (g.pl(p), g.pl(o));
    let known: Vec<Uid> = op.hand.iter().copied().filter(|&u| op.known_hand.contains(u)).collect();
    let n = SIDE.len();
    let e = eval::evaluate(g, p);
    v.extend_from_slice(&[
        g.turn.min(40) as f64,
        if g.active == p { 1.0 } else { -1.0 },
        known.len() as f64,
        (-4.0f64).max(4.0f64.min(v[n + 3] - v[3])),
        (me.lore - op.lore) as f64,
        (e / 25.0).clamp(-40.0, 40.0),
        eval::win_logit(g, p).clamp(-20.0, 20.0),
    ]);
    debug_assert_eq!(v.len(), N_DENSE);
    let mut dense = [0f32; N_DENSE];
    for (i, x) in v.iter().enumerate() {
        dense[i] = *x as f32;
    }
    let mut cards: Vec<(u8, &'static str)> = Vec::with_capacity(48);
    let id = |u: Uid| g.c(u).d.id;
    for &u in me.hand.iter() {
        cards.push((0, id(u)));
    }
    for &u in me.play.iter() {
        cards.push((if g.c(u).exerted { 2 } else { 1 }, id(u)));
    }
    for &u in op.play.iter() {
        cards.push((if g.c(u).exerted { 4 } else { 3 }, id(u)));
    }
    for &u in me.discard.iter() {
        cards.push((5, id(u)));
    }
    for &u in op.discard.iter() {
        cards.push((6, id(u)));
    }
    for &u in me.inkwell.iter() {
        cards.push((7, id(u)));
    }
    for &u in op.inkwell.iter() {
        if op.revealed_ink.contains(u) {
            cards.push((8, id(u)));
        }
    }
    for &u in known.iter() {
        cards.push((9, id(u)));
    }
    for &u in me.deck.iter() {
        cards.push((10, id(u)));
    }
    // order-free: the bag is a sum, but a fixed order keeps dumps and tests deterministic
    cards.sort_unstable();
    Obs { dense, cards }
}

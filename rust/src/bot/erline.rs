//! The Emerald/Ruby combo line as a plan over turns. Every bot plays it by default since 2026-12-10 (`er_line` in the
//! bot's settings; "<bot>-noerl" in bot/roster.rs switches it off). It names its three cards, so it does nothing
//! for a deck without them.
//!
//! The combo: Olaf - Snowman of Action (9, 1 less per action in our discard) is banished by Retro Evolution Device
//! (3; exert, 1 ink) to play The Leviathan for free, which banishes up to 10 strength of opposing characters when
//! 2+ cards went to our discard this turn (the banished Olaf is one). The er_audit bin (results/er-line) showed how
//! MOOO loses with it: it sits on the Device until the combo turn (3 more ink that turn) and it misses a payable
//! line a quarter of the time (the turn planner and the value model see each step alone). This module does three
//! things, all from our own cards:
//!
//!   fire    when the whole line is payable this turn, play it step by step (ink, quest with an Olaf already out,
//!           a song or action for the second discard, Olaf, the Device, the Device's ability), and keep the bot's
//!           own ink choice off the cards the line uses;
//!   device  before that, the Device goes down as soon as it can be played with The Leviathan or an Olaf in hand;
//!   choose  the Device banishes Olaf and plays The Leviathan.
//!
//! Tried and dropped (720 paired games each, results/er-line): holding the last Olaf until the line is payable
//! (+0.5), keeping the three pieces in the mulligan (-0.2), playing the line without the second discard late in
//! the game (-1.0).
use super::leviathan::{LEVIATHAN, OLAF, RETRO};
use crate::cards::CardType;
use crate::game::{Action, Game};
use crate::policy::Choice;
use crate::state::Uid;

fn find(g: &Game, zone: &[Uid], id: &str) -> Option<Uid> {
    zone.iter().copied().find(|&u| g.c(u).d.id == id)
}

/// The cheapest way to put a card in our discard now: a song a character can sing (0), else the cheapest action
/// (or Tod, whose play effect discards).
fn fuel(g: &Game, p: u8, actions: &[Action]) -> Option<(Action, i32)> {
    let mut best: Option<(Action, i32)> = None;
    for a in actions {
        let c = match a {
            Action::Sing(..) => 0,
            Action::Play(u) if g.c(*u).d.ctype == CardType::Action => g.other_cost(p, *u),
            // Tod: draw 2, then discard a card
            Action::Play(u) if g.c(*u).d.id == "13-81" => g.char_cost(p, *u, g.c(*u).d.cost),
            _ => continue,
        };
        if best.as_ref().map_or(true, |b| c < b.1) {
            best = Some((a.clone(), c));
        }
    }
    best
}

/// The next step of the combo if all of it can be paid for this turn.
pub fn fire(g: &Game, p: u8, actions: &[Action]) -> Option<Action> {
    let pl = g.pl(p);
    find(g, &pl.hand, LEVIATHAN)?;
    let olaf_play = g.chars(p).into_iter().find(|&u| g.c(u).d.id == OLAF);
    let olaf_hand = find(g, &pl.hand, OLAF);
    let dev_ready = pl.play.iter().copied().find(|&u| g.c(u).d.id == RETRO && !g.c(u).exerted);
    let dev_hand = find(g, &pl.hand, RETRO);
    let olaf = olaf_play.or(olaf_hand)?;
    let dev = dev_ready.or(dev_hand)?;
    // the wipe needs a second card in the discard this turn; with nothing to wipe the 10/10 comes down anyway
    let need_fuel = pl.discarded_turn == 0 && !g.chars(1 - p).is_empty();
    let fu = if need_fuel { Some(fuel(g, p, actions)?) } else { None };
    let fuel_is_action_card = |a: &Action| match a {
        Action::Sing(..) => true,
        Action::Play(u) => g.c(*u).d.ctype == CardType::Action,
        _ => false,
    };
    let olaf_cost = if olaf_play.is_some() {
        0
    } else {
        // an action played first makes Olaf 1 cheaper
        (g.char_cost(p, olaf, g.c(olaf).d.cost) - fu.as_ref().map_or(0, |f| fuel_is_action_card(&f.0) as i32)).max(0)
    };
    let dev_cost = if dev_ready.is_some() { 0 } else { g.other_cost(p, dev) };
    let total = fu.as_ref().map_or(0, |f| f.1) + olaf_cost + dev_cost + 1;
    let ink = g.ink_available(p);
    let used = |u: Uid| u == olaf || u == dev || matches!(fu.as_ref().map(|f| &f.0), Some(Action::Play(x)) | Some(Action::Sing(x, _)) if *x == u);
    // this turn's ink drop, on a card the line doesn't use
    let drop = if pl.inked {
        None
    } else {
        actions
            .iter()
            .filter(|a| matches!(a, Action::Ink(u) if !used(*u) && !matches!(g.c(*u).d.id, OLAF | RETRO)))
            .min_by_key(|a| match a {
                Action::Ink(u) => g.c(*u).d.cost,
                _ => 0,
            })
            .cloned()
    };
    if total > ink + drop.is_some() as i32 {
        return None;
    }
    let legal = |a: Action| actions.contains(&a).then_some(a);
    if total > ink {
        return drop;
    }
    if let Some(o) = olaf_play {
        if let Some(a) = legal(Action::Quest(o)) {
            return Some(a);
        }
    }
    if let Some((a, _)) = fu {
        return Some(a);
    }
    if olaf_play.is_none() {
        return legal(Action::Play(olaf));
    }
    if dev_ready.is_none() {
        return legal(Action::Play(dev));
    }
    actions.iter().find(|a| matches!(a, Action::GenAbility(u, _) if *u == dev)).cloned()
}

/// The plan's say over this decision's moves (after the bot's ink decision and the hard rules):
///   - the line is payable: only its next step is left;
///   - no Device out, one playable, and The Leviathan or an Olaf in hand: the Device goes down now (an item can't
///     be challenged, and the combo turn then costs 3 less).
pub fn keep_moves(g: &Game, p: u8, actions: Vec<Action>) -> Vec<Action> {
    if actions.len() < 2 {
        return actions;
    }
    if let Some(a) = fire(g, p, &actions) {
        return vec![a];
    }
    let pl = g.pl(p);
    let lev = find(g, &pl.hand, LEVIATHAN).is_some();
    let dev_out = pl.play.iter().any(|&u| g.c(u).d.id == RETRO);
    let dev_hand = find(g, &pl.hand, RETRO);
    let olafs = pl.hand.iter().filter(|&&u| g.c(u).d.id == OLAF).count();
    if let (false, Some(d)) = (dev_out, dev_hand) {
        if (lev || olafs > 0) && actions.contains(&Action::Play(d)) {
            return vec![Action::Play(d)];
        }
    }
    actions
}

/// The plan's say at the ink decision: Some(Some(ink)) the drop the line needs to be payable this turn,
/// Some(None) the line is payable without it (no ink now: the bot might ink a card the line uses; it inks after
/// the combo), None no opinion.
pub fn ink(g: &Game, p: u8, actions: &[Action]) -> Option<Option<Action>> {
    fire(g, p, actions).map(|a| matches!(a, Action::Ink(_)).then_some(a))
}

/// The Device's two choices: banish Olaf, play The Leviathan. With Prince Phillip also on offer, the one whose
/// arrival does more (results/er-human, 2026-12-11: human Emerald/Ruby players turned Olaf into Prince Phillip about
/// three times as often as into The Leviathan; our bots nearly always took The Leviathan, whose sweep needs 2+
/// cards put into the discard this turn): body plus the characters its trigger banishes, by char_value_static.
pub fn choose(g: &Game, kind: &str, options: &[Choice]) -> Option<usize> {
    let want = match kind {
        "dino_banish" => OLAF,
        "dino_play" => LEVIATHAN,
        _ => return None,
    };
    let lev = options.iter().position(|o| matches!(o, Choice::Card(u) if g.c(*u).d.id == want));
    if kind == "dino_play" && phillip_check() {
        let phil = options.iter().position(|o| matches!(o, Choice::Card(u) if crate::replay::registry::canon(g.c(*u).d.id) == PHILLIP));
        if let (Some(l), Some(ph)) = (lev, phil) {
            let (lu, pu) = match (&options[l], &options[ph]) {
                (Choice::Card(a), Choice::Card(b)) => (*a, *b),
                _ => return lev,
            };
            let p = g.c(lu).owner;
            let opp = g.chars(1 - p);
            let sv = |u: Uid| super::eval::char_value_static(g.c(u).d);
            let phillip = sv(pu) + opp.iter().filter(|&&u| g.c(u).damage > 0).map(|&u| sv(u)).sum::<f64>();
            let mut leviathan = sv(lu);
            if g.pl(p).discarded_turn >= 2 {
                // the best set with total strength 10 or less, most valuable first
                let mut xs: Vec<Uid> = opp.iter().copied().collect();
                xs.sort_by(|&a, &b| sv(b).partial_cmp(&sv(a)).unwrap());
                let mut left = 10;
                for u in xs {
                    let st = crate::abilities::strength(g, u, false).max(0);
                    if st <= left {
                        left -= st;
                        leviathan += sv(u);
                    }
                }
            }
            return Some(if phillip > leviathan { ph } else { l });
        }
    }
    lev
}

const PHILLIP: &str = "9-73";

/// LORCANA_ER_PHILLIP=0 turns the Phillip comparison off (the old always-Leviathan answer), for A/B runs.
fn phillip_check() -> bool {
    static ON: std::sync::OnceLock<bool> = std::sync::OnceLock::new();
    *ON.get_or_init(|| std::env::var("LORCANA_ER_PHILLIP").map_or(true, |v| v != "0"))
}

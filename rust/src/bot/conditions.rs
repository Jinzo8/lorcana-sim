//! Meet a payoff's condition before you spend it: a move preference every roster bot shares (BotConfig.cond).
//!
//! Some cards only do their thing on entry when a condition holds this turn: The Leviathan banishes "if 2 or more
//! cards were put into your discard this turn", Nick Wilde wants 2 characters played this turn, Cinderella a Princess,
//! Aurora a song. Spending such a card while the condition is false wastes it. This module reads each card's on-play
//! condition from card data (the parsed ability's `cond` in data/abilities.json, or, for hand-written cards, the
//! "When you play this character, if ..." sentence of its text), then nudges move scores:
//!
//! - a move that brings a payoff into play with its condition false (cast it, or put it in through an effect such
//!   as Retro Evolution Device): -w
//! - while a payoff in hand still waits on its condition, a move that makes the condition true: +w/2
//!
//! Both are found by playing the move on a copy of the game (Greedy::sim_copy), so Device lines, discard outlets and
//! "play another character" all count without naming cards. A preference in nats added to the bot's move logits,
//! never a block: the search, a big enough gain or the human model can still pick the move.

use crate::bot::greedy::Greedy;
use crate::game::{Action, Game, Uid};
use crate::generic as gn;

/// One on-play condition the bot can test from player state.
#[derive(Clone, Debug)]
enum Cond {
    /// "if N or more cards were put into your discard this turn"
    Discarded(i32),
    /// "if you played another character this turn" (n = 2, the payoff counts) / "2 or more characters" (n = 3) ...
    Played(&'static str, i32),
    /// a parsed condition (generic::cond_ok), except context-only ones such as "shifted"
    Parsed(&'static crate::val::Val),
}

fn num(w: &str) -> Option<i32> {
    match w {
        "A" | "AN" | "ONE" => Some(1),
        "TWO" => Some(2),
        "THREE" => Some(3),
        _ => w.parse().ok(),
    }
}

/// The on-play condition of card `u` (as a card that would enter play), if it has one.
fn cond_of(g: &Game, u: Uid) -> Option<Cond> {
    let d = g.c(u).d;
    if let Some(ab) = gn::abil(d.idx) {
        for a in ab.trig("play") {
            if !a.cond.is_none() && a.cond.at(0).opt_str() != Some("shifted") {
                return Some(Cond::Parsed(&a.cond));
            }
        }
    }
    let t = d.text.to_ascii_uppercase();
    let i = t.find("WHEN YOU PLAY THIS")?;
    let s = &t[i..];
    let s = &s[..s.find('.').unwrap_or(s.len())];
    if let Some(j) = s.find(" OR MORE CARDS WERE PUT INTO YOUR DISCARD THIS TURN") {
        let n = s[..j].rsplit(' ').next().and_then(num)?;
        return Some(Cond::Discarded(n));
    }
    if let Some(j) = s.find("IF YOU PLAYED ") {
        let rest = &s[j + "IF YOU PLAYED ".len()..];
        let end = rest.find(" THIS TURN")?;
        let what: Vec<&str> = rest[..end].split(' ').collect();
        // "another character", "a Princess character", "2 or more characters", "a song", "an action"
        let (n, words) = match what.as_slice() {
            ["ANOTHER", w @ ..] => (1, w.to_vec()),
            [k, "OR", "MORE", w @ ..] => (num(k)?, w.to_vec()),
            [k, w @ ..] => (num(k)?, w.to_vec()),
            _ => return None,
        };
        let key: &'static str = match words.as_slice() {
            ["CHARACTER"] | ["CHARACTERS"] => "character",
            ["SONG"] | ["SONGS"] => "song",
            ["ACTION"] | ["ACTIONS"] => "action",
            [cls, "CHARACTER"] | [cls, "CHARACTERS"] => {
                let mut c = cls.to_ascii_lowercase();
                c[..1].make_ascii_uppercase();
                crate::state::intern(&format!("cls:{c}"))
            }
            _ => return None,
        };
        // once the payoff itself is in play it counts toward "character" / its classes, so it needs one more
        let own = match key {
            "character" => d.is_char(),
            k if k.starts_with("cls:") => d.class_list.iter().any(|c| k[4..] == **c),
            _ => false,
        };
        return Some(Cond::Played(key, n + own as i32));
    }
    None
}

/// Does `c` hold for p in g (judged for the card u entering play)?
fn holds(g: &Game, p: u8, u: Uid, c: &Cond) -> bool {
    match c {
        Cond::Discarded(n) => g.pl(p).discarded_turn >= *n,
        Cond::Played(k, n) => g.active == p && g.pl(p).played_types.get(k) >= *n,
        Cond::Parsed(v) => gn::cond_ok(g, u, v, None),
    }
}

/// Payoffs in p's hand whose condition is false now: (card, condition).
fn waiting(g: &Game, p: u8) -> Vec<(Uid, Cond)> {
    g.pl(p)
        .hand
        .iter()
        .filter_map(|&u| cond_of(g, u).map(|c| (u, c)))
        .filter(|(u, c)| !holds(g, p, *u, c))
        .collect()
}

/// Move nudges in nats, one per action (all zero when no payoff is involved).
pub fn logits(g: &Game, p: u8, actions: &[Action], w: f64) -> Vec<f64> {
    let mut out = vec![0.0; actions.len()];
    if w == 0.0 {
        return out;
    }
    let wait = waiting(g, p);
    // payoffs can only reach play from the hand here (cast, shift, or put in by an effect such as the Device)
    let any_payoff = g.pl(p).hand.iter().any(|&u| cond_of(g, u).is_some());
    if !any_payoff {
        return out;
    }
    let gr = Greedy::default();
    let before: Vec<Uid> = g.pl(p).play.clone();
    for (i, a) in actions.iter().enumerate() {
        if matches!(a, Action::End | Action::Ink(_) | Action::Quest(_)) {
            continue;
        }
        let mut h = gr.sim_copy(g, p);
        if h.do_action(a).is_err() || h.ended {
            continue;
        }
        // payoffs this move put into play: was their condition true when they arrived?
        let entered: Vec<Uid> = h.pl(p).play.iter().copied().filter(|u| !before.contains(u)).collect();
        let mut spent_badly = false;
        for &u in &entered {
            if let Some(c) = cond_of(g, u) {
                // judged on the position the move leaves; for the discard count that is the count on entry
                // (nothing of ours goes to the discard after the payoff resolves)
                // (the payoff's own play is already counted in h, which a Played condition's n allows for)
                if !holds(&h, p, u, &c) {
                    spent_badly = true;
                }
            }
        }
        if spent_badly {
            out[i] -= w;
            continue;
        }
        // enablers: makes a waiting payoff's condition true (and doesn't spend that payoff)
        if wait.iter().any(|(u, c)| h.pl(p).hand.contains(u) && holds(&h, p, *u, c)) {
            out[i] += 0.5 * w;
        }
    }
    out
}

#[cfg(test)]
mod tests {
    #[test]
    fn number_words() {
        assert_eq!(super::num("TWO"), Some(2));
        assert_eq!(super::num("3"), Some(3));
        assert_eq!(super::num("X"), None);
    }
}

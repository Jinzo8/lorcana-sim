//! lorcana/sanity.py: rules-only filters for moves that can never help, and the "challenge first" reorder.
//! Each test plays the move on a copy with a quiet stand-in policy and a fresh random.Random(0).

use super::greedy::end_index;
use crate::abilities as ab;
use crate::cards::CardType;
use crate::game::{Action, Game};
use crate::policy::{AskInfo, Choice, Policy};
use crate::rng::PyRandom;
use crate::state::{Uid, Zone};

/// sanity._Quiet: takes the first option (so "may" effects are taken), never acts.
pub struct Quiet;

impl Policy for Quiet {
    fn mulligan(&mut self, _g: &Game, _p: u8, _hand: &[Uid]) -> Vec<Uid> {
        vec![]
    }
    fn choose_action(&mut self, _g: &Game, _p: u8, actions: &[Action]) -> usize {
        end_index(actions)
    }
    fn choose(&mut self, _g: &Game, _p: u8, _kind: &'static str, options: &[Choice], _info: &AskInfo) -> Option<usize> {
        if options.is_empty() {
            None
        } else {
            Some(0)
        }
    }
}

fn copy(g: &Game) -> Game {
    let mut h = g.clone_with([Box::new(Quiet), Box::new(Quiet)]);
    // a fresh seed-0 generator, cloned from one made once (seeding a Mersenne twister is not cheap)
    static ZERO: std::sync::OnceLock<PyRandom> = std::sync::OnceLock::new();
    h.rng = ZERO.get_or_init(|| PyRandom::new(0)).clone();
    h
}

fn sorted_tmp(c: &crate::state::CardInst, skip_acts: bool) -> Vec<(&'static str, i32)> {
    let mut v: Vec<(&'static str, i32)> =
        c.tmp.0.iter().copied().filter(|(k, _)| !(skip_acts && k.starts_with("acts"))).collect();
    v.sort();
    v
}

/// sanity._snapshot: everything a move can change, except the exerted state of `skip`
fn snapshot(g: &Game, skip: Uid) -> Vec<String> {
    let mut out = vec![];
    for pl in g.players.iter() {
        out.push(format!(
            "{} {} {} {} {} {} {:?}",
            pl.lore,
            pl.hand.len(),
            pl.inkwell.len(),
            pl.deck.len(),
            pl.discard.len(),
            pl.ink_drops,
            pl.play
        ));
    }
    for pl in g.players.iter() {
        for &u in pl.play.iter() {
            let c = g.c(u);
            let ex = if u != skip { format!("{}", c.exerted) } else { "None".into() };
            out.push(format!("{u} {} {ex} {:?} {}", c.damage, sorted_tmp(c, false), c.mods.len()));
        }
    }
    out.push(g.turn_fx.len().to_string());
    out
}

/// sanity._board: everything an action can change except the caster's hand, discard and ink
fn board(g: &Game, p: u8, skip: &[Uid]) -> (Vec<String>, Vec<String>, usize, i64) {
    let o = g.pl(1 - p);
    let mut pls = vec![];
    for q in g.players.iter() {
        let mut td: Vec<(&'static str, i32)> = q.type_discounts.0.clone();
        td.sort();
        pls.push(format!(
            "{} {} {} {:?} {} {} {:?} {} {}",
            q.lore,
            q.deck.len(),
            q.ink_drops,
            q.play,
            q.discounts.len(),
            q.class_discounts.len(),
            td,
            q.no_actions_until,
            q.no_challenges_until
        ));
    }
    pls.push(format!("{} {} {}", o.hand.len(), o.discard.len(), o.inkwell.len()));
    let mut cs = vec![];
    for q in g.players.iter() {
        for &u in q.play.iter() {
            let c = g.c(u);
            let sk = skip.contains(&u);
            let ex = if !sk { format!("{}", c.exerted) } else { "None".into() };
            cs.push(format!("{u} {} {ex} {:?} {} {} {}", c.damage, sorted_tmp(c, sk), c.mods.len(), c.at, c.under.len()));
        }
    }
    (pls, cs, g.turn_fx.len(), g.pl(p).hand.len() as i64 - 1)
}

fn zero_quest(g: &Game, a: &Action) -> bool {
    let Action::Quest(u) = a else { return false };
    if ab::lore_value(g, *u) > 0 {
        return false;
    }
    let before = snapshot(g, *u);
    let mut h = copy(g);
    if h.do_action(a).is_err() {
        return false;
    }
    snapshot(&h, *u) == before
}

fn wasted_challenge(g: &Game, p: u8, a: &Action) -> bool {
    let Action::Challenge(att, dfn) = a else { return false };
    let (att, dfn) = (*att, *dfn);
    if g.c(dfn).d.ctype != CardType::Character {
        return false;
    }
    let pl = g.pl(p);
    let before = (pl.hand.len(), pl.inkwell.len(), pl.lore, pl.ink_drops, g.c(dfn).damage);
    let mut h = copy(g);
    if h.do_action(a).is_err() {
        return false;
    }
    let q = h.pl(p);
    let nothing = h.c(dfn).zone == Zone::Play
        && h.c(dfn).damage <= before.4
        && (q.hand.len(), q.inkwell.len(), q.lore, q.ink_drops) == (before.0, before.1, before.2, before.3);
    if !nothing {
        return false;
    }
    if h.c(att).zone != Zone::Play {
        return true;
    }
    ab::strength(g, att, true) <= 0
}

/// sanity.cares_about_plays: card text (lower case) with a condition on what was played this turn ("if you've
/// played a song this turn", "if you've played 2 or more cards this turn", "if you played an action this turn"):
/// the one thing that makes an action worth casting that the trial in empty_action cannot see. "Whenever you play
/// a song" abilities need no exemption (the trial resolves them and the board shows what they did), and text that
/// only mentions a song or an action ("when you play this character, ... discards an action card") does not
/// count. Text about songs counts only when the card played is a song (`song`).
pub fn cares_about_plays(t: &str, song: bool) -> bool {
    let mut from = 0;
    while let Some(k) = t[from..].find("played") {
        let i = from + k;
        let mut end = (i + 40).min(t.len());
        while !t.is_char_boundary(end) {
            end -= 1;
        }
        let seg = t[i..end].split(',').next().unwrap().split('.').next().unwrap();
        if (song && seg.contains("song")) || seg.contains("action") || seg.contains("card") {
            return true;
        }
        from = i + 1;
    }
    false
}

fn empty_action(g: &Game, p: u8, a: &Action) -> bool {
    let u = match a {
        Action::Play(u) | Action::Sing(u, _) => *u,
        _ => return false,
    };
    if g.c(u).d.ctype != CardType::Action {
        return false;
    }
    let song = g.c(u).d.song;
    if g.pl(p).play.iter().any(|&x| cares_about_plays(&g.c(x).d.text.to_lowercase(), song)) {
        return false;
    }
    let skip: Vec<Uid> = if let Action::Sing(_, s) = a { s.clone() } else { vec![] };
    let before = board(g, p, &skip);
    let mut h = copy(g);
    if h.do_action(a).is_err() {
        return false;
    }
    let after = board(&h, p, &skip);
    after.0 == before.0 && after.1 == before.1 && after.2 == before.2 && after.3 + 1 == before.3
}

fn empty_ability(g: &Game, p: u8, a: &Action) -> bool {
    let u = match a {
        Action::Ability(u, ..) | Action::GenAbility(u, _) => *u,
        _ => return false,
    };
    if g.pl(p).play.iter().any(|&x| g.c(x).d.text.contains("inkwell are exerted")) {
        return false;
    }
    let skip = [u];
    let before = board(g, p, &skip);
    let mut h = copy(g);
    if h.do_action(a).is_err() {
        return false;
    }
    board(&h, p, &skip) == before
}

fn location_challenge_for_nothing(g: &Game, p: u8, a: &Action) -> bool {
    let Action::Challenge(_, dfn) = a else { return false };
    let dfn = *dfn;
    if g.c(dfn).d.ctype != CardType::Location {
        return false;
    }
    let pl = g.pl(p);
    let before = (pl.hand.len(), pl.inkwell.len(), pl.lore, pl.ink_drops, g.c(dfn).damage);
    let mut h = copy(g);
    if h.do_action(a).is_err() {
        return false;
    }
    let q = h.pl(p);
    h.c(dfn).zone == Zone::Play
        && h.c(dfn).damage <= before.4
        && (q.hand.len(), q.inkwell.len(), q.lore, q.ink_drops) == (before.0, before.1, before.2, before.3)
}

fn back_and_forth(g: &Game, a: &Action) -> bool {
    let Action::Move(u, l) = a else { return false };
    g.c(*u).used.has_pair("moved_from", *l as i32)
}

fn discard_first(g: &Game, p: u8, a: &Action, actions: &[Action]) -> bool {
    if !matches!(a, Action::Challenge(..)) {
        return false;
    }
    let pl = g.pl(p);
    let hand = &pl.hand;
    if !actions.iter().any(|b| match b {
        Action::Play(x) | Action::Shift(x, ..) => hand.contains(x) && g.c(*x).d.ctype != CardType::Action,
        _ => false,
    }) {
        return false;
    }
    let mut h = copy(g);
    if h.do_action(a).is_err() {
        return false;
    }
    let n = pl.discard.len().min(h.pl(p).discard.len());
    h.pl(p).discard[n..].iter().any(|u| hand.contains(u))
}

/// sanity.prune(g, p, actions, challenges, futile=False)
pub fn prune(g: &Game, p: u8, actions: &[Action], challenges: bool) -> Vec<Action> {
    let keep: Vec<Action> = actions
        .iter()
        .filter(|a| {
            !zero_quest(g, a)
                && !(challenges && wasted_challenge(g, p, a))
                && !empty_action(g, p, a)
                && !discard_first(g, p, a, actions)
                && !empty_ability(g, p, a)
                && !back_and_forth(g, a)
                && !(challenges && location_challenge_for_nothing(g, p, a))
        })
        .cloned()
        .collect();
    if keep.is_empty() {
        actions.to_vec()
    } else {
        keep
    }
}

fn removed_cost(g: &Game, h: &Game, q: u8) -> i32 {
    g.chars(q).iter().filter(|&&u| h.c(u).zone != Zone::Play).map(|&u| g.c(u).d.cost).sum()
}

/// sanity._seq: play `first`, then `second` if still legal, on a copy; None if anything ends the game
fn seq(g: &Game, first: &Action, second: Option<&Action>) -> Option<Game> {
    let mut h = copy(g);
    let r = (|| -> crate::Res {
        h.do_action(first)?;
        h.state_check()?;
        if let Some(s) = second {
            if !h.ended && h.legal_actions().contains(s) {
                h.do_action(s)?;
                h.state_check()?;
            }
        }
        Ok(())
    })();
    if r.is_err() {
        return None;
    }
    Some(h)
}

/// sanity.challenge_first: the challenge to make before casting action `a`, or None
pub fn challenge_first(g: &Game, p: u8, a: &Action, actions: &[Action]) -> Option<Action> {
    let u = match a {
        Action::Play(u) | Action::Sing(u, _) => *u,
        _ => return None,
    };
    if g.c(u).d.ctype != CardType::Action {
        return None;
    }
    let chals: Vec<&Action> = actions
        .iter()
        .filter(|c| matches!(c, Action::Challenge(_, t) if g.c(*t).d.ctype == CardType::Character))
        .collect();
    if chals.is_empty() {
        return None;
    }
    let o = 1 - p;
    let val = |h: &Game| (removed_cost(g, h, o) - removed_cost(g, h, p), h.pl(p).lore - h.pl(o).lore);
    let alone = seq(g, a, None)?;
    let base = val(&alone);
    let mut best: Option<Action> = None;
    let mut gain = (0, 0);
    for c in chals {
        let (Some(ac), Some(ca)) = (seq(g, a, Some(c)), seq(g, c, Some(a))) else { continue };
        if g.c(u).zone == Zone::Hand && ca.c(u).zone == Zone::Hand {
            continue;
        }
        let va = val(&ac).max(base);
        let vc = val(&ca);
        let dlt = (vc.0 - va.0, vc.1 - va.1);
        if dlt > gain {
            best = Some(c.clone());
            gain = dlt;
        }
    }
    best
}

/// Move first (spectated games, 2026-12-11): a move into one of our locations whose "moves here" trigger pays now
/// (Merlin's Shop and Smithy: draw a card and gain 1 lore, once a turn per Shop). Humans move in before they quest or
/// challenge with that character (moving doesn't exert) and spend spare ink moving before the turn ends; the bot
/// mostly quested and passed. Given the picked move `a`: for a quest or challenge with character u, the best paying
/// Move(u, location) that leaves u able to do `a` and, unless it pays 2 or more, ink for every card still playable;
/// for the end of the turn, the best paying move of any character. "Pays" = cards drawn plus lore gained on a copy, at least 1.
pub fn move_first(g: &Game, p: u8, a: &Action, actions: &[Action]) -> Option<Action> {
    let who = match a {
        Action::Quest(u) | Action::Challenge(u, _) => Some(*u),
        Action::End => None,
        _ => return None,
    };
    if !actions.iter().any(|m| matches!(m, Action::Move(..))) {
        return None;
    }
    let ink = g.ink_available(p);
    // ink a play still on the table may need (moves before the end of the turn spend only what is left over)
    let need = if who.is_some() {
        actions
            .iter()
            .filter_map(|b| match b {
                Action::Play(x) | Action::Sing(x, _) => Some(g.c(*x).d.cost),
                _ => None,
            })
            .max()
            .unwrap_or(0)
    } else {
        0
    };
    let pl = g.pl(p);
    let (hand0, lore0) = (pl.hand.len() as i32, pl.lore);
    let mut best: Option<Action> = None;
    let mut gain = 0;
    for m in actions {
        let Action::Move(u, l) = m else { continue };
        if who.is_some_and(|w| w != *u) || g.c(*l).owner != p {
            continue;
        }
        let short = ink - g.move_cost(*u, *l) < need;
        let mut h = copy(g);
        if h.do_action(m).is_err() || h.state_check().is_err() || h.ended {
            continue;
        }
        let q = h.pl(p);
        let got = (q.hand.len() as i32 - hand0) + (q.lore - lore0);
        // a move that pays 2+ (a card and a lore) beats keeping its ink for a play, as the humans played it
        if got < 1 || got <= gain || (short && got < 2) {
            continue;
        }
        if who.is_some() && !h.legal_actions().contains(a) {
            continue;
        }
        gain = got;
        best = Some(m.clone());
    }
    best
}

// ---------------------------------------------------------------- information first (sanity.info_move)
const INFO_WORDS: &[&str] = &["DRAW", "LOOK AT THE TOP", "REVEAL THE TOP"];
const QUEST_WORDS: &[&str] = &["THIS CHARACTER QUESTS", "SHE QUESTS", "HE QUESTS"];

/// sanity.info_text: card text with an unconditional draw / look / reveal for `kind` ("quest": when this
/// character quests, "char": when you play this character, "action": an action or song's effect).
pub fn info_text(text: &str, kind: &str) -> bool {
    let up = text.to_uppercase();
    up.split(" / ").any(|seg| {
        if seg.contains(" IF ") || !INFO_WORDS.iter().any(|w| seg.contains(w)) {
            return false;
        }
        kind == "action"
            || (kind == "quest" && QUEST_WORDS.iter().any(|w| seg.contains(w)))
            || (kind == "char" && seg.contains("WHEN YOU PLAY THIS CHARACTER"))
    })
}

/// sanity.info_move: a move whose effect draws or looks at cards. The overlay's plan builder puts these first.
pub fn info_move(g: &Game, a: &Action) -> bool {
    match a {
        Action::Quest(u) => info_text(g.c(*u).d.text, "quest"),
        Action::Play(u) | Action::Shift(u, ..) | Action::Sing(u, _) => {
            let d = &g.c(*u).d;
            info_text(d.text, if d.is_char() { "char" } else { "action" })
        }
        _ => false,
    }
}

/// `info_move`, or a move whose conditional trigger would draw or look at cards if made right now (Mushu - Stealthy
/// Dragon's quest while the opponent holds more cards; Day Camp Judy only after another character). The text says
/// only that a draw is possible, so the move is played on a copy (greedy choices) and counts when our deck shrinks.
/// What the copy draws is never used. A move that is not legal in `g` is judged by `info_move` alone.
pub fn info_now(g: &Game, a: &Action) -> bool {
    if info_move(g, a) {
        return true;
    }
    let (u, kind) = match a {
        Action::Quest(u) => (*u, "quest"),
        Action::Play(u) | Action::Shift(u, ..) | Action::Sing(u, _) => (*u, if g.c(*u).d.is_char() { "char" } else { "action" }),
        _ => return false,
    };
    // the same text test without its " IF " veto
    let up = g.c(u).d.text.to_uppercase();
    let maybe = up.split(" / ").any(|seg| {
        INFO_WORDS.iter().any(|w| seg.contains(w))
            && (kind == "action"
                || (kind == "quest" && QUEST_WORDS.iter().any(|w| seg.contains(w)))
                || (kind == "char" && seg.contains("WHEN YOU PLAY THIS CHARACTER")))
    });
    if !maybe {
        return false;
    }
    let p = g.c(u).owner;
    let mut h = g.clone_with([super::greedy::quick(), super::greedy::quick()]);
    let before = h.pl(p).deck.len();
    h.legal_actions().contains(a) && h.do_action(a).is_ok() && h.pl(p).deck.len() < before
}

#[cfg(test)]
mod info_tests {
    use super::info_text;

    #[test]
    fn info_text_matches_python() {
        let clues = "THOROUGH INVESTIGATION When you play this character and whenever she quests, look at the top 3 cards \
                     of your deck. You may reveal a Detective character card and put it into your hand.";
        assert!(info_text(clues, "quest") && info_text(clues, "char"));
        assert!(info_text("Look at the top 4 cards of your deck.", "action"));
        let day_camp = "Support / LEND A PAW When you play this character, if you played another character this turn, \
                        you may put the top card of your deck into your inkwell facedown and exerted.";
        assert!(!info_text(day_camp, "char"));
        assert!(!info_text("Whenever one of your characters quests, gain 1 lore.", "quest"));
    }
}

//! Deck notes: lessons about piloting a deck (rust/data/deck_notes.json), applied by every human-style bot whose own
//! deck matches a note's signature cards, whatever the deck is called. The search bots get them through the bot
//! they wrap (move ranking, inking, effect choices); the rollout bots don't use them.
//!
//! Rule types ("vs": "any", "fast", "slow" or "not_slow", from the opponent's shown colours, lorcana/matchup.py profile share >= 0.5):
//!   no_ink  {cards}                          keep these cards out of the inkwell while there is another card to ink
//!   bias    {kind, logit}                    add logit to every move of this kind ("challenge", "quest", "play", ...)
//!   combo   {first, then, from_turn, min_kill, logit}
//!                                            from own turn `from_turn`, +logit to `first` when `then` is in hand, can
//!                                            still be cast this turn and the two together banish `min_kill`+
//!                                            characters (1 + 2 damage), and +logit to `then` on 2+ damaged characters
//!   prefer  {choice, cards}                  for this effect choice, take the first of these cards that is offered
//!   want    {cards, logit}                   +logit to play one of these cards while no copy of it is in play, half
//!                                            of it to use its ability
//!   ink_plan {plan}                          the deck's own inking, in place of the general ink choice and its
//!                                            "stop inking" rule ("leviathan": `leviathan_ink`)
use std::sync::OnceLock;

use serde::Deserialize;

use super::matchup::{opp_colors, profile};
use crate::abilities as ab;
use crate::game::{Action, Game};
use crate::policy::Choice;
use crate::state::Uid;

#[derive(Deserialize, Debug, Clone)]
pub struct Rule {
    #[serde(rename = "type")]
    pub kind: String,
    #[serde(default)]
    pub cards: Vec<String>,
    #[serde(default = "any")]
    pub vs: String,
    #[serde(default, rename = "kind")]
    pub move_kind: Option<String>,
    #[serde(default)]
    pub logit: f64,
    #[serde(default)]
    pub first: Option<String>,
    #[serde(default)]
    pub then: Option<String>,
    #[serde(default)]
    pub from_turn: i32,
    #[serde(default)]
    pub min_kill: usize,
    /// engine_first: only on own turns up to this one (0 = every turn)
    #[serde(default)]
    pub to_turn: i32,
    #[serde(default)]
    pub choice: Option<String>,
    #[serde(default)]
    pub plan: Option<String>,
    /// ink_plan: the cards the opening hand keeps one copy of (plan_mulligan)
    #[serde(default)]
    pub mull_keep: Option<Vec<String>>,
    /// ink_plan: cards the opening hand always sends back (every copy), e.g. The Torn Corner, to mill it off the Photo
    #[serde(default)]
    pub mull_send: Option<Vec<String>>,
    /// ink_plan "leviathan": keep values (leviathan_keep) for the first copy of these cards, in place of the built-in ones
    #[serde(default)]
    pub keep: Option<std::collections::HashMap<String, f64>>,
}

fn any() -> String {
    "any".into()
}

#[derive(Deserialize, Debug, Clone)]
pub struct DeckNote {
    pub name: String,
    pub signature: Vec<String>,
    pub min_match: usize,
    pub rules: Vec<Rule>,
}

#[derive(Deserialize)]
struct File {
    decks: Vec<DeckNote>,
}

pub fn all() -> &'static Vec<DeckNote> {
    static N: OnceLock<Vec<DeckNote>> = OnceLock::new();
    N.get_or_init(|| {
        // LORCANA_DECK_NOTES=path: read the notes from that file instead (A/B tests of a changed note, no rebuild)
        let f: File = match std::env::var("LORCANA_DECK_NOTES") {
            Ok(path) if !path.is_empty() => {
                serde_json::from_str(&std::fs::read_to_string(&path).expect("LORCANA_DECK_NOTES")).expect("deck notes file")
            }
            _ => serde_json::from_str(include_str!("../../data/deck_notes.json")).expect("deck_notes.json"),
        };
        f.decks
    })
}

/// The note for player p's deck: the one sharing the most signature cards, if at least its min_match.
pub fn for_player(g: &Game, p: u8) -> Option<&'static DeckNote> {
    let mut ids: Vec<&str> = g.cards.iter().filter(|c| c.owner == p).map(|c| c.d.id).collect();
    ids.sort();
    ids.dedup();
    all()
        .iter()
        .map(|n| (n, n.signature.iter().filter(|s| ids.binary_search(&s.as_str()).is_ok()).count()))
        .filter(|(n, k)| *k >= n.min_match)
        .max_by_key(|(_, k)| *k)
        .map(|(n, _)| n)
}

pub fn applies(g: &Game, p: u8, vs: &str) -> bool {
    match vs {
        "any" => true,
        "fast" | "slow" | "not_slow" => match opp_colors(g, p).and_then(profile) {
            Some(pr) => match vs {
                "fast" => pr.fast >= 0.5,
                "slow" => pr.slow >= 0.5,
                _ => pr.slow < 0.5,
            },
            None => vs == "not_slow",
        },
        _ => false,
    }
}

pub fn id_is(g: &Game, u: Uid, id: &str) -> bool {
    g.c(u).d.id == id
}

/// Logit nudges for the moves.
pub fn logits(n: &DeckNote, g: &Game, p: u8, actions: &[Action]) -> Vec<f64> {
    let mut out = vec![0.0; actions.len()];
    for r in n.rules.iter().filter(|r| applies(g, p, &r.vs)) {
        match r.kind.as_str() {
            "want" => {
                // an engine card with no copy in play yet: +logit to play it, half of it to use its ability
                for (i, a) in actions.iter().enumerate() {
                    match a {
                        Action::Play(u) if r.cards.iter().any(|c| id_is(g, *u, c)) => {
                            let id = g.c(*u).d.id;
                            if !g.pl(p).play.iter().any(|&x| id_is(g, x, id)) {
                                out[i] += r.logit;
                            }
                        }
                        Action::GenAbility(u, _) if r.cards.iter().any(|c| id_is(g, *u, c)) => out[i] += 0.5 * r.logit,
                        _ => {}
                    }
                }
            }
            "bias" => {
                let k = r.move_kind.as_deref().unwrap_or("");
                for (i, a) in actions.iter().enumerate() {
                    if a.kind() == k {
                        out[i] += r.logit;
                    }
                }
            }
            "combo" => {
                if g.pl(p).turns_taken < r.from_turn {
                    continue;
                }
                let (first, then) = (r.first.as_deref().unwrap_or(""), r.then.as_deref().unwrap_or(""));
                let op = g.chars(1 - p);
                let kill = op.iter().filter(|&&u| ab::willpower(g, u) - g.c(u).damage <= 3).count();
                let dmg = op.iter().filter(|&&u| g.c(u).damage > 0).count();
                let then_cost = g.pl(p).hand.iter().find(|&&u| id_is(g, u, then)).map(|&u| g.c(u).d.cost);
                for (i, a) in actions.iter().enumerate() {
                    let (u, singers): (Uid, &[Uid]) = match a {
                        Action::Play(u) => (*u, &[]),
                        Action::Sing(u, s) => (*u, s.as_slice()),
                        _ => continue,
                    };
                    if id_is(g, u, first) {
                        let Some(tc) = then_cost else { continue };
                        let ink_left = g.ink_available(p) - if matches!(a, Action::Play(_)) { g.c(u).d.cost } else { 0 };
                        let singer_left = g.chars(p).into_iter().any(|c| {
                            !singers.contains(&c) && !g.c(c).exerted && g.is_dry(c) && ab::singer_value(g, c) >= tc
                        });
                        if (ink_left >= tc || singer_left) && kill >= r.min_kill {
                            out[i] += r.logit;
                        }
                    } else if id_is(g, u, then) && dmg >= 2 {
                        out[i] += r.logit;
                    }
                }
            }
            _ => {}
        }
    }
    out
}

/// The inks left after the no_ink rules (unchanged if they would leave none).
pub fn filter_inks(n: &DeckNote, g: &Game, p: u8, inks: Vec<Action>) -> Vec<Action> {
    let keep_out: Vec<&str> = n
        .rules
        .iter()
        .filter(|r| r.kind == "no_ink" && applies(g, p, &r.vs))
        .flat_map(|r| r.cards.iter().map(|s| s.as_str()))
        .collect();
    if keep_out.is_empty() {
        return inks;
    }
    let other: Vec<Action> = inks
        .iter()
        .filter(|a| match a {
            Action::Ink(u) => !keep_out.contains(&g.c(*u).d.id),
            _ => true,
        })
        .cloned()
        .collect();
    if other.is_empty() {
        inks
    } else {
        other
    }
}

/// A preferred answer to an effect choice, if a prefer rule names one of the offered cards.
pub fn prefer(n: &DeckNote, g: &Game, p: u8, kind: &str, options: &[Choice]) -> Option<usize> {
    for r in n.rules.iter().filter(|r| r.kind == "prefer" && r.choice.as_deref() == Some(kind) && applies(g, p, &r.vs)) {
        for c in &r.cards {
            if let Some(j) = options.iter().position(|o| matches!(o, Choice::Card(u) if g.c(*u).owner == p && id_is(g, *u, c))) {
                return Some(j);
            }
        }
    }
    None
}

/// The cards the plan keeps in the opening hand (one copy each): taken out of the cards the mulligan sends back.
/// The ink_plan rule's `cards` name them (`mull_keep` in the file); without it, the leviathan plan's old list.
pub fn plan_mulligan(n: &DeckNote, g: &Game, hand: &[Uid], back: Vec<Uid>) -> Vec<Uid> {
    use super::leviathan::{RETRO, RIVERA, TORN};
    let Some(r) = n.rules.iter().find(|r| r.kind == "ink_plan" && r.plan.as_deref() == Some("leviathan")) else {
        return back;
    };
    let keep: Vec<&str> = match &r.mull_keep {
        Some(ids) => ids.iter().map(|s| s.as_str()).collect(),
        None => vec![RIVERA, TORN, RETRO, "13-81"],
    };
    let mut out = back.clone();
    if let Some(send) = &r.mull_send {
        for &u in hand {
            if !out.contains(&u) && send.iter().any(|id| id_is(g, u, id)) {
                out.push(u);
            }
        }
    }
    for id in keep {
        let kept = hand.iter().any(|&u| id_is(g, u, id) && !back.contains(&u));
        if !kept {
            if let Some(i) = out.iter().position(|&u| id_is(g, u, id)) {
                out.remove(i);
            }
        }
    }
    out
}

/// The deck's own inking, if its note has an ink_plan rule: Some(Some(ink move)), Some(None) = don't ink this
/// turn, None = no plan (the general ink choice decides).
pub fn ink_plan(n: &DeckNote, g: &Game, p: u8, inks: &[Action]) -> Option<Option<Action>> {
    let r = n.rules.iter().find(|r| r.kind == "ink_plan" && applies(g, p, &r.vs))?;
    match r.plan.as_deref() {
        Some("leviathan") => Some(leviathan_ink(g, p, inks)),
        _ => None,
    }
}

/// What a card of ours costs to play now (Olaf and Stegmutt get cheaper off the discard).
pub fn real_cost(g: &Game, p: u8, u: Uid) -> i32 {
    let d = g.c(u).d;
    if d.ctype == crate::cards::CardType::Character {
        g.char_cost(p, u, d.cost)
    } else {
        g.other_cost(p, u)
    }
}

/// The leviathan ink plan's `keep` overrides (deck_notes.json), if any.
fn leviathan_overrides() -> Option<&'static std::collections::HashMap<String, f64>> {
    static K: OnceLock<Option<&'static std::collections::HashMap<String, f64>>> = OnceLock::new();
    *K.get_or_init(|| {
        all().iter().flat_map(|n| n.rules.iter()).find(|r| r.kind == "ink_plan" && r.plan.as_deref() == Some("leviathan")).and_then(|r| r.keep.as_ref())
    })
}

/// Emerald/Ruby (Olaf, Retro Evolution Device, The Leviathan): how much the plan wants to keep a card in hand.
/// One copy of each engine piece is worth a lot, extra copies and the dead cards little.
fn leviathan_keep(g: &Game, p: u8, u: Uid) -> f64 {
    use super::leviathan::{LEVIATHAN, MMS, OLAF, PHILLIP, RETRO, RIVERA, TORN};
    let pl = g.pl(p);
    let ink_now = pl.inkwell.len() as i32;
    let has = |zone: &[Uid], id: &str| zone.iter().any(|&u| id_is(g, u, id));
    let dev_out = has(&pl.play, RETRO);
    let opp = g.chars(1 - p);
    let hurt = opp.iter().any(|&x| g.c(x).damage > 0);
    let id = g.c(u).d.id;
    // the other copies in hand: with one or more, this card is a spare (the moves offer one copy of each card)
    let nth = pl.hand.iter().filter(|&&v| v != u && g.c(v).d.id == id).count();
    let mut v = match id {
        RETRO => if dev_out || nth > 0 { 2.5 } else { 9.0 },
        OLAF => [8.0, 5.0, 3.0][nth.min(2)],
        LEVIATHAN => if nth > 0 { 1.0 } else { 8.5 },
        PHILLIP => {
            if nth > 0 {
                2.5
            } else if opp.len() >= 2 || hurt || has(&pl.hand, MMS) {
                6.0
            } else {
                4.5
            }
        }
        MMS => if nth > 0 { 4.0 } else if opp.is_empty() { 4.5 } else { 5.5 },
        "13-101" => if nth > 0 { 2.0 } else if hurt || has(&pl.hand, MMS) { 5.0 } else { 3.0 }, // To Wither a Flower
        "12-123" => 3.5,          // Hercules
        "13-81" => 6.5,           // Tod: draw 2, discard 1
        "11-94" => 6.0,           // Strike a Good Match
        "14-89" => 5.5,           // Max Goof
        "12-87" => 5.0,           // Lyle
        "9-96" | "12-129" => 5.0, // Improvise, Inner Strength: 1-ink cards that make Olaf cheaper
        "14-96" => 4.5,           // Another Tale to Spin
        "12-113" => 4.5,          // Roller Bob
        "11-79" => 3.5,           // Stegmutt
        "12-95" => 3.0,           // Strange Things
        RIVERA => if has(&pl.play, RIVERA) || nth > 0 { 1.0 } else if pl.turns_taken <= 5 { 7.0 } else { 4.0 },
        TORN => if has(&pl.play, TORN) || nth > 0 { 1.5 } else { 7.5 },
        _ => 4.0 + 0.2 * g.c(u).d.cost as f64,
    };
    // the overrides are for a first copy: a spare, or a second copy of an item already in play, keeps the built-in value
    if nth == 0 && !has(&pl.play, id) {
        if let Some(&k) = leviathan_overrides().and_then(|m| m.get(id)) {
            v = k;
        }
    }
    // a card that uses this turn's ink well is worth more now
    let c = real_cost(g, p, u);
    if c <= ink_now + 1 && c >= ink_now {
        v += 0.75;
    }
    v
}

/// Emerald/Ruby inking. The general ink choice goes by printed cost, so it inks Olaf (9, but really 9 minus the
/// actions in the discard), the Device (the way to The Leviathan) and the card draw, stops at 9 ink with the
/// 10-cost Leviathan in hand, and a blanket "never ink Prince Phillip" pushed it to ink its only play of the turn.
/// Here the card with the lowest keep value is inked, and inking goes on to 10 while The Leviathan is in hand.
fn leviathan_ink(g: &Game, p: u8, inks: &[Action]) -> Option<Action> {
    use super::leviathan::{LEVIATHAN, RETRO};
    let pl = g.pl(p);
    let ink_now = pl.inkwell.len() as i32;
    let has = |zone: &[Uid], id: &str| zone.iter().any(|&u| id_is(g, u, id));
    let lev = has(&pl.hand, LEVIATHAN);
    let dev_out = has(&pl.play, RETRO);
    // every ink is a card: go past 6 only for a card in hand that needs it (The Leviathan counts only while there
    // is no Device to bring it in)
    let dev = dev_out || has(&pl.hand, RETRO);
    let need = pl.hand.iter().filter(|&&u| !(dev && id_is(g, u, LEVIATHAN))).map(|&u| real_cost(g, p, u)).max().unwrap_or(0);
    let target = need.clamp(6, 10);
    if ink_now >= target {
        return None;
    }
    let keep = |a: &Action| match a {
        Action::Ink(u) => leviathan_keep(g, p, *u),
        _ => unreachable!(),
    };
    let best = inks.iter().min_by(|a, b| keep(a).partial_cmp(&keep(b)).unwrap())?;
    // the only card to ink is an engine piece: keep it once there is ink to work with, unless The Leviathan
    // needs the 10th ink
    if keep(best) >= 7.0 && ink_now >= 5 && !(lev && !dev_out && ink_now >= 8) {
        return None;
    }
    Some(best.clone())
}

/// The plan's answer to "choose and discard a card" (Tod, Lyle, Strike a Good Match, Max Goof's song): the card
/// with the lowest keep value, an action before another card of the same value (it makes Olaf cheaper).
pub fn plan_discard(n: &DeckNote, g: &Game, p: u8, kind: &str, options: &[Choice]) -> Option<usize> {
    if !matches!(kind, "discard_own" | "discard_song_draw2") {
        return None;
    }
    let r = n.rules.iter().find(|r| r.kind == "ink_plan" && applies(g, p, &r.vs))?;
    if r.plan.as_deref() != Some("leviathan") {
        return None;
    }
    let val = |o: &Choice| match o {
        Choice::Card(u) if g.c(*u).owner == p => {
            Some(leviathan_keep(g, p, *u) - if g.c(*u).d.ctype == crate::cards::CardType::Action { 0.3 } else { 0.0 })
        }
        _ => None,
    };
    if options.iter().any(|o| val(o).is_none()) {
        return None;
    }
    (0..options.len()).min_by(|&a, &b| val(&options[a]).partial_cmp(&val(&options[b])).unwrap())
}

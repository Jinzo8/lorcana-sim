//! Deck notes: lessons about piloting a deck (rust/data/deck_notes.json), applied by every human-style bot whose own
//! deck matches a note's signature cards, whatever the deck is called. The search bots get them through the bot
//! they wrap (move ranking, inking, effect choices); the rollout bots don't use them.
//!
//! Rule types ("vs": "any", "fast", "slow" or "not_slow", from the opponent's shown colours, lorcana/matchup.py profile share >= 0.5):
//!   no_ink  {cards, weight}                  add `weight` to these cards' keep value when choosing what to ink
//!   bias    {kind, logit}                    add logit to every move of this kind ("challenge", "quest", "play", ...)
//!   combo   {first, then, from_turn, min_kill, logit}
//!                                            from own turn `from_turn`, +logit to `first` when `then` is in hand, can
//!                                            still be cast this turn and the two together banish `min_kill`+
//!                                            characters (1 + 2 damage), and +logit to `then` on 2+ damaged characters
//!   prefer  {choice, cards, weight}          play_from_discard: add `weight` to these cards' evaluation
//! Every rule is a weight, never a hard rule: the bot (and the search above it) can still go against it.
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
    #[serde(default)]
    pub choice: Option<String>,
    /// no_ink: keep value added to these cards when picking the ink (lowest is inked; a needed card gets +4);
    /// prefer: evaluation points added to these cards' option. Weights, not hard rules: a big enough reason wins.
    #[serde(default)]
    pub weight: f64,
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
        let f: File = serde_json::from_str(include_str!("../../data/deck_notes.json")).expect("deck_notes.json");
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

fn applies(g: &Game, p: u8, vs: &str) -> bool {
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

fn id_is(g: &Game, u: Uid, id: &str) -> bool {
    g.c(u).d.id == id
}

/// Logit nudges for the moves.
pub fn logits(n: &DeckNote, g: &Game, p: u8, actions: &[Action]) -> Vec<f64> {
    let mut out = vec![0.0; actions.len()];
    for r in n.rules.iter().filter(|r| applies(g, p, &r.vs)) {
        match r.kind.as_str() {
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

/// Extra keep value for each ink move from the no_ink rules (None when no rule applies).
pub fn ink_bias(n: &DeckNote, g: &Game, p: u8, inks: &[Action]) -> Option<Vec<f64>> {
    let rules: Vec<&Rule> = n.rules.iter().filter(|r| r.kind == "no_ink" && applies(g, p, &r.vs)).collect();
    if rules.is_empty() {
        return None;
    }
    Some(
        inks.iter()
            .map(|a| match a {
                Action::Ink(u) => rules.iter().filter(|r| r.cards.iter().any(|c| id_is(g, *u, c))).map(|r| r.weight).sum(),
                _ => 0.0,
            })
            .collect(),
    )
}

/// A weighted answer to an effect choice: for "play_from_discard", GreedyPolicy's own scoring (the position after the
/// card enters play) plus `weight` for the cards a prefer rule names. None: no prefer rule for this choice.
pub fn prefer(n: &DeckNote, g: &Game, p: u8, kind: &str, options: &[Choice]) -> Option<usize> {
    if kind != "play_from_discard" {
        return None;
    }
    let rules: Vec<&Rule> =
        n.rules.iter().filter(|r| r.kind == "prefer" && r.choice.as_deref() == Some(kind) && applies(g, p, &r.vs)).collect();
    if rules.is_empty() {
        return None;
    }
    let opts: Vec<Uid> = options.iter().filter_map(|o| if let Choice::Card(u) = o { Some(*u) } else { None }).collect();
    if opts.len() != options.len() || opts.is_empty() {
        return None;
    }
    let bonus = |u: Uid| -> f64 {
        rules.iter().filter(|r| r.cards.iter().any(|c| id_is(g, u, c))).map(|r| r.weight).sum()
    };
    let best = super::greedy::play_from_discard_pick(g, p, &opts, &bonus)?;
    options.iter().position(|o| matches!(o, Choice::Card(u) if *u == best))
}

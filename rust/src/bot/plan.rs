//! Plan-level search: goals for the next few turns.
//!
//! The move search (bot/search.rs) judges one move at a time: after the candidate, the rest of our turn and the
//! turns after it are played by the rollout bot's own instincts, whatever the candidate was meant to set up. With a
//! plan, the searching bot first picks a goal for this turn and the next ones, by search, and then searches its
//! moves with that goal driving our side of every rollout, so a move is judged by the line it starts.
//!
//! A goal is a general direction, not a scripted line: a logit nudge (in nats, times the plan weight) on top of the
//! bot's own move scores. The search picks the goal by rolling out each one (our side plays with that goal's nudge
//! for our turn and our next turns; the opponent plays as usual) and scoring the leaves as usual; `Goal::None`, the
//! bot as it is, is always one of the choices, so a goal is only followed when the rollouts say it wins more.
//!
//!   race       quest, play lore, skip challenges that don't clear a real quester
//!   stabilize  clear their questers, keep our characters out of reach (don't quest into a banish), build a wall
//!   develop    spend the ink on board (characters, items, songs), don't throw characters away
//!   assemble   dig for the pieces: play / use / sing the cards that draw, look at the top of the deck or search
//!              it (read from the card text), keep the board safe (no quests into a banish, no losing trades),
//!              hold cards rather than flood the board. General: any deck's draw and dig cards count, so it
//!              serves combo decks (Emerald/Ruby Leviathan) and control decks looking for answers alike.
//!   combo      put the combo together: keep setup pieces and payoffs in hand (ink the rest), ink every turn, play
//!              setup pieces, push the payoff, use item/character abilities, keep characters alive, no losing trades

use serde::{Deserialize, Serialize};

use super::fundamentals::{kills, threatened};
use crate::abilities as ab;
use crate::cards::CardType;
use crate::game::{Action, Game};

#[derive(Clone, Copy, Debug, PartialEq, Eq, Default, Serialize, Deserialize, Hash, PartialOrd, Ord)]
#[serde(rename_all = "lowercase")]
pub enum Goal {
    #[default]
    None,
    Race,
    Stabilize,
    Develop,
    Assemble,
    Combo,
}

impl Goal {
    pub const ALL: [Goal; 6] = [Goal::None, Goal::Race, Goal::Stabilize, Goal::Develop, Goal::Assemble, Goal::Combo];

    pub fn name(self) -> &'static str {
        match self {
            Goal::None => "none",
            Goal::Race => "race",
            Goal::Stabilize => "stabilize",
            Goal::Develop => "develop",
            Goal::Assemble => "assemble",
            Goal::Combo => "combo",
        }
    }

    pub fn parse(s: &str) -> Option<Goal> {
        Goal::ALL.into_iter().find(|g| g.name() == s.trim().to_ascii_lowercase())
    }
}

/// (attacker survives, target banished)
fn trade(g: &Game, att: crate::state::Uid, tgt: crate::state::Uid) -> (bool, bool) {
    let k = kills(g, att, tgt, 0, true);
    let back = (ab::challenge_damage(g, tgt, false) - ab::resist(g, att)).max(0);
    let dies = back >= ab::willpower(g, att) - g.c(att).damage;
    (!dies, k)
}

/// Does the card dig: draw, look at the top of a deck, search the deck or put cards into the hand (card text).
/// Combo setup pieces (played on the way to the payoff) and payoffs (the turn the combo goes off): the
/// Emerald/Ruby Leviathan line (bot/leviathan.rs). Any 7+ cost card also counts as a payoff to hold.
const SETUP: [&str; 2] = [super::leviathan::OLAF, super::leviathan::RETRO];
const PAYOFF: [&str; 3] = [super::leviathan::LEVIATHAN, super::leviathan::PHILLIP, super::leviathan::MMS];

fn is_setup(g: &Game, u: crate::state::Uid) -> bool {
    SETUP.contains(&g.c(u).d.id)
}

fn is_payoff(g: &Game, u: crate::state::Uid) -> bool {
    let d = &g.c(u).d;
    PAYOFF.contains(&d.id) || d.cost >= 7
}

pub fn digs(g: &Game, u: crate::state::Uid) -> bool {
    digs_text(g.c(u).d.text)
}

/// Does this card text give its owner cards? A draw that only an opponent makes doesn't count (Goliath - Clan
/// Leader, Ink Amplifier).
pub fn digs_text(text: &str) -> bool {
    let t = text.to_ascii_lowercase().replace("an opponent draws", "").replace("they draw", "").replace("they've drawn", "");
    t.contains("draw") || t.contains("look at the top") || t.contains("search your deck") || t.contains("into your hand")
}

/// The goal's nudge for each move, in nats (times `w`). Ink and End get 0, except where noted.
pub fn logits(g: &Game, p: u8, actions: &[Action], goal: Goal, w: f64) -> Vec<f64> {
    if goal == Goal::None || w == 0.0 {
        return vec![0.0; actions.len()];
    }
    let ink = g.ink_available(p);
    let can_spend = actions.iter().any(|a| matches!(a, Action::Play(_) | Action::Shift(..) | Action::Sing(..)));
    actions
        .iter()
        .map(|a| {
            let s = match goal {
                Goal::None => 0.0,
                Goal::Race => match a {
                    Action::Quest(u) => 1.0 + 0.25 * ab::lore_value(g, *u) as f64,
                    Action::Play(u) | Action::Shift(u, ..) if g.c(*u).d.ctype == CardType::Character => {
                        0.2 * g.c(*u).d.lore as f64
                    }
                    Action::Challenge(att, tgt) => {
                        let (lives, k) = trade(g, *att, *tgt);
                        if k && lives && ab::lore_value(g, *tgt) >= 2 {
                            0.0
                        } else {
                            -1.0
                        }
                    }
                    _ => 0.0,
                },
                Goal::Stabilize => match a {
                    Action::Challenge(att, tgt) => {
                        let (lives, k) = trade(g, *att, *tgt);
                        match (k, lives) {
                            (true, true) => 1.0 + 0.25 * ab::lore_value(g, *tgt) as f64,
                            (true, false) => 0.25 * ab::lore_value(g, *tgt) as f64,
                            (false, _) => -1.0,
                        }
                    }
                    Action::Quest(u) => {
                        if threatened(g, *u, 0) {
                            -1.0
                        } else {
                            0.0
                        }
                    }
                    Action::Play(u) | Action::Shift(u, ..) => match g.c(*u).d.ctype {
                        CardType::Character => 0.3 + 0.1 * g.c(*u).d.willpower.min(8) as f64,
                        _ => 0.3,
                    },
                    Action::Sing(..) => 0.3,
                    _ => 0.0,
                },
                Goal::Develop => match a {
                    Action::Play(u) | Action::Shift(u, ..) => 0.7 + 0.1 * g.c(*u).d.cost.min(8) as f64,
                    Action::Sing(..) => 0.7,
                    Action::Quest(u) => {
                        if threatened(g, *u, 0) {
                            -0.75
                        } else {
                            0.0
                        }
                    }
                    Action::Challenge(att, tgt) => {
                        let (lives, k) = trade(g, *att, *tgt);
                        if lives {
                            0.0
                        } else if k {
                            -0.5
                        } else {
                            -1.0
                        }
                    }
                    Action::End if can_spend && ink > 0 => -0.5,
                    _ => 0.0,
                },
                Goal::Assemble => match a {
                    Action::Play(u) | Action::Shift(u, ..) | Action::Sing(u, _) => {
                        if digs(g, *u) {
                            1.0
                        } else if g.c(*u).d.ctype == CardType::Character {
                            -0.2
                        } else {
                            0.0
                        }
                    }
                    Action::Ability(u, ..) | Action::GenAbility(u, _) => {
                        if digs(g, *u) {
                            1.0
                        } else {
                            0.0
                        }
                    }
                    Action::Quest(u) => {
                        if threatened(g, *u, 0) {
                            -0.75
                        } else {
                            0.0
                        }
                    }
                    Action::Challenge(att, tgt) => {
                        let (lives, k) = trade(g, *att, *tgt);
                        if lives && k {
                            0.0
                        } else {
                            -1.0
                        }
                    }
                    _ => 0.0,
                },
                Goal::Combo => match a {
                    Action::Ink(u) => {
                        if is_setup(g, *u) || is_payoff(g, *u) {
                            -1.5
                        } else {
                            0.5
                        }
                    }
                    Action::Play(u) | Action::Shift(u, ..) => {
                        if is_setup(g, *u) {
                            1.0
                        } else if is_payoff(g, *u) {
                            1.5
                        } else {
                            match g.c(*u).d.ctype {
                                CardType::Item => 0.5,
                                _ => 0.0,
                            }
                        }
                    }
                    Action::Ability(..) | Action::GenAbility(..) => 0.5,
                    Action::Quest(u) => {
                        if threatened(g, *u, 0) {
                            -1.0
                        } else {
                            0.0
                        }
                    }
                    Action::Challenge(att, tgt) => {
                        let (lives, k) = trade(g, *att, *tgt);
                        if lives && k {
                            0.0
                        } else {
                            -1.0
                        }
                    }
                    Action::End if !g.pl(p).inked && actions.iter().any(|x| matches!(x, Action::Ink(_))) => -1.0,
                    _ => 0.0,
                },
            };
            w * s
        })
        .collect()
}

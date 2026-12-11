//! Questing into a free kill (results/spectate-2026-12-10, evening batch).
//!
//! A quest exerts the character, and an exerted character can be challenged on the opponent's next turn. Strong
//! players keep a character home when an opposing character could banish it and survive the hit back: of the
//! characters the search bot quested with but humans left ready, 63% were exposed that way, against 47% of the ones
//! both quested with. The rollouts see the opponent's reply, but the rollout bot does not always take the free kill,
//! so the search undervalues the risk.
//!
//! `risk` is what the quest stands to lose, in lore: the character's `worth`, less the lore the quest gains now and
//! the lore the killer gives up by challenging instead of questing. The search (`SearchConfig::expose`) subtracts
//! `expose` x risk from the quest's score (chance to win). It is a weight, not a rule: a quest that wins the lore race
//! or a character worth little still quests.

use super::control;
use crate::abilities as ab;
use crate::game::{Action, Game};
use crate::state::Uid;

/// Opposing characters that could challenge `u` (once exerted) next turn, banish it, and survive.
pub fn killers(g: &Game, u: Uid) -> Vec<Uid> {
    let me = g.c(u).owner;
    let o = Game::opp(me);
    g.pl(o)
        .play
        .iter()
        .copied()
        .filter(|&a| {
            let c = g.c(a);
            c.d.is_char()
                && ab::can_challenge(g, a)
                && ab::can_be_challenged(g, u, Some(a))
                && (!ab::has_evasive(g, u) || ab::has_evasive(g, a))
                && control::kills(g, a, u)
                && !control::kills_back(g, a, u)
        })
        .collect()
}

/// A ready character of ours with Bodyguard that stays home shields the others: it must be challenged first.
fn guarded(g: &Game, u: Uid) -> bool {
    let me = g.c(u).owner;
    g.pl(me).play.iter().any(|&b| b != u && g.c(b).d.is_char() && !g.c(b).exerted && ab::has_bodyguard(g, b))
}

/// Lore the quest by `u` stands to lose (0 when nothing can take a free kill on it).
pub fn risk(g: &Game, u: Uid) -> f64 {
    if guarded(g, u) {
        return 0.0;
    }
    let ks = killers(g, u);
    if ks.is_empty() {
        return 0.0;
    }
    // the cheapest killer to send: the one that gives up the least lore by challenging
    let given_up = ks.iter().map(|&a| ab::lore_value(g, a).max(0)).min().unwrap_or(0) as f64;
    let gain = ab::lore_value(g, u).max(0) as f64;
    (control::worth(g, u) - gain - given_up).max(0.0)
}

/// `risk` of each action (0 for anything but a quest).
pub fn quest_risks(g: &Game, acts: &[Action]) -> Vec<f64> {
    acts.iter().map(|a| if let Action::Quest(u) = *a { risk(g, u) } else { 0.0 }).collect()
}

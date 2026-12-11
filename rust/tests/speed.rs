//! Shortcuts the engine takes for speed must agree with the slow paths they skip.
use lorcana::cards::deck;
use lorcana::game::{Action, Game};
use lorcana::policy::{AskInfo, Choice, Policy, RandomPolicy};
use lorcana::state::Uid;

/// A random player that, at every decision, checks `quest_actions` against the quests of `legal_actions`.
struct Check(RandomPolicy);
impl Policy for Check {
    fn mulligan(&mut self, g: &Game, p: u8, hand: &[Uid]) -> Vec<Uid> {
        self.0.mulligan(g, p, hand)
    }
    fn choose_action(&mut self, g: &Game, p: u8, actions: &[Action]) -> usize {
        let full: Vec<Action> = g.legal_actions().into_iter().filter(|a| matches!(a, Action::Quest(_))).collect();
        assert_eq!(g.quest_actions(), full, "turn {}", g.turn);
        self.0.choose_action(g, p, actions)
    }
    fn choose(&mut self, g: &Game, p: u8, kind: &'static str, options: &[Choice], info: &AskInfo) -> Option<usize> {
        self.0.choose(g, p, kind, options, info)
    }
}

#[test]
fn quest_actions_match_legal_actions() {
    let decks = ["amber-steel-worlds", "detectives-worlds", "emerald-steel-mexico", "princess-aggro-worlds", "amethyst-ruby-glasgow", "circle-of-life-worlds", "amethyst-steel-ccq"];
    for (i, a) in decks.iter().enumerate() {
        let b = decks[(i + 1) % decks.len()];
        for s in 0..8u64 {
            let (da, db) = (deck(a).unwrap(), deck(b).unwrap());
            let mut g = Game::new(
                [&da, &db],
                [Box::new(Check(RandomPolicy::new(s * 2 + 1, None))), Box::new(Check(RandomPolicy::new(s * 2 + 2, None)))],
                s,
                Some((s % 2) as u8),
            );
            g.play_game();
        }
    }
}

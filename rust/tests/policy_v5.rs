//! The v5 policy model reads only what the mover can see, and the v5 bots play full games.
use std::sync::atomic::{AtomicUsize, Ordering};

use lorcana::bot::greedy::quick;
use lorcana::bot::human::{bot_config, HumanPolicy};
use lorcana::bot::search::determinize;
use lorcana::cards::deck;
use lorcana::learn::policy::{observe, order_scores, policy_net_fast};
use lorcana::policy::{AskInfo, Choice, Policy};
use lorcana::rng::PyRandom;
use lorcana::state::Uid;
use lorcana::{Action, Game};

static CHECKED: AtomicUsize = AtomicUsize::new(0);

/// Plays as a v5 bot and, at every move, checks that redealing everything the mover can't see (the opponent's
/// hidden hand and deck, the mover's deck order) changes neither the observation nor the model's move scores.
struct Checker(HumanPolicy, PyRandom);

impl Policy for Checker {
    fn mulligan(&mut self, g: &Game, p: u8, hand: &[Uid]) -> Vec<Uid> {
        self.0.mulligan(g, p, hand)
    }
    fn choose_action(&mut self, g: &Game, p: u8, actions: &[Action]) -> usize {
        if g.active == p && actions.len() > 1 {
            let ctx = self.0.ctx.borrow_mut().get(g);
            let acts: Vec<Action> = actions.iter().filter(|a| !matches!(a, Action::Ink(_))).cloned().collect();
            let (o1, s1) = (observe(g, p), policy_net_fast().scores(g, p, &acts, &ctx, None));
            for _ in 0..3 {
                let mut h = g.clone_with([quick(), quick()]);
                determinize(&mut h, p, &mut self.1);
                let (o2, s2) = (observe(&h, p), policy_net_fast().scores(&h, p, &acts, &ctx, None));
                assert_eq!(o1.dense, o2.dense, "dense features read hidden information");
                assert_eq!(o1.cards, o2.cards, "card zones read hidden information");
                assert_eq!(s1, s2, "move scores read hidden information");
            }
            CHECKED.fetch_add(1, Ordering::Relaxed);
        }
        self.0.choose_action(g, p, actions)
    }
    fn choose(&mut self, g: &Game, p: u8, kind: &'static str, options: &[Choice], info: &AskInfo) -> Option<usize> {
        self.0.choose(g, p, kind, options, info)
    }
}

#[test]
fn v5_reads_only_visible_information() {
    for (s, (da, db)) in [("porfiry", "amber-steel-worlds"), ("detectives-worlds", "emerald-ruby-worlds")].iter().enumerate() {
        let pols: [Box<dyn Policy>; 2] = [
            Box::new(Checker(HumanPolicy::new(bot_config("mooo-v5fast").unwrap(), 11 + s as u64), PyRandom::new(5))),
            Box::new(Checker(HumanPolicy::new(bot_config("mimic").unwrap(), 12 + s as u64), PyRandom::new(6))),
        ];
        let (a, b) = (deck(da).unwrap(), deck(db).unwrap());
        let mut g = Game::new([&a, &b], pols, 100 + s as u64, Some(0));
        g.play_game();
    }
    assert!(CHECKED.load(Ordering::Relaxed) > 50);
}

#[test]
fn v5_bots_play_and_order_moves() {
    for name in ["cody-v5", "matt-v5", "mooo-v5", "cody-v5fast", "mimic", "mimic-fast"] {
        let pols: [Box<dyn Policy>; 2] = [
            Box::new(HumanPolicy::new(bot_config(name).unwrap(), 1)),
            Box::new(HumanPolicy::new(bot_config("cody").unwrap(), 2)),
        ];
        let (a, b) = (deck("porfiry").unwrap(), deck("amber-steel-worlds").unwrap());
        let mut g = Game::new([&a, &b], pols, 7, Some(0));
        g.play_game();
        assert!(g.ended, "{name} did not finish a game");
    }
    // order_scores: one score per move, inks last
    let (a, b) = (deck("porfiry").unwrap(), deck("amber-steel-worlds").unwrap());
    let g = Game::new([&a, &b], [quick(), quick()], 3, Some(0));
    let acts = g.legal_actions();
    let sc = order_scores(&g, g.active, &acts, &Default::default());
    assert_eq!(sc.len(), acts.len());
    let worst = sc.iter().copied().fold(f64::INFINITY, f64::min);
    for (a, s) in acts.iter().zip(&sc) {
        if matches!(a, Action::Ink(_)) {
            assert_eq!(*s, worst);
        }
    }
}

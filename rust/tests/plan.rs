//! The turn planner (bot/plan.rs): the roster names, the fingerprint ignores what the player can't see, and planner
//! bots play whole games, alone and under the search.
use lorcana::bot::plan::{fingerprint, PlanConfig};
use lorcana::bot::roster;
use lorcana::bot::search::determinize;
use lorcana::cards::deck;
use lorcana::game::Game;
use lorcana::policy::{Policy, RandomPolicy};
use lorcana::rng::PyRandom;

#[test]
fn roster_names() {
    let s = roster::resolve("mooo+plan").unwrap();
    assert_eq!(s.plan, Some(PlanConfig::default()));
    assert!(s.search.is_none());
    let s = roster::resolve("mooo+plan:beam=16,margin=0.05").unwrap();
    let pc = s.plan.unwrap();
    assert_eq!((pc.beam, pc.margin), (16, 0.05));
    let s = roster::resolve("cody+plan:beam=4+search:depth=2").unwrap();
    assert_eq!(s.plan.unwrap().beam, 4);
    assert_eq!(s.search.unwrap().depth, 2);
    let s = roster::resolve("mooo+search+plan").unwrap();
    assert!(s.plan.is_some() && s.search.is_some());
    assert!(roster::resolve("mooo+plan:nonsense=1").is_err());
    // default: on for plain bots, off for -v4, under the search, and with -plan
    assert_eq!(roster::resolve("mooo").unwrap().plan, Some(PlanConfig::default()));
    assert!(roster::resolve("zach-search").unwrap().plan.is_some());
    assert!(roster::resolve("mooo-v4").unwrap().plan.is_none());
    assert!(roster::resolve("mooo+search").unwrap().plan.is_none());
    assert!(roster::resolve("zach").unwrap().plan.is_none());
    assert!(roster::resolve("mooo-plan").unwrap().plan.is_none());
    assert!(roster::resolve("cody-plan+search").unwrap().plan.is_none());
}

#[test]
fn fingerprint_ignores_hidden_cards() {
    let (d0, d1) = (deck("porfiry").unwrap(), deck("amber-steel-worlds").unwrap());
    let pols: [Box<dyn Policy>; 2] = [Box::new(RandomPolicy::new(1, None)), Box::new(RandomPolicy::new(2, None))];
    let mut g = Game::new([&d0, &d1], pols, 3, Some(0));
    for _ in 0..6 {
        let _ = g.take_turn();
    }
    let mut rng = PyRandom::new(11);
    for p in 0..2u8 {
        let f = fingerprint(&g, p);
        for _ in 0..5 {
            let mut h = g.clone_with([Box::new(RandomPolicy::new(1, None)), Box::new(RandomPolicy::new(2, None))]);
            determinize(&mut h, p, &mut rng);
            assert_eq!(fingerprint(&h, p), f);
        }
    }
}

fn play(a: &str, b: &str, seed: u64) -> Option<u8> {
    let (d0, d1) = (deck("porfiry").unwrap(), deck("emerald-ruby-worlds").unwrap());
    let mut g = Game::new([&d0, &d1], [roster::build(a, seed).unwrap(), roster::build(b, seed + 1).unwrap()], seed, Some(0));
    let w = g.play_game();
    assert!(g.ended);
    w
}

#[test]
fn planner_bots_finish_games() {
    for s in 0..4 {
        play("mooo+plan", "cody", s);
        play("matt", "cody+plan", s);
    }
    play("mooo+plan+search:sims=8,depth=1", "mooo", 9);
}

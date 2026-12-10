//! The search layer: bot names with search switches, and the redeal of hidden cards.
use lorcana::bot::roster::resolve;
use lorcana::bot::search::determinize;
use lorcana::cards::deck;
use lorcana::policy::RandomPolicy;
use lorcana::rng::PyRandom;
use lorcana::Game;

#[test]
fn search_switches() {
    assert!(resolve("mooo").unwrap().search.is_none());
    // CODY and MATT search one turn ahead by default, with the turn planner kept on underneath
    let c = resolve("cody").unwrap();
    assert_eq!((c.search.as_ref().unwrap().depth, c.search.as_ref().unwrap().sims), (1, 16));
    assert!(c.turnplan.is_some());
    assert!(resolve("matt-search").unwrap().search.is_none());
    assert!(resolve("matt-search").unwrap().turnplan.is_some());
    assert!(resolve("cody-classic").unwrap().search.is_none());
    assert_eq!(resolve("cody-classic").unwrap().cfg.fund, 0.0);
    assert_eq!(resolve("cody").unwrap().cfg.fund, 2.0);
    assert_eq!(resolve("mooo+search").unwrap().search.unwrap().sims, 36);
    assert_eq!(resolve("mooo+search:depth=5,leaf=eval").unwrap().search.unwrap().depth, 5);
    assert_eq!(resolve(r#"matt+search:{"sims":12}"#).unwrap().search.unwrap().sims, 12);
    assert_eq!(resolve("zach").unwrap().search.unwrap().sims, 96);
    assert!(resolve("zach-search").unwrap().search.is_none());
    assert!(resolve("mooo+search:bogus=1").is_err());
    assert!(resolve("nobody").is_err());
}

#[test]
fn redeal_keeps_counts_and_known_cards() {
    let (a, b) = (deck("porfiry").unwrap(), deck("amber-steel-worlds").unwrap());
    let mut g = Game::new([&a, &b], [Box::new(RandomPolicy::new(1, None)), Box::new(RandomPolicy::new(2, None))], 7, Some(0));
    g.setup().unwrap();
    let known = g.players[1].hand[0];
    g.players[1].known_hand.add(known);
    let mut rng = PyRandom::new(3);
    let mut pool: Vec<u8> = g.players[1].hand.iter().chain(g.players[1].deck.iter()).copied().collect();
    pool.sort();
    let mut moved = false;
    for _ in 0..5 {
        let mut h = g.clone_with([Box::new(RandomPolicy::new(1, None)), Box::new(RandomPolicy::new(2, None))]);
        determinize(&mut h, 0, &mut rng);
        let op = &h.players[1];
        assert_eq!(op.hand.len(), g.players[1].hand.len());
        assert!(op.hand.contains(&known));
        let mut after: Vec<u8> = op.hand.iter().chain(op.deck.iter()).copied().collect();
        after.sort();
        assert_eq!(after, pool);
        assert_eq!(h.players[0].hand, g.players[0].hand);
        moved |= op.hand != g.players[1].hand;
    }
    assert!(moved, "the opponent's hand was never redealt");
}

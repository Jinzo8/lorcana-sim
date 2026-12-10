//! Deck notes: matching by signature cards, and the roster switch.
use lorcana::bot::notes::for_player;
use lorcana::bot::roster::resolve;
use lorcana::cards::deck;
use lorcana::policy::RandomPolicy;
use lorcana::Game;

fn note_name(d: &str) -> Option<String> {
    let (a, b) = (deck(d).unwrap(), deck("porfiry").unwrap());
    let g = Game::new([&a, &b], [Box::new(RandomPolicy::new(1, None)), Box::new(RandomPolicy::new(2, None))], 7, Some(0));
    for_player(&g, 0).map(|n| n.name.clone())
}

#[test]
fn notes_match_by_cards() {
    assert_eq!(note_name("circle-of-life-worlds").as_deref(), Some("circle-of-life"));
    assert_eq!(note_name("emerald-ruby-worlds").as_deref(), Some("emerald-ruby"));
    for d in ["porfiry", "amber-steel-worlds", "princess-aggro-worlds", "detectives-worlds", "emerald-amethyst-red"] {
        assert_eq!(note_name(d), None, "{d}");
    }
}

#[test]
fn notes_switch() {
    assert!(resolve("mooo").unwrap().cfg.notes);
    assert!(resolve("cody+search").unwrap().cfg.notes);
    assert!(!resolve("mooo-notes").unwrap().cfg.notes);
    let z = resolve("zach-notes").unwrap();
    assert!(!z.cfg.notes && z.search.is_some());
    assert!(lorcana::bot::human::bot_config("mooo").map_or(false, |c| !c.notes));
    assert!(!resolve("mooo-v4").unwrap().cfg.notes);
}

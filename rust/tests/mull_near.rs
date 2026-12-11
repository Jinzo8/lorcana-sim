//! The learned mulligan for a close variant of a proven list (bot/mullmodel.rs deck_model `near`, BotConfig.mull_near).
//! Hayden 2026-12-11: his Emerald/Steel list, a few cards off emerald-steel-mexico (Lenny - Toy Binoculars in), got
//! the per-card human model, which knows nothing of the deck's plan.
use lorcana::bot::{mullmodel, roster};
use lorcana::cards::{by_id, deck};
use lorcana::state::Zone;
use lorcana::Game;

/// emerald-steel-mexico with its two Toulouse swapped for two Lenny, and the screenshot's opening hand.
fn variant() -> (Game, Vec<lorcana::Uid>) {
    let toulouse = by_id("14-182").unwrap().idx;
    let lenny = by_id("12-79").unwrap().idx;
    let list: Vec<u16> = deck("emerald-steel-mexico")
        .unwrap()
        .into_iter()
        .map(|i| if i == toulouse { lenny } else { i })
        .collect();
    let other = deck("amber-steel-worlds").unwrap();
    let mut g = Game::new(
        [&list, &other],
        [
            roster::build("mooo", 1).unwrap(),
            roster::build("mooo", 2).unwrap(),
        ],
        3,
        Some(0),
    );
    g.setup().unwrap();
    for u in g.pl(0).hand.clone() {
        g.move_to(u, Zone::Deck).unwrap();
    }
    let mut hand = vec![];
    for id in ["11-87", "9-201", "13-97", "11-89", "9-201", "9-78", "12-79"] {
        let want = by_id(id).unwrap().id;
        let u = *g
            .pl(0)
            .deck
            .iter()
            .find(|&&u| g.c(u).d.id == want && !hand.contains(&u))
            .unwrap();
        g.move_to(u, Zone::Hand).unwrap();
        hand.push(u);
    }
    (g, hand)
}

#[test]
fn close_variant_uses_the_proven_lists_model() {
    let (g, hand) = variant();
    assert_eq!(mullmodel::model_deck(&g, 0, &hand, 0), None);
    assert_eq!(
        mullmodel::model_deck(&g, 0, &hand, 45),
        Some("emerald-steel-mexico")
    );
    for near in [0, 45] {
        let mut s = roster::resolve("mooo+search").unwrap();
        s.cfg.mull_near = near;
        let back = roster::build_spec(&s, 1).mulligan(&g, 0, &hand);
        eprintln!(
            "near {near}: sent back {:?}",
            back.iter()
                .map(|&u| g.c(u).d.full_name())
                .collect::<Vec<_>>()
        );
    }
}

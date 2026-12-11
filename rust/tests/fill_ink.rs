//! The overlay's plan spends the turn's ink (overlay/line.rs fill_ink). Hayden's game, 2026-12-11, turn 2: 2 ready
//! ink and an ink drop, Pluto - Friendly Pooch (1), Mickey Mouse - Best in Town (1) and Grandmother Willow -
//! Ancient Advisor (2, next character 1 cheaper) in hand. The search's order was Pluto, Mickey, leaving 1 ink
//! unused; Willow first fits all three.
use lorcana::overlay::line::{policies, search_line};
use lorcana::replay::advisor::build_game;
use lorcana::Action;
use serde_json::{json, Value};

fn state() -> Value {
    let card = |id: &str, r: &str| json!({"id": id, "ref": r});
    let field = |id: &str, r: &str, exerted: bool, dry: bool| {
        json!({"id": id, "ref": r, "exerted": exerted, "damage": 0, "dry": dry, "under": [], "str_mod": 0})
    };
    json!({"me": 1, "active": 1, "first": 0, "turn": 2, "phase": "main", "cards": {}, "game_id": "fill-ink-test",
        "players": [
            {"lore": 2, "inked": false, "ink_drops": 1, "hand_count": 4, "deck_count": 52, "discard": [],
             "inkwell_count": 2, "ink_ready": 0,
             "play": [field("14-23", "o1", true, true), field("12-11", "o2", false, false)]},
            {"lore": 0, "inked": true, "ink_drops": 1, "deck_count": 51, "discard": [], "inkwell_count": 2,
             "ink_ready": 2, "chars_played": 0,
             "hand": [card("14-15", "h1"), card("9-21", "h2"), card("11-13", "h3"), card("11-20", "h4"),
                      card("12-22", "h5"), card("14-23", "h6")],
             "play": [field("9-7", "m1", false, true)]}]})
}

#[test]
fn plan_fits_willow_pluto_and_mickey_into_three_ink() {
    for seed in 1..=4u64 {
        let built = build_game(&state(), policies("mooo+search", seed, 1).unwrap(), seed).unwrap();
        let g = &built.game;
        assert_eq!(g.ink_available(1), 3);
        let ln = search_line(g, "mooo+search", seed, 1, 12).unwrap();
        let played: Vec<&str> = ln.plan.iter().filter_map(|a| match a {
            Action::Play(u) => Some(g.c(*u).d.id),
            _ => None,
        }).collect();
        for id in ["9-21", "11-13", "14-23"] {
            assert!(played.contains(&id), "seed {seed}: {id} not played in {played:?}");
        }
        assert_eq!(ln.after.ink_available(1), 0, "seed {seed}: ink left over");
    }
}

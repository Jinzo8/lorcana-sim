//! What each card's abilities do, as the feature tags of its typed effect IR (lorcana/ir.py `tags`, roadmap step 7),
//! and the two DEVEN terms built on them (lorcana/ai.py): `ability_value` (a character's repeating abilities and
//! keywords, added to its board value with weight `c_abil`) and `tag_keep_value` (keep value of a card that removes,
//! draws or cheats out cards, with weight `tag_keep`), plus `ir_dense` (lorcana/encode.py: the summed tag vectors of
//! my hand, my board and their board, for nets that opt in).
//!
//! The tags are exported from Python (rust/tools/gen_ir_tags.py -> data/ir_tags.json), in the order Python's dict
//! builds them, so `ability_value` adds the same floats in the same order.
//!
//! The weights are per thread, set by the bot that is deciding (Python swaps the global `W` to the policy's own
//! weights for the length of each `choose_action` / `choose` call, `GreedyPolicy._with_w`): `with_w` does the same.
//! Both are 0 (off) unless a bot sets them, so every other bot evaluates exactly as before.

use crate::game::Game;
use std::cell::Cell;
use std::collections::HashMap;
use std::sync::OnceLock;

static JSON: &str = include_str!("../../data/ir_tags.json");

/// ir.TAGS, in order (the index of a tag in `tags()` vectors and in `ir_dense`)
pub const TAGS: [&str; 27] = [
    "removal", "damage", "bounce", "exert", "draw", "card_advantage", "lore_gain", "lore_drain", "ramp", "buff",
    "debuff", "heal", "ready", "recursion", "cheat", "aura", "engine", "evasive", "ward", "bodyguard", "support",
    "rush", "resist", "challenger", "singer", "opaque", "unsupported",
];
pub const N_TAGS: usize = TAGS.len();
/// encode.IR_ZONES: my hand, my cards in play, the opponent's cards in play
pub const N_IR: usize = 3 * N_TAGS;

/// ai.ABIL_W: board value per unit of each repeating tag (the tags not listed weigh 0)
pub const ABIL_W: [(&str, f64); 10] = [
    ("engine", 0.8), ("aura", 0.5), ("ready", 0.3), ("ward", 0.6), ("bodyguard", 0.3), ("support", 0.3),
    ("challenger", 0.1), ("resist", 0.4), ("evasive", 0.5), ("singer", 0.1),
];

struct Card {
    /// (tag index, weight) in Python's insertion order
    tags: Vec<(usize, f64)>,
    /// encode.card_tags: min(4, weight) in TAGS order
    vec: [f64; N_TAGS],
    ability: f64,
    keep: f64,
}

fn table() -> &'static HashMap<String, Card> {
    static T: OnceLock<HashMap<String, Card>> = OnceLock::new();
    T.get_or_init(|| {
        let raw: serde_json::Value = serde_json::from_str(JSON).expect("data/ir_tags.json");
        let names: Vec<&str> = raw["tags"].as_array().unwrap().iter().map(|x| x.as_str().unwrap()).collect();
        assert_eq!(names, TAGS, "data/ir_tags.json: ir.TAGS changed, update irtags::TAGS");
        for (k, w) in raw["abil_w"].as_object().unwrap() {
            let ours = ABIL_W.iter().find(|x| x.0 == k).map(|x| x.1);
            assert_eq!(ours, w.as_f64(), "data/ir_tags.json: ai.ABIL_W[{k}] changed, update irtags::ABIL_W");
        }
        let mut out = HashMap::new();
        for (id, list) in raw["cards"].as_object().unwrap() {
            let tags: Vec<(usize, f64)> = list
                .as_array()
                .unwrap()
                .iter()
                .map(|kv| {
                    let k = kv[0].as_str().unwrap();
                    (TAGS.iter().position(|t| *t == k).expect("unknown tag"), kv[1].as_f64().unwrap())
                })
                .collect();
            let get = |name: &str| tags.iter().find(|x| TAGS[x.0] == name).map(|x| x.1).unwrap_or(0.0);
            let mut vec = [0.0; N_TAGS];
            for &(i, x) in &tags {
                vec[i] = 4.0f64.min(x);
            }
            // sum(ABIL_W[k] * min(x, 4.0) for k, x in t.items() if k in ABIL_W), from int 0
            let mut ability = 0.0;
            for &(i, x) in &tags {
                if let Some(w) = ABIL_W.iter().find(|a| a.0 == TAGS[i]) {
                    ability += w.1 * x.min(4.0);
                }
            }
            let keep = 3.0f64.min(
                get("removal") / 3.0 + 0.5 * get("draw") + get("cheat") + 0.5 * get("bounce") / 2.0
                    + 0.5 * get("card_advantage"),
            );
            out.insert(id.clone(), Card { tags, vec, ability, keep });
        }
        out
    })
}

/// ir.tags(ir.card_ir(def_id)) as (tag index, weight) pairs; empty for a card with none
pub fn tags(def_id: &str) -> &'static [(usize, f64)] {
    table().get(def_id).map(|c| c.tags.as_slice()).unwrap_or(&[])
}

/// encode.card_tags: the card's tag weights in TAGS order, each capped at 4
pub fn card_tags(def_id: &str) -> [f64; N_TAGS] {
    table().get(def_id).map(|c| c.vec).unwrap_or([0.0; N_TAGS])
}

/// ai.ability_value: board value of a character's repeating abilities and keywords
pub fn ability_value(def_id: &str) -> f64 {
    table().get(def_id).map(|c| c.ability).unwrap_or(0.0)
}

/// ai.tag_keep_value: keep value (not inking) of a card that removes, draws or cheats out cards
pub fn tag_keep_value(def_id: &str) -> f64 {
    table().get(def_id).map(|c| c.keep).unwrap_or(0.0)
}

/// encode.ir_dense(g, p): summed tag vectors of my hand, my cards in play and the opponent's cards in play, / 4
pub fn ir_dense(g: &Game, p: u8) -> Vec<f64> {
    let mut out = vec![0.0; N_IR];
    let (me, op) = (g.pl(p), g.pl(Game::opp(p)));
    for (z, cards) in [&me.hand, &me.play, &op.play].into_iter().enumerate() {
        let base = z * N_TAGS;
        for &u in cards.iter() {
            for (i, x) in card_tags(g.c(u).d.id).into_iter().enumerate() {
                if x != 0.0 {
                    out[base + i] += x / 4.0;
                }
            }
        }
    }
    out
}

// ---------------------------------------------------------------- the weights (W["c_abil"], W["tag_keep"])
/// DEVEN's ability weights: `c_abil` (ability value in a character's board value) and `tag_keep` (tag keep value
/// in the ink choice). 0 = off.
#[derive(Clone, Copy, Debug, Default, PartialEq)]
pub struct AbilW {
    pub c_abil: f64,
    pub tag_keep: f64,
}

thread_local! {
    static W: Cell<AbilW> = const { Cell::new(AbilW { c_abil: 0.0, tag_keep: 0.0 }) };
}

/// The weights in force on this thread.
pub fn w() -> AbilW {
    W.with(|c| c.get())
}

/// W["c_abil"] on this thread
pub fn c_abil() -> f64 {
    w().c_abil
}

/// Runs `f` with these weights in force (GreedyPolicy._with_w), then puts the old ones back.
pub fn with_w<R>(aw: AbilW, f: impl FnOnce() -> R) -> R {
    let old = W.with(|c| c.replace(aw));
    struct Restore(AbilW);
    impl Drop for Restore {
        fn drop(&mut self) {
            W.with(|c| c.set(self.0));
        }
    }
    let _r = Restore(old);
    f()
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn values_match_python_tests() {
        // tests/test_ability_value.py: Under the Sea keeps, 9-13 doesn't
        assert!(tag_keep_value("9-97") > 0.0);
        assert_eq!(tag_keep_value("9-13"), 0.0);
        assert_eq!(ability_value("no-such-card"), 0.0);
    }
}

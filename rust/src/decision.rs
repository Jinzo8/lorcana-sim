//! Typed decisions (lorcana/decision.py): what sort of choice an `ask` is, and what the effect does to the card
//! chosen. Python builds a `Decision` object per ask; here the bots read the same fields from the kind's table row
//! and the overrides in `AskInfo` (effect=, polarity=, changes=, default=).

use crate::policy::AskInfo;
use crate::val::Val;

pub const HELP: i8 = 1;
pub const HURT: i8 = -1;
pub const NEUTRAL: i8 = 0;

/// decision.LEGACY: legacy kind -> (typed kind, polarity, default effect). Unknown kinds: ("target", 0, None).
pub fn legacy(kind: &str) -> (&'static str, i8, Option<&'static str>) {
    match kind {
        // optional yes/no
        "may_effect" => ("optional", NEUTRAL, None),
        "may_pay" => ("optional", NEUTRAL, Some("pay_ink")),
        "may_discard_for" => ("optional", NEUTRAL, Some("discard_cost")),
        "may_draw" => ("optional", HELP, Some("draw")),
        "may_ink_top" => ("optional", HELP, Some("ink_top")),
        "may_take_revealed" => ("optional", HELP, Some("take_revealed")),
        "bodyguard_exert" | "enter_exerted" => ("optional", NEUTRAL, Some("enter_exerted")),
        // modes
        "choose_mode" => ("mode", NEUTRAL, None),
        // look at cards and keep / order them
        "scry_top" => ("scry", NEUTRAL, Some("scry")),
        "keep_card" => ("scry", HELP, Some("keep")),
        "look_take" | "may_take" => ("scry", HELP, Some("look_take")),
        // discards
        "discard_own" | "discard_from_opponent" => ("discard", HURT, Some("discard")),
        "discard_song_draw2" => ("discard", HURT, Some("discard_cost")),
        // targets that hurt the chosen card's controller
        "damage" => ("target", HURT, Some("damage")),
        "banish" | "banish_target" => ("target", HURT, Some("banish")),
        "bounce" => ("target", HURT, Some("bounce")),
        "debuff" => ("target", HURT, Some("debuff")),
        "debuff_strength" => ("target", HURT, Some("strength_down")),
        "shuffle_away" => ("target", HURT, Some("shuffle_away")),
        "cauldron" => ("target", HURT, Some("exile_discard")),
        "dino_banish" | "banish_own" => ("target", HURT, Some("banish_cost")),
        "exert_own" => ("target", HURT, Some("exert_cost")),
        "ink_own" => ("target", HURT, Some("ink_target")),
        // targets that help the chosen card's controller
        "heal" => ("target", HELP, Some("heal")),
        "buff" | "pump_alien" => ("target", HELP, Some("buff")),
        "ready_target" => ("target", HELP, Some("ready")),
        "support" => ("target", HELP, Some("support")),
        "bounce_own" => ("target", HELP, Some("bounce_save")),
        "return_to_hand" | "return_song" => ("target", HELP, Some("return_to_hand")),
        "play_free" | "play_from_discard" | "song_from_discard" | "dino_play" => ("target", HELP, Some("play_free")),
        "ink_from_hand" => ("target", NEUTRAL, Some("ink_from_hand")),
        // choices hoisted out of hand-written cards (roadmap step 2); each call passes default=
        "discard_cost" => ("discard", HURT, Some("discard_cost")),
        "bottom_from_hand" => ("discard", NEUTRAL, Some("bottom_from_hand")),
        "move_to_location" | "which_location" => ("target", HELP, Some("move_to_location")),
        "boost_target" => ("target", HELP, Some("boost")),
        "ready_exert_own" => ("target", HURT, Some("exert_cost")),
        "item_cost" => ("target", HURT, Some("banish_cost")),
        "lore_from" => ("target", NEUTRAL, Some("lore_from")),
        "bottom_from_discard" => ("target", NEUTRAL, Some("bottom_from_discard")),
        "hades_tuck" => ("optional", HURT, Some("tuck")),
        "may_ink_card" => ("optional", HELP, Some("ink")),
        "may_hoisted" => ("optional", NEUTRAL, None),
        "play_from_under" => ("target", HELP, Some("play_free")),
        "pick_own" => ("target", HELP, None),
        "pick_opp" => ("target", HURT, None),
        // typed decisions with no legacy kind of their own
        "name_card" => ("name_card", NEUTRAL, Some("name_card")),
        "order" => ("order", NEUTRAL, Some("order")),
        "distribute" => ("distribute", NEUTRAL, Some("distribute")),
        _ => ("target", NEUTRAL, None),
    }
}

/// Decision.kind
pub fn tkind(kind: &str) -> &'static str {
    legacy(kind).0
}

/// Decision.polarity
pub fn polarity(kind: &str, info: &AskInfo) -> i8 {
    info.polarity.unwrap_or_else(|| legacy(kind).1)
}

/// Decision.effect (`"mods"` for a stat change; its changes are in `info.changes`)
pub fn effect(kind: &str, info: &AskInfo) -> Option<&'static str> {
    info.effect.or_else(|| legacy(kind).2)
}

/// Decision.optional (min == 0)
pub fn optional(info: &AskInfo) -> bool {
    info.may
}

/// decision.changes_polarity: +1 if a "mods" effect's changes all help the character, -1 if all hurt, 0 if mixed.
pub fn changes_polarity(changes: &Val) -> i8 {
    let (mut good, mut bad) = (0, 0);
    for ch in changes.list() {
        if ch.at(0).is_str("grant") {
            if ch.at(1).is_str("reckless") {
                bad += 1;
            } else {
                good += 1;
            }
        } else if ch.at(0).is_str("mod") {
            let n = ch.at(2).int();
            if n > 0 {
                good += 1;
            } else if n < 0 {
                bad += 1;
            }
        }
    }
    if good > 0 && bad == 0 {
        HELP
    } else if bad > 0 && good == 0 {
        HURT
    } else {
        NEUTRAL
    }
}

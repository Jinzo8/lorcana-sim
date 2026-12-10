//! Board-control arithmetic shared by the bots and the audit tools: who banishes whom in a challenge, and how much
//! lore a board threatens next turn. Rules only (no weights), judged from what is on the table.

use crate::abilities as ab;
use crate::game::Game;
use crate::state::Uid;

/// Damage `att` deals to `tgt` when `att` challenges it.
pub fn dmg_to(g: &Game, att: Uid, tgt: Uid) -> i32 {
    if g.c(tgt).tmp.get("shield") != 0 {
        return 0;
    }
    (ab::challenge_damage(g, att, true) - ab::resist(g, tgt)).max(0)
}

/// Damage `tgt` deals back to `att` in that challenge.
pub fn dmg_back(g: &Game, att: Uid, tgt: Uid) -> i32 {
    if !g.c(tgt).d.is_char() {
        return 0;
    }
    (ab::challenge_damage(g, tgt, false) - ab::resist(g, att)).max(0)
}

/// Would `att` banish `tgt` by challenging it?
pub fn kills(g: &Game, att: Uid, tgt: Uid) -> bool {
    dmg_to(g, att, tgt) >= ab::willpower(g, tgt) - g.c(tgt).damage
}

/// Would `att` be banished by the damage `tgt` deals back?
pub fn kills_back(g: &Game, att: Uid, tgt: Uid) -> bool {
    dmg_back(g, att, tgt) >= ab::willpower(g, att) - g.c(att).damage
}

/// Lore q's characters and locations make next turn if everything that may quest does (the board as it stands,
/// no new plays): the "clock" a control deck has to slow.
pub fn threat_lore(g: &Game, q: u8) -> i32 {
    let mut n = 0;
    for &u in g.pl(q).play.iter() {
        let c = g.c(u);
        if c.d.is_char() {
            if ab::can_quest(g, u) && !ab::has_reckless(g, u) {
                n += ab::lore_value(g, u).max(0);
            }
        } else if c.d.is(crate::cards::CardType::Location) {
            n += ab::lore_value(g, u).max(0);
        }
    }
    n
}

/// Turns a character is expected to keep questing when nothing answers it: the horizon of `worth`.
pub const HORIZON: f64 = 3.0;

/// What a character on the table is worth to its owner, in lore: the lore it quests for over the turns it has
/// left (at most `HORIZON`, and no more than the turns its owner needs to reach 20), plus the card and its body.
/// A control deck's removal is judged by the worth it takes off the table.
pub fn worth(g: &Game, u: Uid) -> f64 {
    let c = g.c(u);
    let q = c.owner;
    let need = (crate::game::WIN_LORE - g.pl(q).lore).max(0) as f64;
    let rate = threat_lore(g, q).max(1) as f64;
    let turns = HORIZON.min((need / rate).ceil().max(1.0));
    let lore = if ab::has_reckless(g, u) { 0 } else { ab::lore_value(g, u).max(0) };
    lore as f64 * turns + 1.0 + 0.25 * ab::strength(g, u, false).max(0) as f64 + 0.1 * (ab::willpower(g, u) - c.damage).max(0) as f64
}

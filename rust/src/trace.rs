//! Text snapshot of a game state. Must stay byte-identical to parity/py_trace.py:dump.

use crate::abilities as ab;
use crate::game::Game;
use crate::state::Uid;

pub fn join(v: &[Uid]) -> String {
    v.iter()
        .map(|u| u.to_string())
        .collect::<Vec<_>>()
        .join(",")
}

pub fn dump(g: &Game) -> String {
    let mut s = format!("T{} A{}", g.turn, g.active);
    for p in 0..2u8 {
        let pl = g.pl(p);
        let ink: Vec<String> = pl
            .inkwell
            .iter()
            .map(|&u| format!("{}:{}", u, g.c(u).exerted as u8))
            .collect();
        let play: Vec<String> = pl
            .play
            .iter()
            .map(|&u| {
                let c = g.c(u);
                format!(
                    "{}:{}:{}:{}/{}/{}:{}:{}",
                    u,
                    c.exerted as u8,
                    c.damage,
                    ab::strength(g, u, false),
                    ab::willpower(g, u),
                    ab::lore_value(g, u),
                    join(&c.under),
                    c.at
                )
            })
            .collect();
        s += &format!(
            " | P{} L{} D{} cp{} dc{} h[{}] d[{}] i[{}] x[{}] p[{}]",
            p,
            pl.lore,
            pl.ink_drops,
            pl.chars_played,
            pl.discounts.iter().sum::<i32>(),
            join(&pl.hand),
            join(&pl.deck),
            ink.join(","),
            join(&pl.discard),
            play.join(",")
        );
    }
    s
}

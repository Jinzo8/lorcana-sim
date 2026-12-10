# Focus fire as an engine piece (`mooo+search:focus=true`)

`rust/src/bot/focus.rs` lists up to two pairs of challenges on one target (a character or location) that the first
attacker cannot banish alone and the second finishes. A pair is checked by making the first challenge on a copy, and
it is cut when either attacker lost is worth as much as the target. The search (`SearchConfig::focus`, opt-in) offers
each pair as a two-move turn line, and its rollouts decide. Tests: `rust/tests/focus.rs`.

- On the human spots it offers the pair in 6 of 9, for example two attackers into Demona in 01a2617c turn 15 and into an opposing
  Merlin's Shop in 01a2616b turn 15. The search still declines most of them.
- Ladder, same build, 12 blocks against cody, matt and mooo (`search-focus` vs `search-main-1210b`, 120 paired
  games): **+1.7 ± 2.2 points** (65.8% vs 64.2%). Only 12 games went differently and 4 results flipped (3 to 1 for
  focus). It leans positive but is not proven, and it fires rarely.

Background: the focus-fire gap in `results/spectate-2026-12-10/README.md` (humans 16 turns of 252, the bot's line 4).

**On by default (Hayden, 2026-12-10)** for every bot with a search: mooo+search, zach, cody and matt. `-nofocus` or
`+search:focus=false` turns it off. The ladder gauntlet is pinned with `-nofocus`, so earlier ratings stay comparable.

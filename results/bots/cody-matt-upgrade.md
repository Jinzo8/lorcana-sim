# CODY and MATT upgrade (2026-12-10)

Hayden: "matt and cody are too bad ... can we just make them better overall", then "search ahead but only one turn".

## What changed (rust/src/bot/human.rs, rust/src/bot/roster.rs)

| | before (`cody-classic`, `matt-classic`) | now (`cody`, `matt`) |
|---|---|---|
| six fundamentals (bot/fundamentals.rs) | off | weight 2 (MOOO's) |
| mulligan (duels.ink keep rates) | sampled at temp 1.0 (CODY) / 0.5 (MATT) | temp 0: keep what people mostly keep |
| search | none | one turn: depth 1 (through the opponent's reply), 16 playouts, value-model leaf, turn planner kept underneath |
| style | | kept: CODY's challenge lean and "casual" colour read, MATT's quest/develop lean and "racer" mulligan |

`cody-search` / `matt-search` are the new bots without the search (as cheap as MOOO). The move temperature
(CODY 1.0, MATT 0.5) never applied under the turn planner, which every roster bot has used since it landed, so
it was not the problem: the paired runs with temp 0 played exactly the same games.

## Measured (league binary, proven deck pool, random decks per game, both seats; vs `mooo`)

Search for the fix, seed 500000, 2000 games each:

| bot | win % vs mooo |
|---|---|
| cody (old) | 47.3 |
| cody, fundamentals | 47.8 |
| cody, steady mulligan | 50.8 |
| cody, both | **51.6** |
| matt (old) | 48.9 |
| matt, fundamentals | 49.2 |
| matt, steady mulligan | 49.6 |
| matt, both | **50.3** |
| either, turn planner margin 0.01 | 50.1 / 49.7 (no gain) |

Confirmation on fresh seeds (700000, 2000 games each, ±2.2): new cody 49.9, new matt 49.7, classic cody 47.8,
classic matt 49.2.

One-turn search (seed 910000, 800 games each, ±3.5), about 2 core-seconds a game:

| bot | win % vs mooo |
|---|---|
| cody+search:depth=1,sims=16 (no planner) | 53.6 |
| cody+turnplan+search:depth=1,sims=16 (the new default) | **55.0** |
| matt (new default) | **54.2** |

New against old, head to head (seed 920000, 800 games each, ±3.5; built on main with the deep principles on for
both sides):

| | win % |
|---|---|
| cody vs cody-classic | **56.2** |
| matt vs matt-classic | **53.0** |

Ladder (PR 182's `ladder`, local merge, gauntlet pinned to `cody-classic-nodeep` / `matt-classic-nodeep`; 400
games each, 100 per gauntlet opponent): `matt-1turn` 1514, `cody-1turn` 1502, against `matt` 1551, `cody` 1520,
`mooo` 1500. `ladder compare` on the 300 shared games: matt-1turn minus matt -2.7 ± 6.9 points, cody-1turn minus
cody -2.7 ± 8.9. So the ladder sees no difference at its sample size; the larger paired league runs above are the
sharper test. The ladder's games are not committed here (its folder is not on main yet).

## Notes

- Opponents that used `cody`/`matt` as cheap sparring partners (distill_data, search_league, circle, handguess
  defaults) now run the search; pass `cody-search` / `cody-classic` for the old speed.
- The ladder gauntlet should pin `cody-classic-nodeep` / `matt-classic-nodeep` so its games on file still
  describe the gauntlet.

## Follow-up: larger head-to-head (2026-12-10, after PR 194's ladder run)

PR 194 rated the new bots on the ladder against the classic gauntlet and saw no gain (cody -1.5 ± 11.2, matt
-4.0 ± 9.4 points, 200 paired games each). To reconcile, new vs classic was replayed on current main (deep
principles and the Emerald/Ruby combo line on, the ladder's 9-deck proven pool) on two fresh seed sets:

| | seed 920000 (above) | 930000 | 940000 | all 2400 games |
|---|---|---|---|---|
| cody vs cody-classic | 56.2 | 50.2 | 55.1 | **53.8 ± 2.0** |
| matt vs matt-classic | 53.0 | 50.2 | 53.1 | **52.1 ± 2.0** |

Seed 920000 replays to the same 56.2% on current main, so neither the code since nor the deck pool explains the
gap: the first 800-game run was on the lucky side. The upgrade is a real but small gain, about +4 points for CODY
and +2 for MATT head to head, half what was first reported. The ladder's ±10-point paired range cannot see a
gain that size; both results agree within their error. The 800-game numbers against MOOO above likely overstate
the same way.

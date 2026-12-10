# de8er: 8-entrant Bo3 double elimination, half on Emerald/Ruby (2026-12-10, cloud)

Hayden: 8 bots, half on Emerald/Ruby (different versions OK), half on other decks (no aggro); all bots search,
the Emerald/Ruby bots with the tree search (MCTS); all other resources allowed but tiered; run it twice.

Run: `rust/target/release/bo3_league --double-elim --entries results/bo3-league/de8er/entries-de8er.json --seed S --out seed-S.jsonl`
(S = 820000, 830000; logs seed-S.txt). New: `--double-elim` takes 8 entrants (W1 1v8, 4v5, 2v7, 3v6; losers' drops
crossed to the other half; grand final with reset). Stats: `python3 tools/de8er_stats.py seed-*.jsonl`.

## Entries

Decks: only lists with tournament finishes. Emerald/Ruby: the two proven lists, `emerald-ruby-sky` (Worlds #3) and
`emerald-ruby-portugal` (Portugal Open #3), two bots each (`emerald-ruby-worlds` is a modified list, left out).
Others: the four non-aggro proven decks Amethyst/Ruby, Detectives, Amethyst/Steel, Circle of Life (ladder.rs archetypes;
Amber/Steel, Princess and Emerald/Steel are aggro). Seeded so every first-round match is Emerald/Ruby v other.

| Tier | Search size | Resources (all: policy model priors, value-model leaf, deck notes, deep principles) |
|---|---|---|
| 1 | MCTS 300 walks / flat 96 playouts, 6 cands, depth 3 | + plan search (all 5 goals), + fundamentals leaf 0.15, + E/R combo line (`-erl`) |
| 2 | MCTS 100 / flat 36, 6 cands, depth 3 | + plan search (race/stabilize/develop), + fundamentals leaf 0.15, + `-erl` |
| 3 | MCTS 30 / flat 12, 3 cands, depth 1 | + `-erl` |
| 4 | MCTS 10 / flat 4, 2-3 cands, depth 1 | nothing extra |

| Seed | Entry | Tier | Deck | Run 1 (820000) | Run 2 (830000) |
|---|---|---|---|---|---|
| 1 | ZACH-O1 | 1 flat | amethyst-ruby-glasgow | 3 | 4 |
| 2 | KRISTON-ER1 (principles 2) | 1 MCTS | emerald-ruby-sky | 5-6 | **2** |
| 3 | STARSCREEN-ER2 | 2 MCTS | emerald-ruby-portugal | 7-8 | 7-8 |
| 4 | MATT-O2 | 2 flat | detectives-worlds | 2 | **1** (8-0 in games) |
| 5 | MOOO-ER3 | 3 MCTS | emerald-ruby-sky | 7-8 | 7-8 |
| 6 | STARSCREEN-O3 | 3 flat | amethyst-steel-ccq | **1** | 3 |
| 7 | MOOO-O4 | 4 flat | circle-of-life-worlds | 5-6 | 5-6 |
| 8 | CODY-ER4 | 4 MCTS | emerald-ruby-portugal | 4 | 5-6 |

Run 1: 15 matches, 37 games, 8 min. STARSCREEN-O3 won the winners' bracket, lost the grand final 0-2 to MATT-O2 and
won the reset 2-1. Run 2: 14 matches, 32 games, 17 min. MATT-O2 won every game (8-0); KRISTON-ER1 lost W semi 2 to
STARSCREEN-O3, then beat CODY-ER4, ZACH-O1 and STARSCREEN-O3 to reach the grand final, lost 0-2.

## Per bot (games, both runs: run 1 / run 2)

| Entry | Games W-L | Quests a game | Lore a game | The Leviathan landed (won) |
|---|---|---|---|---|
| MATT-O2 | 12-5 / 8-0 | 12.6 / 17.2 | 15.6 / 20.4 | |
| STARSCREEN-O3 | 8-6 / 5-5 | 12.4 / 14.5 | 14.9 / 13.2 | |
| ZACH-O1 | 6-6 / 5-4 | 9.8 / 9.4 | 13.0 / 13.9 | |
| MOOO-O4 | 3-4 / 2-4 | 7.7 / 8.5 | 11.6 / 11.0 | |
| KRISTON-ER1 | 2-4 / 9-6 | 5.8 / 5.8 | 9.8 / 13.4 | 3 (2) / 12 (9) |
| CODY-ER4 | 5-4 / 2-5 | 5.9 / 5.6 | 13.9 / 9.4 | 5 (4) / 4 (2) |
| MOOO-ER3 | 0-4 / 1-4 | 0.8 / 6.2 | 0.8 / 8.8 | 3 (0) / 3 (1) |
| STARSCREEN-ER2 | 1-4 / 0-4 | 3.2 / 0.0 | 7.4 / 2.8 | 2 (1) / 3 (0) |

## What stood out

- **Emerald/Ruby won 11 of 37 games against the other decks (30%)**: 4 of 16 in run 1, 7 of 21 in run 2. Better than
  0-8 in de16-1, still the weaker half. A non-E/R bot won both runs; the best E/R finishes were KRISTON-ER1 2nd
  (run 2) and CODY-ER4 4th (run 1).
- **The game is The Leviathan.** It landed in 35 of 55 E/R games (per seat); E/R won 19 of those (54%) and 1 of the 20
  without it. It never landed before the E/R player's own turn 5 (usually 6-8), so E/R must survive that long.
- **E/R barely quests.** 0-6 quests a game against 8-17 for the other decks. STARSCREEN-ER2 quested 0 times in all 4
  run-2 games and placed last both runs (1-8 in games); MOOO-ER3 scored 3 lore in 4 run-1 games despite 3 Leviathans.
  STARSCREEN's leaf (fundamentals 0.15) + E/R may share the cause of the Circle of Life no-quest bug a separate thread
  is chasing; not looked at here.
- **KRISTON-ER1 is the one E/R bot that converts:** 12 Leviathans in 15 run-2 games, won 9 of them. The heaviest
  MCTS + plan search + combo line helps it set up, but it lost 0-4 in run 1's early rounds (two fast losses to MATT).
- **Tier mattered less than deck again.** Detectives (MATT-O2, tier 2) and Amethyst/Steel (STARSCREEN-O3, tier 3)
  made both grand finals; ZACH-O1 (tier 1) placed 3 and 4. MATT-O2 is the most consistent: 20-5 in games.
- One run each and deck-confounded throughout: read the placings as directions, not measurements.

## Rerun without STARSCREEN (Hayden, same day)

`entries-de8er-nostar.json`: STARSCREEN-ER2 -> ZACH-ER2 (same tier 2 MCTS settings, `zach-erl`, emerald-ruby-portugal),
STARSCREEN-O3 -> CODY-O3 (same tier 3 flat settings, amethyst-steel-ccq). Same seeds, so matches between unchanged
entries replay identically. Files `nostar-S.jsonl` / `nostar-S.txt`.

| Place | Run 1 (820000) | Run 2 (830000) |
|---|---|---|
| 1 | CODY-O3 (Amethyst/Steel) | MATT-O2 (Detectives, 8-0 in games) |
| 2 | MATT-O2 | KRISTON-ER1 (E/R Sky) |
| 3 | ZACH-O1 | ZACH-O1 |
| 4 | CODY-ER4 | CODY-ER4 |
| 5-6 | MOOO-O4, KRISTON-ER1 | ZACH-ER2, MOOO-O4 |
| 7-8 | MOOO-ER3, ZACH-ER2 | MOOO-ER3, CODY-O3 |

- Run 1 played out exactly as before with CODY-O3 in STARSCREEN-O3's seat: Amethyst/Steel won the winners' bracket,
  lost the grand final and won the reset. The deck carried that seat, not STARSCREEN.
- ZACH-ER2 did better on Portugal than STARSCREEN-ER2 (3-9 in games and 4.0 / 2.8 quests a game, against 1-8 and
  3.2 / 0.0) and reached 5-6 in run 2, but still lost to KRISTON-ER1 and CODY-ER4 in E/R mirrors.
- Emerald/Ruby won 11 of 35 games against the other decks; won 20 of the 33 games where The Leviathan landed and 2 of the 24 without it.

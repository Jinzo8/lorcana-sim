# Five more seasons of the 16-bot league (2026-12-10/11)

Same league as `results/league16/` (entries.json + decks.json, double round robin, top 8 to best-of-7 playoffs,
`rust/src/bin/league_season.rs`). Hayden asked for ten seasons; at ~25-30 core-minutes per hour of wall time that was
~8.5 h on the 4-core cloud box, so Hayden chose five full seasons. Seasons 1-5 here use seeds 2-6 (the single-season
thread used seed 1). Fixed entries (same bot and deck every season), new seed each season.

Code: engine and bots at 5caf8b9 (league16 branch), before PR 198 (focus fire on by default) and the learned-mulligan
default. `--legs 1` (single round robin) was added to league_season but not used for these runs.

Run: `drive.sh` (up to 2-3 seasons at once, 2 threads each; resumable, games already in `season-N/games.jsonl` are
skipped). Report: `python tools/league_seasons_report.py results/league16-ten/season-{1,2,3,4,5}`.

- `report-5.md`: the five seasons here (1,404 games).
- `report-6-with-seed1.md`: the same plus the single season (seed 1) from `results/league16/season-1` (1,684 games).

## Results (six seasons, seeds 1-6)

| seed | champion | final | regular-season #1 |
|---|---|---|---|
| 1 | ZACH (amber-steel-worlds) | 4-1 over KRISTON-MCTS | KRISTON-MCTS 24-6 |
| 2 | MATT-CLASSIC (princess-aggro-worlds) | 4-2 over STARSCREEN | ZACH 24-6 |
| 3 | ZACH | 4-2 over MOOO-PLAN (8 seed) | MOOO-TURNPLAN 24-6 |
| 4 | STARSCREEN (detectives-worlds) | 4-1 over MATT | ZACH 21-9 |
| 5 | ZACH | 4-1 over STARSCREEN | ZACH 23-7 |
| 6 | ZACH | 4-3 over MATT-CLASSIC | ZACH 24-6 |

- ZACH (mooo + ZACH's wider flat search, Amber/Steel) won 4 of 6 titles, reached 6 of 6 semifinals, went 134-46
  (74%) in the regular season and 14-2 in playoff series. Clear best entry.
- Next tier, each 60-62% over 180 games: MATT-CLASSIC (Princess aggro), STARSCREEN (Detectives), MOOO-TURNPLAN
  (Emerald/Steel; made the playoffs all 6 seasons but went 3-6 in series).
- Bottom: MOOO (Amber/Ruby Actions) 34%, MOOO-MCTS-PUCT (Shere Khan) 37%, MOOO-GUESS (Amber/Emerald Songs) 39%.
  The 100-iteration MCTS entries other than KRISTON-MCTS sit at 37-44%; ZACH-MCTS (300 iterations) 46%.
- Consistency: mean rank correlation between two seasons is 0.45. The top (ZACH) and the bottom are stable; the
  middle eight move a lot (KRISTON-MCTS ranked 1, 15, 5, 3, 14, 8). One season's middle standings mean little.
- Going first won 56% of regular-season games.
- Caveat: every entry is a bot *and* a deck, fixed across seasons, so this cannot separate the bot from the deck.
  ZACH's lead may be largely Amber/Steel (already the strongest list in the ladder pool). A season with decks
  rotated between bots would split the two.

## Engine gap seen on the way

ZACH v ZACH-MCTS games (Amber/Steel v Steelsong) take 10-30 minutes each, against ~10-30 core-seconds for a normal
game. A backtrace of one shows the time going into `bot::hardrules::lethal_defense` -> `Search::dfs` ->
`sim_threat` -> `quest_out` -> `Game::legal_actions` -> `challenge_targets` -> `abilities::kw` ->
`generic::granted`, which builds a `String` with `format!` on every keyword check, all inside the search's rollouts.
The lethal-defense DFS runs for every rollout move on wide boards. Caching keywords or skipping the DFS inside
rollouts would make search much cheaper on these boards.

Update (2026-12-11): keyword and aura lookups no longer build strings or walk every card in play when no aura can
touch the key, the lethal checks quest out from a quest-only move list, and game copies skip empty lists. Same seeds
give the same games (parity suite, plus 24 league games over all 16 entries compared move for move). ZACH v
ZACH-MCTS seed 2000016 (ZACH-MCTS first): 342 s -> 136 s; the 24-game slice: 841 -> 577 core-seconds. What is left is
the lethal-defense search itself (~650 positions per call, about a third of calls repeat a position already solved).
`onegame` times one league game and prints a fingerprint to compare builds.

# Live game logs (from the duels.ink overlay)

Written by `advisor/server.py` to `data/live-games/<game_id>.jsonl` (override with
`LORCANA_LOG_DIR`). One JSON object per line, each with `t` (unix time) and `type`:

| type | fields | when |
| --- | --- | --- |
| `start` | `url`, `source` (which reader recognised the game), `settings` | first state of a new game |
| `snapshot` | `state`, and on duels.ink `duels` (the raw snapshot minus images and card text) | every time the visible game state changes |
| `advice` | `state` (as sent, incl. chosen decklists), `advice` (best move, ranking, plan) | each suggestion |
| `result` | `winner`, `me`, `state` | when the game data reports a winner / game over |
| `end` | `last_state` | a new game started on the same page (game ended without a result message) |
| `flag` | `note` | you pressed "This looks wrong" (the full moment goes to `data/flagged/flags.jsonl`) |

`state` is the advisor format described at the top of `advisor/state.py`, so any snapshot can
be loaded straight into the sim with `advisor.state.build_game(state, policies)`.

What you can do with them later:
- **Advice vs. what was played:** consecutive snapshots during your turn show the move you
  actually made; compare with the `advice` given for the earlier snapshot.
- **Replay positions:** rerun `advisor.advise.advise(state)` on old snapshots after an AI change
  to see how its suggestions moved.
- **Tuning:** use positions from real games (and their outcomes) as a test set for `tune.py`-style
  weight changes, alongside self-play.
- **Opponent modelling:** opponents' revealed cards per game, to build better guessed decklists.

## Importing them as a dataset

`python tools/human_games.py` reads every log in `data/live-games/` (and duels.ink replays in `data/replays/`),
merges files of the same game, and writes `data/human/games.jsonl` (one `human-game/v1` record per game),
`data/human/decisions.jsonl` (each move with the position before it) and `data/human/report.md`. It also replays
every exactly-logged move in the sim and lists where the sim and duels.ink disagree. Notes:

- Own games on duels.ink log the exact move in `state._meta.lastAction`; spectated games (`/spectate/` pages,
  "generic" reader) don't, so their moves are worked out from snapshot diffs.
- `result.winner` is a seat (0/1) from the duels.ink reader but duels.ink's player id (1/2) from the generic reader.
- First run and findings: `results/human-games/FINDINGS.md`.

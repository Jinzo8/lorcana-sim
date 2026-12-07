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

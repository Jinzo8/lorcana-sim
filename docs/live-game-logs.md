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
| `players` | `queue`, `average_elo`, `players` ([{name, mmr, peak, games, wins, losses, inks}] for seats 0 and 1) | spectated games, at the start (from duels.ink's live games list) |
| `moves` | `entries`: duels.ink's own game log entries (`id`, `turnNumber`, `player` 1/2, `type` such as `CARD_INKED` / `CARD_PLAYED` / `CARD_ATTACK` / `CHOICE_RESOLVED` / `MULLIGAN`, `message`, `cardRefs`, `data`), each entry once | overlay 0.7.5+: whenever duels.ink sends new log entries. A spectator is sent the whole log, so it starts at turn 1 even when the overlay joined later |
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

## Spectating for data (human-opponent model)

Tick **Spectating (log only)** under the overlay's "Settings & capture" and open a game from duels.ink's live-games
spectator list. The overlay then logs the game like your own (same files, `start` lines carry `"spectate": true`)
but never asks for advice. `tools/human_model.py` reads both players' turns from spectated games (only the
opponent's from your own games, since your turns are yours) and writes `lorcana/data/human_style.json`, the
"human" style in Optimus's opponent pool (`lorcana/styles.py`).

- Background tabs update less often, so a turn may have only one snapshot. The model is built to cope: it reads
  each turn from the last snapshot before it and the last one during it (exerted characters, lore gained, our
  characters damaged or banished).
- Untested on a real spectated game yet: if the overlay shows "no game state recognised" while spectating, use
  "Download capture" and share the file so the reader can be taught the spectator format.
- Watch games through the site's own spectator page; don't script clicking through games.
## Importing them as a dataset

`python tools/human_games.py` reads every log in `data/live-games/` (and duels.ink replays in `data/replays/`),
merges files of the same game, and writes `data/human/games.jsonl` (one `human-game/v1` record per game),
`data/human/decisions.jsonl` (each move with the position before it) and `data/human/report.md`. It also replays
every exactly-logged move in the sim and lists where the sim and duels.ink disagree. Notes:

- The exact move behind each snapshot is duels.ink's `lastAction`: in the raw snapshot (`duels.lastAction`) from
  overlay 0.7, in `state._meta.lastAction` in older logs. Spectated games log it too from overlay 0.7 (source
  `duels.ink-spectate`, from the spectator feed's `takenAction`); older spectate logs (source `generic`) don't,
  so their moves are worked out from snapshot diffs. A move followed by the old position with no move is
  duels.ink's free undo and is dropped.
- `result.winner` is a seat (0/1) from the duels.ink reader but duels.ink's player id (1/2) from the generic reader.
- The move log (`moves` records) is kept per game as `move_log` in `games.jsonl`: first player, cards each player
  put back in the mulligan, and every logged move as `[turn, seat, entry type, [card ids]]`, including the turns before
  the overlay joined. Cards a player inked or played in those turns count in `deck_seen`. Not yet used to rebuild
  board positions for the turns that have no snapshot.
- First run and findings: `results/human-games/FINDINGS.md`.
- Into the Rust human move model: `rust/target/release/policy_data --decisions data/human-live/decisions.jsonl
  --out data/policy-live` turns the imported decisions into training positions for `policy_train` (flagged as live,
  scored apart as `held_out_live`). Recipe and results: `results/human-v6/README.md`.

## Replay test (checking the overlay's suggestions)

`python -m advisor.replay_check` feeds saved positions through the advisor (Python AI and the Rust search) and flags
odd suggestions: illegal steps, plan text that names or plays a card nobody has seen yet (top of a deck, a drawn
card), a Day Camp Judy-style card played before the other character, information moves after other moves, a plan
that never inks, and a second same-name card acting without "the other". It reads the regression cases in
`advisor/replay_cases/` (past overlay bugs: PR 170, 173, 184), the `advice` records and flags in these logs
(spectated games skipped), and duels.ink replays in `data/replays/`. Pass files or folders to check only those,
`--cases-only` for just the cases, `--json` for machine-readable results. It exits 1 on any error (a case can carry
`open_fix` while its fix waits in an open PR).

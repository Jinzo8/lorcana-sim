# KRISTON (tree search) on Emerald/Ruby vs STARSCREEN (flat search) on Circle of Life, 10 games (2026-12-10)

Rust `games` binary, KRISTON in seat 0 and on the play every game (`first: 0`), deal seeds 5000-5009.

| Run | KRISTON bot name | Record (KRISTON-STARSCREEN) |
| --- | --- | --- |
| requested | `kriston+search:leaf=value,algo=mcts` | 1-9 (won game 2) |
| control, same deals | `kriston+search:leaf=value` (flat search) | 1-9 (won game 9) |

STARSCREEN = `starscreen` (MOOO instincts + flat search, value leaf + fundamentals score), deck `circle-of-life-worlds`.
KRISTON deck `emerald-ruby-worlds`.

In the losses KRISTON finished on 0-5 lore, quested 0-5 times a game and left 10-24 ink unspent; both search
types played the same way, so the gap is KRISTON's play on Emerald/Ruby, not the tree search. The Emerald/Ruby
plan bots (`kriston-er`) can't run the tree search: `algo=mcts` panics with "unknown rollout bot" for an `-er` name.

Files: `jobs*.jsonl` (inputs), `results*.jsonl` (per game: winner, lore, turn_stats per turn [quests, challenges, characters played, ink left unspent]).

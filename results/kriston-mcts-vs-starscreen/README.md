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

## Reversed decks (same deals, KRISTON still on the play)

`jobs-swap.jsonl` / `results-swap.jsonl`: KRISTON `kriston+search:leaf=value,algo=mcts` on `circle-of-life-worlds`,
STARSCREEN on `emerald-ruby-worlds`. KRISTON 7-3. Emerald/Ruby went 2-18 over the 20 games whichever bot played it,
and quested 0-6 times a game in its losses; Circle of Life quested 4-17.

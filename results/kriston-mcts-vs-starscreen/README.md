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
STARSCREEN on `emerald-ruby-worlds`. KRISTON 7-3. Emerald/Ruby went 4-16 over the 20 games (1-9 with KRISTON, 3-7 with STARSCREEN),
and quested 0-6 times a game in its losses; Circle of Life quested 4-17.

## Audit of the Emerald/Ruby piloting and the fix (same day)

`rust/src/bin/joblog.rs` replays a `games` jobs file with a readable decision log for one seat
(`joblog jobs.jsonl 0`). Reading the 20 games above (Emerald/Ruby went 1-9 and 3-7) showed:

| Mistake | Count in the 20 games | Cause |
| --- | --- | --- |
| Inked Retro Evolution Device | 17 | the ink choice values cards by printed cost and knows no engine pieces |
| Inked Olaf | 16 | printed cost 9 looks out of reach; his real cost is 9 minus the actions in the discard |
| The Leviathan hard-cast | 0 | `Greedy::ink_stop` stops inking at 9; The Leviathan costs 10 and can't be inked |
| Inked the turn's only play (Tod, Malicious) and passed with 5-6 ink | in most of the losses | the note's blanket "never ink Prince Phillip" left only the cheap cards to ink |
| Discarded a Device, Phillip or the one Leviathan to Tod / Lyle / Strike | in several games | discards used the same printed-cost values |
| The Device used | 2 in Kriston's 10 games | it was in the inkwell |

Fix (`rust/src/bot/notes.rs`, rule `ink_plan: leviathan` in `rust/data/deck_notes.json`; applies to every bot on
this deck, the `-v4` parity bots excepted): each card has a keep value (one copy of each engine piece high, spare
copies and dead cards low), the lowest is inked or discarded, and inking goes on to 10 while The Leviathan is in
hand. Also fixed: `algo=mcts` panicked for `-er` bots ("unknown rollout bot").

Emerald/Ruby wins out of 60 against `starscreen` on Circle of Life (seeds 9000-9059, first player alternates):

| Emerald/Ruby pilot | before | after |
| --- | --- | --- |
| `starscreen` | 11 | 18 |
| `kriston+search:leaf=value` | 8 | 22 |
| `kriston+search:leaf=value,algo=mcts` | 14 | 23 |
| total | 33 / 180 (18%) | 63 / 180 (35%) |
| `starscreen-er` | 13 | 20 |
| `kriston-er+search:leaf=value` | - | 25 |

Lore a game went from about 6 to 10, and The Leviathan was hard-cast 15 times in 60 games (0 before). The 20
original deals replayed after the fix: Emerald/Ruby 2-8 with Kriston (was 1-9) and 2-8 with Starscreen (was 3-7),
too few games to read. Tried and dropped: the `-er` plan's move nudges for every bot on the deck (18 and 21 of 60,
no change).

Jobs and results of the 60-game runs: `audit/` (`base-*` before, `v3-*` after; `ss` Starscreen, `kr` Kriston, `krm` Kriston tree search).

Still wrong after the fix: the Device sometimes brings The Leviathan in with only one card put in the discard that
turn, so the wipe doesn't fire; and the deck runs out of cards and sits on 4-8 unspent ink late.

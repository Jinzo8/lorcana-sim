# The look-ahead search as a layer for any bot (2026-12-10)

`rust/src/bot/search.rs` is one search engine for every bot: `SearchPolicy` wraps any `Searchable` bot, and
`rust/src/bot/roster.rs` decides per bot whether it may search and with which settings (`mooo+search`,
`mooo+search:depth=3`, `zach-search`; ZACH is MOOO + search). It is main's ZACH search (sequential halving,
common random numbers, determinized rollouts) made bot-agnostic, plus:

- `hide` (default on): the bot's ranking, inking, effect choices and the hard rules see a redealt copy of the
  game, so nothing reads the opponent's hand or the deck orders. Before, only the rollouts were redealt.
- `leaf`: `eval` (win_prob of ai.evaluate) or `learned` (learned.win_logit); one function, `leaf_value`.
- `margin`: keep the bot's own move unless another beats it by this much win chance.
- `roll_gain`: the rollout bot's one-step gain weight (0 is faster on big boards but weaker, see below).

Checks: with `hide: false` ZACH replays main's seed-110000 league games exactly (52 of 52 checked); CODY, MATT and
MOOO are unchanged (252 of 252 non-ZACH league games identical; CODY vs MATT trace identical to Python).

## Final test (seed 2001, 192 games per opponent)

Fixed decks: every pairing of the 8-deck pool and every mirror, the tested bot in both seats, each seat once
first. `search_league --player <name> --games 192 --seed 2001`. Win rates +-1.96 SE. Raw output:
`search-layer-final.txt`.

| Player | vs CODY | vs MATT | vs MOOO | All | Time per game |
| --- | --- | --- | --- | --- | --- |
| MOOO (no search) | 54.2% +- 7.0 | 53.6% +- 7.1 | 50.0% +- 7.1 | 52.6% | 0.01 s |
| ZACH (96 playouts, eval leaf) | 71.9% +- 6.4 | 68.8% +- 6.6 | 67.2% +- 6.6 | 69.3% | 11.9 s |
| **MOOO+search (default_search)** | **70.3% +- 6.5** | **69.8% +- 6.5** | **70.3% +- 6.5** | **70.1%** | **4.9 s** |

The search adds about 17 points against every bot. `default_search` (36 playouts, 3 turns deep, MOOO rollouts
at temperature 0, learned leaf, margin 0.03, prior 0.004) is as strong as ZACH's settings at 2.5x the speed, so
it is what `+search` turns on. ZACH keeps its own settings.

## Tuning screen (before merging main; MOOO without fundamentals, vs MOOO, 288 games, seed 1)

Equal playouts per candidate (6 worlds x up to 6 moves), rollouts by MATT unless noted. MOOO alone: 50%.

| Setting | Win rate |
| --- | --- |
| 1 turn deep, rollout gain 0 | 55.6% (144 games) |
| 3 turns deep, rollout gain 0 | 60.1% |
| 3 turns, 12 worlds | 61.1% |
| 2 turns | 59.0% |
| to the end of the game | 47.9% (144 games) |
| 3 turns, margin 0.03 | 62.8% |
| 3 turns, learned leaf | 63.5% |
| 3 turns, MOOO rollouts (gain 0.3) | 66.7% |

Combined (seed 1001, 192 per opponent): MOOO rollouts + learned leaf + margin: 69.8 / 71.9 / 70.3% vs CODY /
MATT / MOOO; the same with rollout gain 0: 65.6 / 64.1 / 62.0%.

## Hidden information

Every rollout and (with `hide`) every ranking redeals the opponent's unseen cards (hand except cards seen going
there, and deck) and reshuffles our own deck, with a fresh RNG. The pool is the opponent's real remaining cards,
i.e. their decklist is taken as known; `infer` guesses the list from colours and seen cards instead (written by
the ZACH thread, not yet tested). Face-down inkwell cards are not redealt.

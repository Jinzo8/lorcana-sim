# ZACH with a big search on the Rust engine (2026-12-10)

## Is the league on Rust?

It wasn't: the Rust port (PR 150) had the engine and CODY, MATT and MOOO, but not ZACH, the league runner, MOOO's
fundamentals (PR 151) or the colour-reveal mulligans. Now ported: `rust/src/bin/league.rs` (same jobs, seeds,
decks and output as `tools/random_league.py`), `rust/src/bot/fundamentals.rs`, `rust/src/bot/matchup.rs`.

- **Parity:** all 252 non-ZACH games of the seed-110000 league are identical to Python's (winner, mulligans,
  every turn's stats).
- **Speed:** non-ZACH games 0.34 s -> 0.015 s each on one core (~23x). Python's deep ZACH took 18.5 s a game.

## The new ZACH search (`rust/src/bot/search.rs`)

The old Python ZACH (3 candidates, 1 sample, ~3 turns) was not ported; ZACH is now a native search:
MOOO's instincts (human model + fundamentals) rank the moves and make ink, effect and mulligan choices; the hard
rules still override; the top 6 moves each get determinized rollouts (opponent's hand and deck and our deck
reshuffled), 96 per move decision split by sequential halving, with common random numbers. A rollout finishes our
turn and plays 3 more turns (their turn, ours, theirs) with MOOO-style bots at temperature 0.5, then scores
`win_prob(evaluate)`. Pick = best mean + 0.02 x (instinct logit - top logit).

Config: `{"depth":3}` (defaults otherwise). Same 504-game league in 14.6 min on 4 threads (Python's ~25 min).

## Screen (seed 120000, 252 ZACH games each, paired vs setting A)

| Setting | ZACH win rate | vs A |
| --- | --- | --- |
| A: 96 rollouts, 1 turn deep | 58.3% | |
| B: 384 rollouts, 1 turn deep | 60.3% | +2.0 +- 2.6 |
| P0: A without the instinct prior | 60.9% (248 games) | +2.8 +- 5.1 |
| **C: 96 rollouts, 3 turns deep (chosen)** | **64.7%** | **+6.3 +- 4.6** |

Depth helped more than rollout count. Stopped early (Hayden); untested: 5-turn and full-game rollouts.

## Random-deck league, seed 110000 (same deals as the previous ZACH runs)

```
rust/target/release/league --games 504 --seed 110000 --zach '{"depth":3}' --out results/rust/zach-search-league-504.jsonl
python tools/zach_compare.py results/rust/zach-search-league-504.jsonl results/bots/zach-deep-fund-league-504.jsonl results/bots/fundamentals-league-504.jsonl
```

| Opponent | Games | New ZACH | Prev ZACH (deep) | Prev ZACH (shallow) | New ZACH - Prev ZACH (deep) (paired) | New ZACH - Prev ZACH (shallow) (paired) |
| --- | --- | --- | --- | --- | --- | --- |
| CODY | 84 | 64.3% +- 10.2 | 56.0% +- 10.6 | 57.1% +- 10.6 | +8.3 +- 12.1 | +7.1 +- 12.3 |
| MATT | 84 | 58.3% +- 10.5 | 50.0% +- 10.7 | 48.8% +- 10.7 | +8.3 +- 11.1 | +9.5 +- 12.7 |
| MOOO | 84 | 65.5% +- 10.2 | 54.8% +- 10.6 | 56.0% +- 10.6 | +10.7 +- 12.0 | +9.5 +- 10.3 |
| **All** | 252 | 62.7% +- 6.0 | 53.6% +- 6.2 | 54.0% +- 6.2 | +9.1 +- 6.7 | +8.7 +- 6.8 |

Win rates with +-1.96 SE; the differences are paired by deal.

Caveats: the rollouts reshuffle hidden cards from the opponent's real 60-card list (old ZACH guessed the list
from colours and seen cards); an `infer` option that guesses the list instead is written but not yet tested.
New ZACH also mulligans like MOOO instead of the old ZACH's whole-hand search.

Deck pool (8): porfiry, porfiry-v1, amber-steel-worlds, circle-of-life-worlds, detectives-worlds, princess-aggro-worlds, emerald-ruby-worlds, emerald-amethyst-red. Opponent colours shown before mulligan: yes.

## Standings (504 games)

| Bot | Style | Win rate | Games |
| --- | --- | --- | --- |
| ZACH | thinker: small look-ahead + human instincts | 62.7% | 252 |
| MATT | racer: human model, slight lean to quests | 51.6% | 252 |
| MOOO | steady: most common human move + fundamentals | 44.8% | 252 |
| CODY | casual: samples moves by real players' odds | 40.9% | 252 |

## Head to head (row bot's win rate vs column bot)

| | CODY | MOOO | MATT | ZACH |
| --- | --- | --- | --- | --- |
| CODY |  | 50% (84) | 37% (84) | 36% (84) |
| MOOO | 50% (84) |  | 50% (84) | 35% (84) |
| MATT | 63% (84) | 50% (84) |  | 42% (84) |
| ZACH | 64% (84) | 65% (84) | 58% (84) |  |

## Realism vs real players (1,031 Set 14 duels.ink games)

| Player | Quest share | Ink left / turn | Characters / turn | Player turns / game | Off by |
| --- | --- | --- | --- | --- | --- |
| Real players | 0.664 | 0.86 | 0.94 | 17.6 | |
| MATT | 0.704 | 0.87 | 1.16 | 17.2 | 8% |
| MOOO | 0.704 | 0.82 | 1.15 | 16.6 | 10% |
| CODY | 0.619 | 1.00 | 1.10 | 17.5 | 10% |
| ZACH | 0.737 | 0.85 | 1.18 | 17.0 | 10% |

First player won 53.8% of 504 games. Draws / unfinished: 0.

## Mulligans (row bot; cards put back per game, and share of hands with any put back)

| Bot | All | vs fast colours | vs normal | vs slow |
| --- | --- | --- | --- | --- |
| CODY | 3.59 / 98% (252) | 3.25 / 92% (24) | 3.69 / 98% (167) | 3.43 / 100% (61) |
| MOOO | 3.22 / 98% (252) | 3.57 / 100% (37) | 3.37 / 99% (145) | 2.73 / 96% (70) |
| MATT | 3.86 / 100% (252) | 4.10 / 97% (31) | 3.69 / 100% (145) | 4.09 / 100% (76) |
| ZACH | 3.17 / 98% (252) | 4.04 / 100% (26) | 3.22 / 98% (169) | 2.61 / 98% (57) |

## Win rate by opponent's colours (row bot)

| Bot | vs fast | vs normal | vs slow |
| --- | --- | --- | --- |
| CODY | 16.7% (24) | 35.3% (167) | 65.6% (61) |
| MOOO | 10.8% (37) | 40.7% (145) | 71.4% (70) |
| MATT | 35.5% (31) | 40.7% (145) | 78.9% (76) |
| ZACH | 34.6% (26) | 60.4% (169) | 82.5% (57) |

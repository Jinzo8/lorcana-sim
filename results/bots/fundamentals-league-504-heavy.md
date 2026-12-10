# Random-deck league with MOOO + the fundamentals at weight 10 (504 games, seed 110000)

Same deals as fundamentals-league-504.md (weight 2) and its baseline (previous MOOO); only MOOO's `fund` changed,
2 -> 10 (run from a copy of this branch with that one edit; the committed default stays 2).

```
python tools/random_league.py --games 504 --seed 110000 --out results/bots/fundamentals-league-504-heavy.jsonl
```

## MOOO at weight 10 vs the previous MOOO, same deals

| MOOO vs | Games | Weight 10 | Previous MOOO | Diff (paired, +-1.96 SE) | Games with a different result |
| --- | --- | --- | --- | --- | --- |
| CODY | 84 | 50.0% | 57.1% | -7.1 +- 10.4 | 20 |
| MATT | 84 | 44.0% | 46.4% | -2.4 +- 6.6 | 8 |
| ZACH | 84 | 40.5% | 45.2% | -4.8 +- 11.0 | 22 |
| **All** | 252 | 44.8% | 49.6% | -4.8 +- 5.5 | 50 |

| MOOO version | League win rate | Head to head vs previous MOOO (1,000 games) |
| --- | --- | --- |
| previous (no fundamentals) | 49.6% | - |
| weight 2 | 48.0% | 51.3% +- 1.6 |
| weight 10 | 44.8% | 44.7% +- 2.0 |

## League

Deck pool (8): porfiry, porfiry-v1, amber-steel-worlds, circle-of-life-worlds, detectives-worlds, princess-aggro-worlds, emerald-ruby-worlds, emerald-amethyst-red. Opponent colours shown before mulligan: yes.

## Standings (504 games)

| Bot | Style | Win rate | Games |
| --- | --- | --- | --- |
| MATT | racer: human model, slight lean to quests | 56.7% | 252 |
| ZACH | thinker: small look-ahead + human instincts | 55.2% | 252 |
| MOOO | steady: most common human move + fundamentals | 44.8% | 252 |
| CODY | casual: samples moves by real players' odds | 43.3% | 252 |

## Head to head (row bot's win rate vs column bot)

| | CODY | MOOO | MATT | ZACH |
| --- | --- | --- | --- | --- |
| CODY |  | 50% (84) | 37% (84) | 43% (84) |
| MOOO | 50% (84) |  | 44% (84) | 40% (84) |
| MATT | 63% (84) | 56% (84) |  | 51% (84) |
| ZACH | 57% (84) | 60% (84) | 49% (84) |  |

## Realism vs real players (1,031 Set 14 duels.ink games)

| Player | Quest share | Ink left / turn | Characters / turn | Player turns / game | Off by |
| --- | --- | --- | --- | --- | --- |
| Real players | 0.664 | 0.86 | 0.94 | 17.6 | |
| MATT | 0.727 | 0.87 | 1.16 | 17.4 | 9% |
| CODY | 0.642 | 0.99 | 1.11 | 17.6 | 9% |
| ZACH | 0.702 | 0.94 | 1.21 | 17.5 | 11% |
| MOOO | 0.730 | 0.79 | 1.15 | 16.7 | 12% |

First player won 53.4% of 504 games. Draws / unfinished: 0.

## Mulligans (row bot; cards put back per game, and share of hands with any put back)

| Bot | All | vs fast colours | vs normal | vs slow |
| --- | --- | --- | --- | --- |
| CODY | 3.59 / 98% (252) | 3.25 / 92% (24) | 3.69 / 98% (167) | 3.43 / 100% (61) |
| MOOO | 3.22 / 98% (252) | 3.57 / 100% (37) | 3.37 / 99% (145) | 2.73 / 96% (70) |
| MATT | 3.86 / 100% (252) | 4.10 / 97% (31) | 3.69 / 100% (145) | 4.09 / 100% (76) |
| ZACH | 3.18 / 97% (252) | 3.42 / 100% (26) | 3.11 / 96% (169) | 3.28 / 98% (57) |

## Win rate by opponent's colours (row bot)

| Bot | vs fast | vs normal | vs slow |
| --- | --- | --- | --- |
| CODY | 12.5% (24) | 38.3% (167) | 68.9% (61) |
| MOOO | 13.5% (37) | 38.6% (145) | 74.3% (70) |
| MATT | 32.3% (31) | 50.3% (145) | 78.9% (76) |
| ZACH | 23.1% (26) | 52.1% (169) | 78.9% (57) |

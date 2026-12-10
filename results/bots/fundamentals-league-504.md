# Random-deck league with MOOO + the six fundamentals (504 games, seed 110000)

Bot code: this branch (MOOO with `fund: 2.0`, lorcana/fundamentals.py; tuning in fundamentals-tuning.md). Same
format as the first random league (random-league.md): `tools/random_league.py`, both decks drawn at random from
decks.DECKS every game, first player by coin flip, 84 games per pairing, opponent colours shown before the mulligan.
The same 504 deals were replayed with the previous MOOO (main at 26242c3) for a paired comparison.

```
python tools/random_league.py --games 504 --seed 110000 --out results/bots/fundamentals-league-504.jsonl
# on main at 26242c3:
python tools/random_league.py --games 504 --seed 110000 --out results/bots/fundamentals-league-504-baseline.jsonl
```

## MOOO with vs without the fundamentals, same deals

| MOOO vs | Games | With fundamentals | Without | Diff (paired, +-1.96 SE) | Games with a different result |
| --- | --- | --- | --- | --- | --- |
| CODY | 84 | 50.0% | 57.1% | -7.1 +- 8.6 | 14 |
| MATT | 84 | 50.0% | 46.4% | +3.6 +- 7.0 | 9 |
| ZACH | 84 | 44.0% | 45.2% | -1.2 +- 8.5 | 13 |
| **All** | 252 | 48.0% | 49.6% | -1.6 +- 4.7 | 36 |

No measurable change: -1.6 +- 4.7 points over the league, inside the noise, and the 1,000-game head to head against
the old MOOO gave +1.3 +- 1.6 (fundamentals-tuning.md). Only 36 of MOOO's 252 games ended differently. The nudges
rarely overturn the human model's top move, and when they do the effect is small either way. MOOO's quest share
rose from 0.69 to 0.73 (real players 0.66).

## League with the fundamentals

Deck pool (8): porfiry, porfiry-v1, amber-steel-worlds, circle-of-life-worlds, detectives-worlds, princess-aggro-worlds, emerald-ruby-worlds, emerald-amethyst-red. Opponent colours shown before mulligan: yes.

## Standings (504 games)

| Bot | Style | Win rate | Games |
| --- | --- | --- | --- |
| MATT | racer: human model, slight lean to quests | 54.8% | 252 |
| ZACH | thinker: small look-ahead + human instincts | 54.0% | 252 |
| MOOO | steady: most common human move + fundamentals | 48.0% | 252 |
| CODY | casual: samples moves by real players' odds | 43.3% | 252 |

## Head to head (row bot's win rate vs column bot)

| | CODY | MOOO | MATT | ZACH |
| --- | --- | --- | --- | --- |
| CODY |  | 50% (84) | 37% (84) | 43% (84) |
| MOOO | 50% (84) |  | 50% (84) | 44% (84) |
| MATT | 63% (84) | 50% (84) |  | 51% (84) |
| ZACH | 57% (84) | 56% (84) | 49% (84) |  |

## Realism vs real players (1,031 Set 14 duels.ink games)

| Player | Quest share | Ink left / turn | Characters / turn | Player turns / game | Off by |
| --- | --- | --- | --- | --- | --- |
| Real players | 0.664 | 0.86 | 0.94 | 17.6 | |
| MATT | 0.720 | 0.86 | 1.16 | 17.4 | 8% |
| CODY | 0.643 | 0.99 | 1.10 | 17.7 | 9% |
| MOOO | 0.729 | 0.83 | 1.15 | 16.8 | 10% |
| ZACH | 0.692 | 0.93 | 1.22 | 17.6 | 11% |

First player won 51.8% of 504 games. Draws / unfinished: 0.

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
| CODY | 16.7% (24) | 38.3% (167) | 67.2% (61) |
| MOOO | 18.9% (37) | 44.1% (145) | 71.4% (70) |
| MATT | 32.3% (31) | 47.6% (145) | 77.6% (76) |
| ZACH | 23.1% (26) | 49.7% (169) | 80.7% (57) |

## Same deals, previous MOOO

## Standings (504 games)

| Bot | Style | Win rate | Games |
| --- | --- | --- | --- |
| MATT | racer: human model, slight lean to quests | 56.0% | 252 |
| ZACH | thinker: small look-ahead + human instincts | 53.6% | 252 |
| MOOO | steady: always the most common human move | 49.6% | 252 |
| CODY | casual: samples moves by real players' odds | 40.9% | 252 |

## Head to head (row bot's win rate vs column bot)

| | CODY | MOOO | MATT | ZACH |
| --- | --- | --- | --- | --- |
| CODY |  | 43% (84) | 37% (84) | 43% (84) |
| MOOO | 57% (84) |  | 46% (84) | 45% (84) |
| MATT | 63% (84) | 54% (84) |  | 51% (84) |
| ZACH | 57% (84) | 55% (84) | 49% (84) |  |

## Realism vs real players (1,031 Set 14 duels.ink games)

| Player | Quest share | Ink left / turn | Characters / turn | Player turns / game | Off by |
| --- | --- | --- | --- | --- | --- |
| Real players | 0.664 | 0.86 | 0.94 | 17.6 | |
| MATT | 0.724 | 0.86 | 1.16 | 17.7 | 8% |
| MOOO | 0.690 | 0.91 | 1.17 | 17.2 | 9% |
| CODY | 0.643 | 0.99 | 1.11 | 17.7 | 9% |
| ZACH | 0.699 | 0.95 | 1.22 | 17.7 | 12% |

First player won 52.6% of 504 games. Draws / unfinished: 0.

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
| CODY | 16.7% (24) | 35.9% (167) | 63.9% (61) |
| MOOO | 24.3% (37) | 45.5% (145) | 71.4% (70) |
| MATT | 32.3% (31) | 49.0% (145) | 78.9% (76) |
| ZACH | 19.2% (26) | 50.3% (169) | 78.9% (57) |

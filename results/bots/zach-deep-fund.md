# ZACH with deeper look-ahead + the fundamentals (2026-12-09)

One change, tested together (Hayden): ZACH looks at 3 candidate moves instead of 2 and plays each out 2 more turns
(our next turn and the opponent's reply, `extra_turns: 2`) before judging, and his evaluation adds the six
fundamentals as a position score (`fund`, lorcana/fundamentals.position: race-clock lead, each character's lore x
turns it survives, exerted characters the other side can cleanly banish counted for one turn).

## Screen vs the previous ZACH (h2h_all.py, 320 games, every deck pairing, both sides played by both)

| Change | Score vs previous ZACH |
| --- | --- |
| deeper look-ahead + fundamentals, weight 3 | 46.9% +- 3.8 |
| **deeper look-ahead + fundamentals, weight 1: kept** | **53.8% +- 3.9** |

## Random-deck league, seed 110000 (same deals as fundamentals-league-504.md; only ZACH changed)

```
python tools/random_league.py --games 504 --seed 110000 --out results/bots/zach-deep-fund-league-504.jsonl
```

| ZACH vs | Games | New ZACH | Previous ZACH | Diff (paired, +-1.96 SE) | Games with a different result |
| --- | --- | --- | --- | --- | --- |
| CODY | 84 | 56.0% | 57.1% | -1.2 +- 11.7 | 25 |
| MOOO | 84 | 54.8% | 56.0% | -1.2 +- 12.2 | 27 |
| MATT | 84 | 50.0% | 48.8% | +1.2 +- 10.2 | 19 |
| **All** | 252 | 53.6% | 54.0% | -0.4 +- 6.6 | 71 |

No measurable change in the league; the head-to-head edge (+3.8 +- 3.9) is also within noise. The deeper search makes
ZACH's games about 3-4x slower (a 504-game league took ~25 min instead of ~10).

Deck pool (8): porfiry, porfiry-v1, amber-steel-worlds, circle-of-life-worlds, detectives-worlds, princess-aggro-worlds, emerald-ruby-worlds, emerald-amethyst-red. Opponent colours shown before mulligan: yes.

## Standings (504 games)

| Bot | Style | Win rate | Games |
| --- | --- | --- | --- |
| MATT | racer: human model, slight lean to quests | 54.4% | 252 |
| ZACH | thinker: small look-ahead + human instincts | 53.6% | 252 |
| MOOO | steady: most common human move + fundamentals | 48.4% | 252 |
| CODY | casual: samples moves by real players' odds | 43.7% | 252 |

## Head to head (row bot's win rate vs column bot)

| | CODY | MOOO | MATT | ZACH |
| --- | --- | --- | --- | --- |
| CODY |  | 50% (84) | 37% (84) | 44% (84) |
| MOOO | 50% (84) |  | 50% (84) | 45% (84) |
| MATT | 63% (84) | 50% (84) |  | 50% (84) |
| ZACH | 56% (84) | 55% (84) | 50% (84) |  |

## Realism vs real players (1,031 Set 14 duels.ink games)

| Player | Quest share | Ink left / turn | Characters / turn | Player turns / game | Off by |
| --- | --- | --- | --- | --- | --- |
| Real players | 0.664 | 0.86 | 0.94 | 17.6 | |
| MATT | 0.715 | 0.86 | 1.16 | 17.3 | 8% |
| MOOO | 0.725 | 0.85 | 1.15 | 16.8 | 9% |
| CODY | 0.629 | 1.01 | 1.11 | 18.0 | 11% |
| ZACH | 0.681 | 0.97 | 1.21 | 17.9 | 11% |

First player won 57.5% of 504 games. Draws / unfinished: 0.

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
| CODY | 16.7% (24) | 38.3% (167) | 68.9% (61) |
| MOOO | 18.9% (37) | 46.2% (145) | 68.6% (70) |
| MATT | 32.3% (31) | 46.2% (145) | 78.9% (76) |
| ZACH | 23.1% (26) | 51.5% (169) | 73.7% (57) |

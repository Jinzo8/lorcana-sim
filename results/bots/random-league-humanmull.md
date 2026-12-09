# Random-deck league with human-like mulligans for CODY, MOOO and MATT (seed 12000)

Same 504 deals as random-league.md (colours shown). CODY, MOOO and MATT now keep each card as often as duels.ink players do (`duels_mulligan.human_bottom`, temperatures 1.0 / 0 / 0.5), with their matchup adjustments on top. ZACH is unchanged. Run: `python tools/random_league.py --games 504 --seed 12000 --out results/bots/random-league-humanmull.jsonl`.

## Standings (504 games)

| Bot | Style | Win rate | Games |
| --- | --- | --- | --- |
| ZACH | thinker: small look-ahead + human instincts | 66.3% | 252 |
| MATT | racer: human model, slight lean to quests | 51.2% | 252 |
| MOOO | steady: always the most common human move | 46.8% | 252 |
| CODY | casual: samples moves by real players' odds | 35.7% | 252 |

## Head to head (row bot's win rate vs column bot)

| | CODY | MOOO | MATT | ZACH |
| --- | --- | --- | --- | --- |
| CODY |  | 42% (84) | 38% (84) | 27% (84) |
| MOOO | 58% (84) |  | 46% (84) | 36% (84) |
| MATT | 62% (84) | 54% (84) |  | 38% (84) |
| ZACH | 73% (84) | 64% (84) | 62% (84) |  |

## Realism vs real players (1,031 Set 14 duels.ink games)

| Player | Quest share | Ink left / turn | Characters / turn | Player turns / game | Off by |
| --- | --- | --- | --- | --- | --- |
| Real players | 0.664 | 0.86 | 0.94 | 17.6 | |
| MOOO | 0.739 | 0.91 | 1.16 | 17.6 | 10% |
| ZACH | 0.763 | 0.92 | 1.14 | 17.3 | 11% |
| CODY | 0.711 | 1.05 | 1.08 | 17.3 | 11% |
| MATT | 0.782 | 0.96 | 1.09 | 17.3 | 12% |

First player won 55.0% of 504 games. Draws / unfinished: 0.

## Mulligans (row bot; cards put back per game, and share of hands with any put back)

| Bot | All | vs fast colours | vs normal | vs slow |
| --- | --- | --- | --- | --- |
| CODY | 3.56 / 99% (252) | 3.83 / 100% (30) | 3.60 / 99% (147) | 3.39 / 99% (75) |
| MOOO | 3.19 / 98% (252) | 3.55 / 98% (40) | 3.45 / 99% (141) | 2.48 / 96% (71) |
| MATT | 3.76 / 99% (252) | 4.50 / 100% (26) | 3.52 / 99% (164) | 4.08 / 100% (62) |
| ZACH | 3.11 / 98% (252) | 2.86 / 97% (36) | 3.13 / 97% (156) | 3.18 / 100% (60) |

## Win rate by opponent's colours (row bot)

| Bot | vs fast | vs normal | vs slow |
| --- | --- | --- | --- |
| CODY | 20.0% (30) | 27.9% (147) | 57.3% (75) |
| MOOO | 12.5% (40) | 43.3% (141) | 73.2% (71) |
| MATT | 26.9% (26) | 45.7% (164) | 75.8% (62) |
| ZACH | 47.2% (36) | 66.7% (156) | 76.7% (60) |

## Human-like mulligans vs the old checklist, same 504 deals

("shown" = new human-like mulligans, "hidden" = the old checklist run, random-league-shown.jsonl)


| Bot | Win rate shown | Win rate hidden | Diff (paired, +-1.96 SE) | Cards put back shown | hidden | Hands where the mulligan changed |
| --- | --- | --- | --- | --- | --- | --- |
| CODY | 35.7% | 40.1% | -4.4 +- 7.3 | 3.56 | 1.07 | 94% (236/252) |
| MOOO | 46.8% | 47.6% | -0.8 +- 7.1 | 3.19 | 1.13 | 89% (224/252) |
| MATT | 51.2% | 44.0% | +7.1 +- 7.0 | 3.76 | 1.31 | 95% (240/252) |
| ZACH | 66.3% | 68.3% | -2.0 +- 6.7 | 3.11 | 3.11 | 0% (0/252) |

Games with a different winner: 163 of 504. Count changes include games where an earlier change (the other player's mulligan) altered the cards a bot was dealt after shuffling.

## Read

- CODY, MOOO and MATT now put back 3.2-3.8 cards a hand, like people (2.9-4.2 by deck) and ZACH (3.1). Before: 1.1-1.3.
- Strength: MATT +7.1 +- 7.0 (just at the edge of noise), MOOO -0.8, CODY -4.4, ZACH -2.0 (he only changed through his opponents). The order is now ZACH, MATT, MOOO, CODY.
- Realism scores barely move (10-12% off vs 11-15% before); those measure turns, not mulligans.

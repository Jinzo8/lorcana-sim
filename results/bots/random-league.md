# Random-deck league, opponent colours shown before mulligan (seed 12000)

504 games, 84 per pairing, both decks drawn at random from decks.DECKS every game, first player by coin flip. The same 504 deals were replayed with the colours hidden (--no-reveal). Run: `python tools/random_league.py --games 504 --seed 12000 [--no-reveal]`.

## Colours shown

## Standings (504 games)

| Bot | Style | Win rate | Games |
| --- | --- | --- | --- |
| ZACH | thinker: small look-ahead + human instincts | 68.3% | 252 |
| MOOO | steady: always the most common human move | 47.6% | 252 |
| MATT | racer: human model, slight lean to quests | 44.0% | 252 |
| CODY | casual: samples moves by real players' odds | 40.1% | 252 |

## Head to head (row bot's win rate vs column bot)

| | CODY | MOOO | MATT | ZACH |
| --- | --- | --- | --- | --- |
| CODY |  | 42% (84) | 50% (84) | 29% (84) |
| MOOO | 58% (84) |  | 54% (84) | 31% (84) |
| MATT | 50% (84) | 46% (84) |  | 36% (84) |
| ZACH | 71% (84) | 69% (84) | 64% (84) |  |

## Realism vs real players (1,031 Set 14 duels.ink games)

| Player | Quest share | Ink left / turn | Characters / turn | Player turns / game | Off by |
| --- | --- | --- | --- | --- | --- |
| Real players | 0.664 | 0.86 | 0.94 | 17.6 | |
| MATT | 0.764 | 0.97 | 1.08 | 17.5 | 11% |
| MOOO | 0.740 | 0.96 | 1.13 | 18.0 | 11% |
| ZACH | 0.779 | 0.81 | 1.15 | 17.5 | 12% |
| CODY | 0.728 | 1.14 | 1.09 | 18.0 | 15% |

First player won 55.6% of 504 games. Draws / unfinished: 0.

## Mulligans (row bot; cards put back per game, and share of hands with any put back)

| Bot | All | vs fast colours | vs normal | vs slow |
| --- | --- | --- | --- | --- |
| CODY | 1.07 / 56% (252) | 1.90 / 73% (30) | 0.99 / 54% (147) | 0.91 / 52% (75) |
| MOOO | 1.13 / 60% (252) | 1.68 / 85% (40) | 1.21 / 60% (141) | 0.69 / 46% (71) |
| MATT | 1.31 / 65% (252) | 1.38 / 54% (26) | 1.03 / 60% (164) | 2.00 / 82% (62) |
| ZACH | 3.11 / 98% (252) | 2.86 / 97% (36) | 3.13 / 97% (156) | 3.18 / 100% (60) |

## Win rate by opponent's colours (row bot)

| Bot | vs fast | vs normal | vs slow |
| --- | --- | --- | --- |
| CODY | 16.7% (30) | 35.4% (147) | 58.7% (75) |
| MOOO | 27.5% (40) | 44.0% (141) | 66.2% (71) |
| MATT | 7.7% (26) | 41.5% (164) | 66.1% (62) |
| ZACH | 44.4% (36) | 69.9% (156) | 78.3% (60) |

## Colours hidden (same deals): standings

## Standings (504 games)

| Bot | Style | Win rate | Games |
| --- | --- | --- | --- |
| ZACH | thinker: small look-ahead + human instincts | 69.8% | 252 |
| MOOO | steady: always the most common human move | 45.2% | 252 |
| CODY | casual: samples moves by real players' odds | 42.5% | 252 |
| MATT | racer: human model, slight lean to quests | 42.5% | 252 |

First player won 55.8% of 504 games. Draws / unfinished: 0.

## Colours shown vs hidden, same 504 deals

| Bot | Win rate shown | Win rate hidden | Diff (paired, +-1.96 SE) | Cards put back shown | hidden | Hands where the mulligan changed |
| --- | --- | --- | --- | --- | --- | --- |
| CODY | 40.1% | 42.5% | -2.4 +- 3.3 | 1.07 | 1.11 | 8% (21/252) |
| MOOO | 47.6% | 45.2% | +2.4 +- 4.0 | 1.13 | 1.13 | 23% (57/252) |
| MATT | 44.0% | 42.5% | +1.6 +- 3.1 | 1.31 | 1.12 | 17% (44/252) |
| ZACH | 68.3% | 69.8% | -1.6 +- 4.0 | 3.11 | 3.12 | 13% (34/252) |

Games with a different winner: 43 of 504. Count changes include games where an earlier change (the other player's mulligan) altered the cards a bot was dealt after shuffling.

## Read

- No bot's win rate moved by more than the noise: every paired difference is within +-4 points. 504 games can't see an effect smaller than about 3-4 points per bot.
- The mulligans did change where they should: MOOO ships about twice as many cards vs Amber/Steel (0.85 -> 1.68) and fewer vs slow decks (1.14 -> 0.69); MATT digs harder vs slow decks (1.34 -> 2.00).
- ZACH bottoms about 3 cards in 98% of hands with or without the colours. That is his existing whole-hand mulligan (duels-hand) on main, not this change, and far from how people mulligan.

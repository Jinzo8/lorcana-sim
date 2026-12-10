`rust/target/release/league --games 8064 --seed 7100 --bots cody,cody-v5,matt,matt-v5,mooo,mooo-v5,mimic,mimic-fast` (random decks from the 8-deck pool, colours revealed; 288 games per pairing). Report from tools/bot_league.py's `report`.

## Standings (8064 games)

| Bot | Style | Win rate | Games |
| --- | --- | --- | --- |
| MATT-V5 |  | 57.2% | 2016 |
| MATT | racer: human model, slight lean to quests | 56.3% | 2016 |
| MOOO-V5 |  | 55.8% | 2016 |
| MOOO | steady: most common human move + fundamentals | 54.8% | 2016 |
| CODY-V5 |  | 51.9% | 2016 |
| CODY | casual: samples moves by real players' odds | 51.0% | 2016 |
| MIMIC |  | 37.9% | 2016 |
| MIMIC-FAST |  | 35.0% | 2016 |

## Head to head (row bot's win rate vs column bot)

| | CODY | CODY-V5 | MATT | MATT-V5 | MOOO | MOOO-V5 | MIMIC | MIMIC-FAST |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| CODY |  | 50% (288) | 47% (288) | 45% (288) | 48% (288) | 43% (288) | 61% (288) | 64% (288) |
| CODY-V5 | 50% (288) |  | 42% (288) | 45% (288) | 47% (288) | 47% (288) | 65% (288) | 67% (288) |
| MATT | 53% (288) | 58% (288) |  | 49% (288) | 52% (288) | 52% (288) | 61% (288) | 68% (288) |
| MATT-V5 | 55% (288) | 55% (288) | 51% (288) |  | 52% (288) | 53% (288) | 72% (288) | 63% (288) |
| MOOO | 52% (288) | 53% (288) | 48% (288) | 48% (288) |  | 48% (288) | 65% (288) | 70% (288) |
| MOOO-V5 | 57% (288) | 53% (288) | 48% (288) | 47% (288) | 52% (288) |  | 63% (288) | 70% (288) |
| MIMIC | 39% (288) | 35% (288) | 39% (288) | 28% (288) | 35% (288) | 37% (288) |  | 53% (288) |
| MIMIC-FAST | 36% (288) | 33% (288) | 32% (288) | 37% (288) | 30% (288) | 30% (288) | 47% (288) |  |

## Realism vs real players (1,031 Set 14 duels.ink games)

| Player | Quest share | Ink left / turn | Characters / turn | Player turns / game | Off by |
| --- | --- | --- | --- | --- | --- |
| Real players | 0.664 | 0.86 | 0.94 | 17.6 | |
| MATT | 0.707 | 0.90 | 1.16 | 17.4 | 9% |
| MOOO-V5 | 0.724 | 0.90 | 1.15 | 17.1 | 10% |
| MOOO | 0.726 | 0.83 | 1.15 | 16.9 | 10% |
| CODY | 0.650 | 1.00 | 1.14 | 17.9 | 10% |
| CODY-V5 | 0.679 | 1.01 | 1.15 | 17.8 | 11% |
| MATT-V5 | 0.724 | 0.93 | 1.18 | 17.2 | 11% |
| MIMIC-FAST | 0.674 | 1.04 | 1.15 | 17.1 | 12% |
| MIMIC | 0.665 | 1.08 | 1.14 | 17.1 | 12% |

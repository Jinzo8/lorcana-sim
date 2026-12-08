# Deep Bo3 macro report: 1000 matches, 2434 decided games

## Results
- Matches: Megatron 529, Optimus 471 (Megatron 52.9% ± 3.1)
- Games: Megatron 1278, Optimus 1156 (Megatron 52.5% ± 2.0)
- First player wins 51.0% ± 2.0 of games
  - megatron: on the play 53.6% ± 2.8, on the draw 51.4% ± 2.8
  - optimus: on the play 48.6% ± 2.8, on the draw 46.4% ± 2.8
- Game 3 reached in 43.4% of matches; game 1 winner takes the match 80.9%
- Mirror matches: 133, Megatron wins 53.4%
- Game length: median 18 turns (both players)

| Deck | Game win rate (both AIs) | Games |
|---|---|---|
| amber-steel-worlds | 63.3% | 747 |
| princess-aggro-worlds | 60.7% | 728 |
| porfiry | 59.6% | 693 |
| detectives-worlds | 57.6% | 686 |
| emerald-amethyst-red | 43.5% | 710 |
| circle-of-life-worlds | 42.1% | 734 |
| emerald-ruby-worlds | 16.3% | 570 |

## Tempo: end of own turn k (averages)
Columns: ink, unspent ink, cards in hand, characters, board lore, lore. W/L = that AI's winning vs losing games.

| AI | play/draw | k | ink | unspent | hand | chars | board lore | lore | lore (W) | lore (L) | board lore (W) | board lore (L) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| megatron | play | 1 | 1.00 | 0.37 | 5.37 | 0.61 | 0.72 | 0.00 | 0.0 | 0.0 | 0.94 | 0.47 |
| megatron | play | 2 | 1.99 | 0.22 | 4.26 | 1.72 | 1.96 | 0.67 | 0.9 | 0.4 | 2.41 | 1.44 |
| megatron | play | 3 | 3.02 | 0.34 | 3.33 | 2.84 | 3.33 | 2.02 | 2.6 | 1.4 | 3.95 | 2.62 |
| megatron | play | 4 | 3.98 | 0.73 | 2.66 | 3.46 | 4.14 | 3.80 | 4.9 | 2.5 | 5.04 | 3.09 |
| megatron | play | 5 | 4.86 | 0.88 | 2.13 | 3.72 | 4.54 | 5.47 | 7.2 | 3.6 | 5.67 | 3.31 |
| megatron | play | 6 | 5.73 | 1.24 | 1.73 | 3.63 | 4.56 | 6.38 | 8.4 | 4.5 | 5.79 | 3.38 |
| megatron | play | 7 | 6.42 | 1.57 | 1.34 | 3.41 | 4.50 | 7.25 | 9.3 | 5.4 | 5.75 | 3.40 |
| megatron | play | 8 | 7.07 | 2.09 | 1.14 | 3.22 | 4.41 | 8.42 | 10.8 | 6.4 | 5.77 | 3.26 |
| megatron | draw | 1 | 1.00 | 0.20 | 6.18 | 0.82 | 0.97 | 0.00 | 0.0 | 0.0 | 1.07 | 0.87 |
| megatron | draw | 2 | 2.02 | 0.21 | 4.86 | 2.09 | 2.45 | 0.69 | 0.8 | 0.6 | 2.62 | 2.27 |
| megatron | draw | 3 | 3.08 | 0.30 | 3.79 | 3.06 | 3.64 | 2.03 | 2.4 | 1.6 | 4.05 | 3.21 |
| megatron | draw | 4 | 4.03 | 0.62 | 2.98 | 3.59 | 4.31 | 3.78 | 4.7 | 2.8 | 5.00 | 3.58 |
| megatron | draw | 5 | 4.89 | 0.85 | 2.37 | 3.70 | 4.50 | 5.27 | 6.6 | 3.9 | 5.39 | 3.58 |
| megatron | draw | 6 | 5.73 | 1.19 | 1.82 | 3.74 | 4.63 | 6.41 | 7.8 | 5.0 | 5.54 | 3.68 |
| megatron | draw | 7 | 6.46 | 1.62 | 1.41 | 3.77 | 4.81 | 7.66 | 9.1 | 6.1 | 5.80 | 3.74 |
| megatron | draw | 8 | 7.11 | 2.04 | 0.99 | 3.64 | 4.86 | 8.91 | 10.5 | 7.2 | 6.04 | 3.62 |
| optimus | play | 1 | 1.00 | 0.27 | 5.38 | 0.62 | 0.79 | 0.00 | 0.0 | 0.0 | 0.99 | 0.59 |
| optimus | play | 2 | 2.00 | 0.27 | 4.41 | 1.62 | 1.91 | 0.71 | 0.9 | 0.5 | 2.39 | 1.45 |
| optimus | play | 3 | 3.05 | 0.41 | 3.57 | 2.55 | 3.15 | 1.88 | 2.5 | 1.3 | 3.86 | 2.48 |
| optimus | play | 4 | 4.11 | 0.77 | 2.78 | 3.23 | 4.14 | 3.26 | 4.4 | 2.2 | 5.08 | 3.25 |
| optimus | play | 5 | 5.09 | 1.28 | 2.22 | 3.61 | 4.80 | 4.90 | 6.8 | 3.2 | 5.77 | 3.91 |
| optimus | play | 6 | 5.81 | 1.60 | 1.87 | 3.57 | 4.90 | 5.77 | 8.0 | 3.8 | 6.03 | 3.92 |
| optimus | play | 7 | 6.39 | 1.82 | 1.43 | 3.53 | 5.11 | 6.66 | 9.1 | 4.7 | 6.20 | 4.20 |
| optimus | play | 8 | 6.53 | 2.05 | 1.59 | 3.40 | 4.99 | 7.71 | 10.4 | 5.6 | 6.23 | 4.00 |
| optimus | draw | 1 | 1.00 | 0.16 | 6.21 | 0.79 | 0.98 | 0.00 | 0.0 | 0.0 | 1.10 | 0.88 |
| optimus | draw | 2 | 2.01 | 0.19 | 5.03 | 1.97 | 2.32 | 0.63 | 0.7 | 0.6 | 2.51 | 2.16 |
| optimus | draw | 3 | 3.09 | 0.29 | 4.11 | 2.79 | 3.45 | 1.70 | 2.0 | 1.4 | 3.79 | 3.16 |
| optimus | draw | 4 | 4.18 | 0.61 | 3.26 | 3.32 | 4.31 | 2.94 | 3.5 | 2.4 | 4.78 | 3.91 |
| optimus | draw | 5 | 5.17 | 0.86 | 2.60 | 3.61 | 4.87 | 4.34 | 5.5 | 3.3 | 5.50 | 4.31 |
| optimus | draw | 6 | 5.84 | 1.11 | 2.11 | 3.76 | 5.20 | 5.61 | 7.0 | 4.2 | 5.89 | 4.53 |
| optimus | draw | 7 | 6.34 | 1.46 | 1.57 | 3.66 | 5.31 | 6.86 | 8.4 | 5.3 | 6.18 | 4.45 |
| optimus | draw | 8 | 6.50 | 1.76 | 1.63 | 3.59 | 5.25 | 8.12 | 9.9 | 6.3 | 6.19 | 4.33 |

## Inking
- megatron: 7.47 cards inked per game; skipped inking in 9.4% of own turns 1-6; inks on own turn 8+: 1.56 per game
  - inked card cost mix: 1: 13.3%, 2: 22.0%, 3: 24.6%, 4: 16.3%, 5: 8.0%, 6: 4.4%, 7+: 11.3%
  - inked card types: character 70.6%, action 21.1%, item 8.4%; characters with 2+ lore: 22.9%
- optimus: 5.95 cards inked per game; skipped inking in 8.0% of own turns 1-6; inks on own turn 8+: 0.12 per game
  - inked card cost mix: 1: 24.7%, 2: 25.4%, 3: 25.1%, 4: 12.0%, 5: 5.4%, 6: 2.0%, 7+: 5.5%
  - inked card types: character 68.2%, action 22.1%, item 9.7%; characters with 2+ lore: 11.0%

Ink lead at the end of each side's 5th turn vs result (winner's view):
- megatron: ink -2: wins 37.7% (n=199), ink -1: wins 44.0% (n=509), ink 0: wins 53.6% (n=1370), ink +1: wins 62.2% (n=164), ink +2: wins 75.0% (n=96)
- optimus: ink -2: wins 25.0% (n=96), ink -1: wins 37.8% (n=164), ink 0: wins 46.4% (n=1370), ink +1: wins 56.0% (n=509), ink +2: wins 62.3% (n=199)

## Quest vs challenge
| AI | quests/game | challenges/game | clean kills | trades | chip (nobody dies) | attacker dies only | quester banished on opp's next turn |
|---|---|---|---|---|---|---|---|
| megatron | 11.2 | 4.08 | 55.1% | 24.3% | 16.0% | 4.6% | 29.6% |
| optimus | 9.5 | 5.83 | 62.6% | 24.3% | 9.2% | 3.9% | 19.0% |

The side with more clean kills won 54.8% of games where kills differed (n=2047).

Challenges per own turn by race position at the start of that turn (clock = turns needed to reach 20 at current board lore):
| AI | far behind (clock 2+ slower) | behind | even | ahead | far ahead |
|---|---|---|---|---|---|
| megatron | 0.64 (n=8436) | 0.98 (n=1442) | 0.21 (n=6112) | 0.61 (n=1099) | 0.36 (n=3258) |
| optimus | 0.84 (n=8563) | 1.25 (n=1588) | 0.26 (n=5886) | 0.95 (n=927) | 0.54 (n=3413) |

Game win rate by what the player did that turn, per race position (both AIs; 'race' = quested with at least half the available lore and made no challenge, 'fight' = at least one challenge):
| position | race: win % (n) | fight: win % (n) |
|---|---|---|
| far behind | 26.5% (3339) | 29.6% (8675) |
| behind | 45.8% (765) | 50.1% (1967) |
| even | 62.5% (4090) | 65.3% (2001) |
| ahead | 75.1% (800) | 75.9% (1076) |
| far ahead | 86.8% (3743) | 86.4% (2347) |

## On-board lethal

Exact on-board lethal (start of turn, after readying: lore + lore of every character that can legally quest >= 20):
- megatron: 1237 turns started with lethal on board; did not win that turn in 35 (2.8%), and went on to lose 2 of those games
- optimus: 1408 turns started with lethal on board; did not win that turn in 324 (23.0%), and went on to lose 8 of those games

## Quest or hold back (start-of-turn quest lore available vs lore actually quested that turn)
Only exerted characters can be challenged, so a character left ready is safe; one that quests is exposed.

| AI | phase | turns | share of available lore quested | turns questing everything | turns questing nothing | challenges/turn |
|---|---|---|---|---|---|---|
| megatron | early (round 1-4) | 5813 | 67.2% | 48.4% | 29.0% | 0.44 |
| megatron | mid (5-8) | 7379 | 62.1% | 32.3% | 25.8% | 0.68 |
| megatron | late (9+) | 3887 | 63.2% | 38.0% | 23.2% | 0.50 |
| optimus | early (round 1-4) | 5804 | 56.6% | 37.8% | 38.6% | 0.52 |
| optimus | mid (5-8) | 7734 | 51.6% | 22.2% | 35.0% | 0.96 |
| optimus | late (9+) | 4201 | 54.1% | 30.3% | 26.7% | 0.77 |

## Lore race: whoever reaches X lore first wins ...
- 5 lore: megatron first 68.1% (n=1415), optimus first 69.2% (n=1019)
- 10 lore: megatron first 79.3% (n=1316), optimus first 79.1% (n=1118)
- 15 lore: megatron first 88.0% (n=1139), optimus first 89.2% (n=1008)
- After both sides' 4th turn, when one side leads in lore and the other in board lore, the board-lore side won 60.7% (n=333)

## Card economy: cards in hand + characters, difference at end of both sides' 5th turn
- megatron: -3: 25.4% (n=260), -2: 38.1% (n=244), -1: 40.0% (n=435), 0: 51.7% (n=476), +1: 60.6% (n=401), +2: 70.2% (n=275), +3: 77.7% (n=247)
- optimus: -3: 22.3% (n=247), -2: 29.8% (n=275), -1: 39.4% (n=401), 0: 48.3% (n=476), +1: 60.0% (n=435), +2: 61.9% (n=244), +3: 74.6% (n=260)

## What each resource is worth, in lore (logistic fit on end-of-turn snapshots)
Win chance of the player who just ended a turn, from differences (me minus opponent). Coefficients divided by the lore coefficient.

- turns 1-4 (n=19472, accuracy 66.1%): lore 1.00, blore 3.55, hand 3.03, chars 6.41, ink 4.87, bcost 1.24; on-the-play seat -2.08
- turns 5-8 (n=15764, accuracy 78.3%): lore 1.00, blore 0.77, hand 1.79, chars 1.32, ink 1.36, bcost 0.41; on-the-play seat -1.93
- turns 9-30 (n=7922, accuracy 85.5%): lore 1.00, blore 0.94, hand 1.87, chars 0.36, ink 0.88, bcost 0.42; on-the-play seat -1.10

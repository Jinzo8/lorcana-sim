# Random-deck league 3 (504 games, bots after the fixes)

Bot code: main at c427576 (after PR #142: missed lethal, lethal blocking, challenge logic; PR #138: human-like mulligans).
Runner: `tools/deck_league.py`, league seed 90000 (game seeds 90000..95041, no overlap with earlier leagues).

## Deck draw

Same method as league 1 (PR #134): `random.Random(90000).sample(sorted(DECKS minus porfiry-v1), 4)`, assigned in the
order CODY, MOOO, MATT, ZACH. No deck repeated; each bot kept its deck for every game.

```
python tools/deck_league.py --assign cody=detectives-worlds,mooo=emerald-ruby-worlds,matt=circle-of-life-worlds,zach=amber-steel-worlds \
    --games 504 --seed 90000 --out results/bots/random-deck-league-3-504.jsonl
```

Decks: CODY = detectives-worlds, MOOO = emerald-ruby-worlds, MATT = circle-of-life-worlds, ZACH = amber-steel-worlds

## Standings (504 games)

| Bot | Style | Win rate | Games |
| --- | --- | --- | --- |
| ZACH | thinker: small look-ahead + human instincts | 91.3% | 252 |
| CODY | casual: samples moves by real players' odds | 59.5% | 252 |
| MATT | racer: human model, slight lean to quests | 42.9% | 252 |
| MOOO | steady: always the most common human move | 6.3% | 252 |

## Head to head (row bot's win rate vs column bot)

| | CODY | MOOO | MATT | ZACH |
| --- | --- | --- | --- | --- |
| CODY |  | 96% (84) | 68% (84) | 14% (84) |
| MOOO | 4% (84) |  | 15% (84) | 0% (84) |
| MATT | 32% (84) | 85% (84) |  | 12% (84) |
| ZACH | 86% (84) | 100% (84) | 88% (84) |  |

## Realism vs real players (1,031 Set 14 duels.ink games)

| Player | Quest share | Ink left / turn | Characters / turn | Player turns / game | Off by |
| --- | --- | --- | --- | --- | --- |
| Real players | 0.664 | 0.86 | 0.94 | 17.6 | |
| MATT | 0.706 | 1.11 | 0.80 | 17.1 | 13% |
| CODY | 0.709 | 0.76 | 1.41 | 16.5 | 19% |
| MOOO | 0.356 | 1.10 | 0.64 | 15.8 | 29% |
| ZACH | 0.909 | 0.78 | 1.57 | 11.9 | 37% |

## By play order (row bot's win rate)

| Bot | Deck | Going first | Going second | Avg turns in wins |
| --- | --- | --- | --- | --- |
| CODY | detectives-worlds | 65.9% (126) | 53.2% (126) | 17.3 |
| MOOO | emerald-ruby-worlds | 6.3% (126) | 6.3% (126) | 25.1 |
| MATT | circle-of-life-worlds | 47.6% (126) | 38.1% (126) | 19.1 |
| ZACH | amber-steel-worlds | 98.4% (126) | 84.1% (126) | 11.6 |

Draws / unfinished: 0

First player won 275/504 (54.6%). Average game length 15.3 player turns.

## Compared with the earlier random-deck leagues

| League | Code | CODY | MOOO | MATT | ZACH | First player |
| --- | --- | --- | --- | --- | --- | --- |
| 1, seed 70000 (PR #134) | f55a85d, before fixes | 4.8 (emerald-ruby) | 49.2 (detectives) | **90.5 (amber-steel)** | 55.6 (emerald-amethyst-red) | 52.4% |
| 2, seed 80000 | 4510b31, before fixes | 22.2 (porfiry) | 65.9 (princess-aggro) | 24.2 (circle-of-life) | **87.7 (amber-steel)** | 55.4% |
| 3, seed 90000 | c427576, after fixes | 59.5 (detectives) | 6.3 (emerald-ruby) | 42.9 (circle-of-life) | **91.3 (amber-steel)** | 54.6% |

Whichever bot draws amber-steel-worlds wins 88-91%, and the bot on emerald-ruby-worlds finishes last at 5-6%, with
or without the fixes. With one deck per bot these standings mostly measure the deck draw, not the bots. A benchmark
that deals fresh decks every game (or rotates every bot through every deck) would separate bot skill from deck strength.

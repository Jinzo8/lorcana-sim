# Chosen-decks league (504 games)

Hayden picked the four decks: amber steel, purple (amethyst) steel, ruby amethyst, princess aggro. They were dealt to the
bots at random with `random.Random(100000).sample(sorted(pool), 4)` in the order CODY, MOOO, MATT, ZACH, and each bot
kept its deck for every game. Bot code: main at c427576 (after PRs #142 and #138). League seed 100000.

`tools/deck_league.py` now also accepts the extra decks (`amethyst-steel-ccq`, `amethyst-ruby-glasgow`, ...) in `--assign`.

```
python tools/deck_league.py --assign cody=amber-steel-worlds,mooo=amethyst-ruby-glasgow,matt=princess-aggro-worlds,zach=amethyst-steel-ccq \
    --games 504 --seed 100000 --out results/bots/chosen-decks-league-504.jsonl
```

Decks: CODY = amber-steel-worlds, MOOO = amethyst-ruby-glasgow, MATT = princess-aggro-worlds, ZACH = amethyst-steel-ccq

## Standings (504 games)

| Bot | Style | Win rate | Games |
| --- | --- | --- | --- |
| CODY | casual: samples moves by real players' odds | 59.5% | 252 |
| MATT | racer: human model, slight lean to quests | 49.2% | 252 |
| MOOO | steady: always the most common human move | 48.8% | 252 |
| ZACH | thinker: small look-ahead + human instincts | 42.5% | 252 |

## Head to head (row bot's win rate vs column bot)

| | CODY | MOOO | MATT | ZACH |
| --- | --- | --- | --- | --- |
| CODY |  | 65% (84) | 50% (84) | 63% (84) |
| MOOO | 35% (84) |  | 50% (84) | 62% (84) |
| MATT | 50% (84) | 50% (84) |  | 48% (84) |
| ZACH | 37% (84) | 38% (84) | 52% (84) |  |

## Realism vs real players (1,031 Set 14 duels.ink games)

| Player | Quest share | Ink left / turn | Characters / turn | Player turns / game | Off by |
| --- | --- | --- | --- | --- | --- |
| Real players | 0.664 | 0.86 | 0.94 | 17.6 | |
| MOOO | 0.483 | 0.66 | 1.00 | 19.8 | 18% |
| CODY | 0.764 | 1.03 | 1.50 | 15.0 | 27% |
| ZACH | 0.486 | 1.24 | 1.14 | 20.9 | 28% |
| MATT | 0.800 | 0.94 | 1.61 | 15.7 | 28% |

## By play order (row bot's win rate)

| Bot | Deck | Going first | Going second | Avg turns in wins |
| --- | --- | --- | --- | --- |
| CODY | amber-steel-worlds | 69.8% (126) | 49.2% (126) | 13.8 |
| MOOO | amethyst-ruby-glasgow | 57.9% (126) | 39.7% (126) | 23.4 |
| MATT | princess-aggro-worlds | 65.9% (126) | 32.5% (126) | 13.8 |
| ZACH | amethyst-steel-ccq | 52.4% (126) | 32.5% (126) | 21.7 |

Draws / unfinished: 0

First player won 310/504 (61.5%). Average game length 17.9 player turns.

With closer-matched decks the spread shrinks to 42-60%, unlike the random-deck leagues where the amber-steel bot won 88-91%. Amber-steel is still on top (CODY 59.5%), and ZACH, the strongest bot in the random leagues, is last on amethyst-steel.

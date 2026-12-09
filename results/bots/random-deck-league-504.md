# Random-deck league (504 games)

Bot code: main at f55a85d (after PRs #130 and #131). Runner: `tools/deck_league.py`, league seed 70000
(game seeds 70000..75041, no overlap with 9000, 9100, 50000).

## Deck draw

Pool: the 7 distinct decks in `lorcana/decks.py`. `porfiry-v1` was left out because it is an older list of `porfiry`,
so drawing both would put the same deck on two bots. Draw: `random.Random(70000).sample(pool, 4)` assigned in the order
CODY, MOOO, MATT, ZACH. No deck was drawn twice, and each bot kept its deck for every game.

```
python tools/deck_league.py --assign cody=emerald-ruby-worlds,mooo=detectives-worlds,matt=amber-steel-worlds,zach=emerald-amethyst-red \
    --games 504 --seed 70000 --out results/bots/random-deck-league-504.jsonl
```

Decks: CODY = emerald-ruby-worlds, MOOO = detectives-worlds, MATT = amber-steel-worlds, ZACH = emerald-amethyst-red

## Standings (504 games)

| Bot | Style | Win rate | Games |
| --- | --- | --- | --- |
| MATT | racer: human model, slight lean to quests | 90.5% | 252 |
| ZACH | thinker: small look-ahead + human instincts | 55.6% | 252 |
| MOOO | steady: always the most common human move | 49.2% | 252 |
| CODY | casual: samples moves by real players' odds | 4.8% | 252 |

## Head to head (row bot's win rate vs column bot)

| | CODY | MOOO | MATT | ZACH |
| --- | --- | --- | --- | --- |
| CODY |  | 10% (84) | 0% (84) | 5% (84) |
| MOOO | 90% (84) |  | 10% (84) | 48% (84) |
| MATT | 100% (84) | 90% (84) |  | 81% (84) |
| ZACH | 95% (84) | 52% (84) | 19% (84) |  |

## Realism vs real players (1,031 Set 14 duels.ink games)

| Player | Quest share | Ink left / turn | Characters / turn | Player turns / game | Off by |
| --- | --- | --- | --- | --- | --- |
| Real players | 0.664 | 0.86 | 0.94 | 17.6 | |
| ZACH | 0.725 | 0.79 | 0.83 | 19.7 | 10% |
| MOOO | 0.799 | 0.80 | 1.38 | 17.7 | 19% |
| MATT | 0.956 | 0.79 | 1.38 | 13.0 | 31% |
| CODY | 0.382 | 1.60 | 0.53 | 16.7 | 44% |

## By play order (row bot's win rate)

| Bot | Deck | Going first | Going second | Avg turns in wins |
| --- | --- | --- | --- | --- |
| CODY | emerald-ruby-worlds | 2.4% (126) | 7.1% (126) | 28.2 |
| MOOO | detectives-worlds | 51.6% (126) | 46.8% (126) | 17.7 |
| MATT | amber-steel-worlds | 96.0% (126) | 84.9% (126) | 12.5 |
| ZACH | emerald-amethyst-red | 59.5% (126) | 51.6% (126) | 21.9 |

Draws / unfinished: 0

First player won 264/504 (52.4%). Average game length 16.8 player turns.

## Compared with the style-matched leagues (pooled 1,000 games, seeds 9100 + 50000)

| Bot | Style-matched deck | Pooled win rate | Random deck | This league | Change |
| --- | --- | --- | --- | --- | --- |
| ZACH | circle-of-life-worlds | 67.5% | emerald-amethyst-red | 55.6% | -11.9 |
| MATT | princess-aggro-worlds | 64.2% | amber-steel-worlds | 90.5% | +26.3 |
| CODY | amber-steel-worlds | 45.6% | emerald-ruby-worlds | 4.8% | -40.8 |
| MOOO | porfiry | 22.8% | detectives-worlds | 49.2% | +26.4 |

The first-player edge fell from about 62% to 52%. With these decks the deck swing is larger than the bot gap:
amber-steel-worlds took CODY to 45.6% but takes MATT to 90.5%, and CODY's quest-light play (quest share 0.38, 1.6
unspent ink a turn) cannot pilot emerald-ruby-worlds at all. Each matchup has 84 games (standard error about 5 points).

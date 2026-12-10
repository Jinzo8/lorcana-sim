# Deep principles (2026-12-10)

Five soft pieces about time, in `rust/src/bot/deep.rs`, each with its own weight. None is a
hard rule: each is a nudge on the bot's move scores, a term on the search's leaf, a price inside `evaluate`, or an
ink filter that never removes the last choice.

| Piece | Principle | What it computes |
|---|---|---|
| `hand` | The opponent's hand is a threat | From their unseen cards (hand + deck as one pool), the chance they hold an answer that reaches each of our characters next turn, and the chance of a board wipe. Answers are read from card text. |
| `safe` | Deterrence | Full and safe lore rate per side: a quester the other side banishes for free counts for 40% of its lore. |
| `par` | A held answer has option value | Expected best target a removal card meets in the next two turns; using it below that costs the difference. Answers above par stay out of the inkwell. |
| `role` | Who is the beatdown, by matchup | `lorcana/data/role_table.json` (long-game edge of our list against theirs) leans challenges or quests. |
| `engine` | Kill the engine, not the biggest body | Ink of a character's cost its stats don't explain, when its text keeps working; added to `evaluate` and to challenge scores. |

**Default (Hayden, 2026-12-10): on at weight 1 for every roster bot** except the `-v4` Python-parity bots, although
the tests below show no gain: the pieces are sound Lorcana and the sim's bots may not yet be good enough to punish
what they prevent. `mooo-nodeep` turns them off; in the tables below "mooo (baseline)" is today's `mooo-nodeep` and
"mooo-deep" is today's `mooo`.

Use: `mooo-nodeep` (off), `mooo-deep@hand;par` (only those), `mooo-deep@hand=4;engine=2` (weights).
With `+search` the hand, safe and par pieces also score the leaves (`leaf_deep`, 0.05 per lore).

The sixth idea from the gap report, reading the opponent's hand from their plays, is PR 176 (opt-in, no gain).

## Result: no measurable gain

**Without search**, 17,280 games per row against CODY, MATT and MOOO (5,760 each), seed 1000, same deals for every
row, all 8 league decks. One standard error is about 0.4 points.

| Bot | Win rate | vs CODY | vs MATT | vs MOOO |
|---|---|---|---|---|
| mooo (baseline) | 54.08% | 58.7 | 53.5 | 50.0 |
| mooo-deep (all five) | 54.37% | 59.7 | 53.5 | 50.0 |
| hand | 54.14% | 58.7 | 53.6 | 50.1 |
| safe | 54.13% | 58.8 | 53.6 | 50.0 |
| par | 54.09% | 58.7 | 53.6 | 49.9 |
| role | 53.96% | 58.6 | 53.4 | 49.9 |
| engine | 53.96% | 59.2 | 53.0 | 49.8 |
| hand x4 | 54.11% | 58.9 | 53.6 | 49.9 |
| safe x4 | 53.87% | 58.2 | 53.3 | 50.1 |
| par x4 | 54.02% | 58.7 | 53.5 | 49.9 |

At weight 1 the nudges change the bot's top move at 0.1% (par) to 1.1% (safe) of decisions.

**Why par does nothing.** Logged over 144 games: when a bot removes a character, the target is usually worth more
than the card's par (typical: target 4 to 7 lore-equivalents, par 1 to 4). The bots are not spending removal on
targets worse than what is likely to come, so there is little to hold for.

**Do the pieces know something the value model doesn't?** `deepcheck` + `tools/deep_check.py`: 146,102 positions
from 12,000 bot games, win ~ value-model logit (+ terms), fitted on 80% of the games, scored on the rest.

| Model | Log loss | Accuracy | Fitted weight (logit per lore) |
|---|---|---|---|
| value model | 0.3517 | 83.4% | |
| + hand | 0.3515 | 83.3% | +0.084 |
| + safe | 0.3517 | 83.4% | +0.008 |
| + par | 0.3517 | 83.4% | -0.004 |
| + all three | 0.3516 | 83.4% | |

The value model already carries what these terms say. Only the hand term has the right sign and a non-trivial
weight, and it improves the prediction by 0.0002. Control decks alone: 0.3516 to 0.3514.

**Under the search** no paired run was made: a searched game costs about 14 core-seconds on the cloud box with the
fast build, and with leaf terms this weak a run large enough to see anything (several thousand games an arm) was
not worth it. `mooo-deep+search` plays (48 games vs MOOO: 37-11, baseline 38-10 on the same seeds).

## Caveats

- Every number is against the sim's own bots, which share one way of playing. A piece can be right about Lorcana
  and still show nothing here, because the opponents never punish the mistake it prevents (for example, no bot
  holds a wipe for a wide board).
- The role table covers 8 lists; other decks get no role.
- Engine values come from card text and stats, not from measured games.

## Reproduce

```
cd rust && cargo build --release
target/release/search_league --player mooo --opp cody-nodeep,matt-nodeep,mooo-nodeep --games 5760 --seed 1000
target/release/deepcheck --games 3000 --seed 20000 > rows0.csv     # also seeds 25000, 30000, 35000
python tools/deep_check.py rows0.csv rows1.csv rows2.csv rows3.csv
```

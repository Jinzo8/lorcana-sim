# Turn planner (rust/src/bot/turnplan.rs)

A layer any bot can use. Since 2026-12-10 it is on by default for every bot without search (not the `-v4` bots);
`<bot>-turnplan` turns it off, `<bot>+turnplan+search` keeps it on under the search. Check after the switch: `mooo` vs
`mooo-turnplan` 58.2% (400 games, seed 9001). At each of our moves it beam-searches the rest of
this turn's plays on a redealt copy (no inking: the bot decides that), scores every prefix by the position right after
ending the turn there (the value model), and plays the first move of the best line when it beats the bot's own first
move's best line by at least 3 points of win chance. Defaults: beam 8, up to 12 moves, 1,500 positions, margin 0.03,
re-plan every move, never end the turn earlier than the bot would. ~5 ms per decision, 0.14 s per game (plain bots
0.03 s).

## Held-out results (seed 9001, 1,200 games vs each opponent, 8-deck pool, `search_league`)

| Bot | vs CODY | vs MATT | vs MOOO | mean | plain bot mean | gain |
|---|---|---|---|---|---|---|
| mooo+plan | 64.8 | 61.6 | 57.8 | 61.4 | 53.4 | +8.0 |
| matt+plan | 63.5 | 60.5 | 56.8 | 60.3 | 50.4 | +9.9 |
| cody+plan | 63.6 | 58.3 | 57.4 | 59.8 | 46.1 | +13.7 |

95% interval is about +-2.8 per cell (+-1.6 per mean). Raw output: heldout-seed9001.txt.

## With the search (seed 9001, 240 games vs each)

| Bot | vs CODY | vs MATT | vs MOOO | mean | s/game |
|---|---|---|---|---|---|
| mooo+search | 70.4 | 71.7 | 64.6 | 68.9 | 8.4 |
| mooo+plan+search | 69.2 | 69.2 | 62.1 | 66.8 | 8.5 |

No gain on top of the search (-2.1, inside the +-3.4 interval of the mean): the search's rollouts already catch most
of what the planner fixes. The planner alone gets about half the search's gain at 1/60 of its cost.

## Tuning (seed 7001, 800 games vs each; mean over CODY/MATT/MOOO; plain MOOO 54.0)

| Setting | mean |
|---|---|
| first version: "end now" allowed, margin 0.01 (seed 2001, 400 games) | 50.5 (plain 54.3) |
| no_end, margin 0.01, commit | 57.8 |
| beam 16, budget 4000 | 58.9 |
| margin 0 | 56.2 |
| margin 0.05 | 59.6 |
| margin 0.03, commit | 60.1 |
| margin 0.03, re-plan every move (default) | 60.5 |
| margin 0.03, beam 16, re-plan | 61.2 (40% slower) |
| leaf eval / learned instead of value (seed 2001) | 54.9 / 59.1 vs value 61.6 |

The first version let the planner end the turn instead of playing a card (about half its changes); the value model
rates cards kept in hand too highly, so that cost 4 points. `no_end` fixes it.

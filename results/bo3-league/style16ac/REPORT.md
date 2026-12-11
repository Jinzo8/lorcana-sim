# style16ac: style field on two decks only, 5 double-elim runs (2026-12-11)

Hayden: same 16 bots/tools, decks only Amber/Steel aggro (`amber-steel-worlds`) and Circle of Life (`circle-of-life-worlds`, Amber/Emerald control); give the control decks a focus of "prevent the opponent's lore".

- Focus = new opt-in `plan_force=true` (bot/search.rs): with `plan=stabilize` the bot follows the stabilize goal every turn (challenge their questers, don't quest into a banish, build a wall) instead of letting rollouts choose it. Off by default.
- Field `entries-style16ac.json`: the 8 Circle entries (ZACH, ZACH-MCTS, STARSCREEN, STARSCREEN-LEAFTIE, KRISTON, KRISTON-LEAFFUND, KRISTON-LEAFDEEP, MOOO-QUESTCAND) carry `plan=stabilize,plan_force=true`; the 8 Amber/Steel entries keep their tools (the plan-based MATT/MATT-COMBOPLAN/MOOO-PLAN went on aggro so their own plans stay intact). Same bracket order as style16x.
- Control check `entries-style16ac-nofocus.json` (style16ac-nofocus/): identical, focus off. Seeds 860000-900000 for both, ~15-20 min per run in the cloud.

## With the focus
```
entry                deck                     titles avgplace places          match W-L  game W-L
CODY                 amber-steel-worlds           2    2.90  1,5.5,1,4,3       19-6      42-22 
CODY-INKREACH        amber-steel-worlds           0    3.70  3,5.5,4,2,4       19-10     45-32 
MATT                 amber-steel-worlds           0    4.60  10.5,2,3,5.5,2    17-10     43-33 
CODY-LINES           amber-steel-worlds           2    5.40  10.5,4,10.5,1,1   19-7      42-25 
STARSCREEN           circle-of-life-worlds        0    7.40  7.5,3,5.5,10.5,10.5   9-10     22-23 
ZACH-RACE            amber-steel-worlds           0    7.40  4,10.5,7.5,7.5,7.5  11-10     29-23 
MOOO-PLAN            amber-steel-worlds           1    7.70  10.5,1,2,14.5,10.5  14-9      35-29 
MOOO                 amber-steel-worlds           0    8.30  2,14.5,7.5,3,14.5   9-10     24-28 
KRISTON-LEAFDEEP     circle-of-life-worlds        0    8.90  7.5,7.5,14.5,7.5,7.5   8-10     22-25 
STARSCREEN-LEAFTIE   circle-of-life-worlds        0   10.10  5.5,14.5,10.5,5.5,14.5   5-10     17-23 
ZACH                 circle-of-life-worlds        0   10.50  5.5,7.5,14.5,14.5,10.5   5-10     16-24 
MOOO-QUESTCAND       circle-of-life-worlds        0   11.10  14.5,10.5,10.5,14.5,5.5   4-10     12-24 
MATT-COMBOPLAN       amber-steel-worlds           0   11.10  14.5,10.5,14.5,10.5,5.5   5-10     17-21 
KRISTON              circle-of-life-worlds        0   11.30  10.5,10.5,10.5,10.5,14.5   4-10     14-23 
ZACH-MCTS            circle-of-life-worlds        0   11.90  14.5,14.5,5.5,10.5,14.5   3-10     11-22 
KRISTON-LEAFFUND     circle-of-life-worlds        0   13.70  14.5,14.5,14.5,14.5,10.5   1-10      7-21 
```

Champions: CODY (860000), MOOO-PLAN (870000), CODY (880000), CODY-LINES (890000), CODY-LINES (900000). Every finalist was on Amber/Steel.

## Focus on vs off (Circle of Life games against Amber/Steel)
```
results/bo3-league/style16ac: Circle vs Amber/Steel games 48-112 (30%); W1 round 14-37; Circle avg lore 7.5, A/S lore 18.5; Circle challenges/game 3.4, quests/game 4.1
results/bo3-league/style16ac-nofocus: Circle vs Amber/Steel games 43-108 (28%); W1 round 12-37; Circle avg lore 7.5, A/S lore 18.5; Circle challenges/game 3.2, quests/game 4.2
```

The focus is within noise: 30% vs 28% game wins, the same lore both ways (Circle ~7.5, Amber/Steel 18.5), and only slightly more challenges (3.4 vs 3.2 a game). Circle of Life is the problem, not the focus: it won no titles and made no top-2 finishes in 10 brackets. The best Circle entry with the focus was STARSCREEN (avg place 7.4); without it, KRISTON-LEAFDEEP (8.3).
Possible next step: a stronger focus (higher `plan_w`) or a leaf term that scores the opponent's lore, tested head-to-head on fixed deals.

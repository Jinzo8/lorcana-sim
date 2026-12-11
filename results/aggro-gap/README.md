# Why aggro decks win so much in the sim (2026-12-11)

Hayden: "look at reasons the aggro decks are performing so well". Over the six league seasons (1,440 regular-season
games) Amber/Steel won 74%, Princess Aggro 62% and Emerald/Steel 61%, while Circle of Life won 49% and
Emerald/Amethyst 44%. Each league entry is a bot and a deck together, so first the decks were played against each
other with the same bot on both sides.

## 1. With the same bot on both sides, aggro beats control by far more than it does among people

`mooo` (no search) on both sides, the five decks that have duels.ink human data (core bo1, Set 14, ~290k games), every
pair 400 games (100 deals, both seats, each seat going first once). `mooo-vs-mooo-4000.jsonl.gz`,
`python tools/aggro_gap_report.py`.

| matchup (row deck's win rate) | sim | sim going first / second | people |
|---|---|---|---|
| Amber/Steel v Emerald/Amethyst | 80% | 87 / 74 | 62% |
| Amber/Steel v Circle of Life | 71% | 80 / 62 | 53% |
| Princess Aggro v Circle of Life | 68% | 78 / 59 | 49% |
| Princess Aggro v Emerald/Amethyst | 73% | 82 / 64 | 57% |
| Amber/Steel v Detectives | 66% | 80 / 53 | 59% |
| Detectives v Circle of Life | 66% | 66 / 66 | 50% |
| Detectives v Emerald/Amethyst | 81% | 82 / 80 | 57% |
| Emerald/Amethyst v Circle of Life | 58% | 62 / 54 | 52% |
| Amber/Steel v Princess Aggro | 56% | 74 / 38 | 51% |
| Princess Aggro v Detectives | 57% | 70 / 44 | 68% |

The aggro mirror and aggro v Detectives are close to what people get. Every matchup of a control deck against a
non-control deck is 16-24 points worse for control than among people. The sim's aggro advantage is a control-piloting problem, not a
card-power one: the same lists are near 50% in human play (Rockstar Aggro 53.2% overall, Circle of Life 50.5%).

## 2. Control loses the race before it does anything

Control (Circle, Emerald/Amethyst) v aggro (Amber/Steel, Princess), first five turns of each side
(`python tools/aggro_gap_race.py`):

| | control | aggro |
|---|---|---|
| characters played | 3.8 | 7.5 |
| quests | 1.0 | 8.4 |
| challenges | 2.0 | 0.8 |
| unspent ink | 2.4 | 2.3 |
| final lore | 8.0 | 18.9 |

Control removes about two characters while aggro lands seven and a half, and it barely quests. Going first makes it
worse: aggro on the play wins 78-87% against control in the sim, while people on the play win 57-60% with these
colour pairs.

## 3. Search does not fix it

Control on `mooo+search` against aggro on plain `mooo` (240 games, `control-search-vs-aggro-240.jsonl`): control
wins 33%, up from 27% with no search on either side, still well below the ~47% people get with no edge in skill. The
turn-by-turn numbers barely move (characters 3.7, challenges 2.2 in five turns). A one-turn search with a value
model trained on bot games doesn't find a control plan.

## 4. Why: aggro is easy to pilot, control is not

Aggro's plan is what every bot does by default: play the best character on curve, quest, challenge when it's free.
A mediocre pilot loses little with it. Control needs things the bots don't do (from `results/control-audit`, PR 181,
still open on main):

1. **Payoffs inked instead of cast.** Prince Phillip inked 62% / cast 8% of copies seen in Circle; Strange Things
   82% / 10%. Inking is the wrapped bot's instinct and the search never looks at it.
2. **Sweepers without their set-up.** Malicious, Mean, and Scary removes 0.77 characters per cast, Prince Phillip
   1.03. The search scores one move and lets the rollout bot finish the turn, so a set-up turn never looks good.
3. **Mulligans tuned for tempo.** The earlier audit saw Malicious and To Wither a Flower sent back against aggro
   (how many cards go back is fine: 3.5 a game here, people 4.15; which cards is the issue).
4. **Leaf judge trained on games control loses.** The value model learned that control positions lose, so the search
   doesn't value stabilising (the no-bot-control retrain in PR 183 changed play by +0.7 ± 3.1).
5. **Rollouts never punish aggro.** Both sides in a rollout play without a plan, so aggro never pays for
   over-extending into a sweeper, and the search can't see the payoff of holding one.

Going first matters more here than among people (sim aggro 80% on the play v control) because nothing slows
aggro's turn-1-to-4 development.

## What would move it

- Search the ink choice (or at least never ink the deck's sweepers and payoffs while another card is inkable),
  scored by the same rollouts. Gap 1, cheapest.
- Two-move lines for set-up + payoff (PR 181's `lines=true` exists; measured -9.7 ± 10.2 overall and -20 ± 7.1 on
  control on the ladder, so it needs fixing before it helps).
- A control mulligan that keeps the early answer and the sweeper against fast decks (the learned mulligan model
  could take the opponent's archetype as an input; it already takes the opponent's deck).
- Rollout opponents that hold back against a sweeper and hold the sweeper on the control side.
- Use the duels.ink matchup table as a calibration target: a change that moves the control rows toward the human
  numbers is a real improvement even when bot-vs-bot win rates elsewhere don't move.

Code: main at 9915f9a. Cost: 4,000 unsearched games took 4 min on 4 cores; the searched
control games about 5 min. Searching Amber/Steel is the slow case (a few games in 6 minutes), so the reverse test
(aggro searched) was not run.

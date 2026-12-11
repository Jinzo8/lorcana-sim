# 16-bot double elimination, aggro on the play in round 1 (seeds 18, 19, 20)

Same 16 entries and seeding as `results/tourney16-de` (seed 17), with one change Hayden asked for: every aggro entry
has `"r1_first": true`, so it goes first in game 1 of its first-round series (all 8 first-round matches are aggro v
control). After game 1 the loser goes first, as before. Three runs on new seeds:
`league_season --entries entries.json --legs 0 --playoff 16 --best-of 3 --double --seed N`. Summaries from
`tools/de_report.py entries.json seed-18 seed-19 seed-20`.

## Overview

| seed | champion | deck | runner-up | control v aggro series | games | round 1 | going first won |
|---|---|---|---|---|---|---|---|
| 17 (earlier run, seeds decide game 1) | MOOO-FOCUS | Amber/Steel | CODY | 4-14 | 16-31 (34%) | 2-6 | 55/78 |
| 18 | CODY | Amber/Steel | MOOO-NODEEP (Princess) | 1-12 | 8-25 (24%) | 1-7 | 51/76 |
| 19 | MOOO-LEAFX | Emerald/Steel | MOOO-FOCUS (Amber/Steel) | 1-12 | 7-24 (23%) | 1-7 | 49/80 |
| 20 | MOOO-TIE | Emerald/Steel | MOOO-EXPOSE (Amber/Steel) | 2-11 | 7-24 (23%) | 2-6 | 52/79 |

- Aggro won all four titles, and both finalists were aggro each time. Seeds 19 and 20 needed the reset final.
- With aggro on the play in round 1, control won 4 of 24 first-round series (seed 17: 2 of 8).
- Control's best finish: 7th-8th in seeds 18 and 19 (SEGHER-CIRCLE, SEGHER-ER), 5th-6th in seed 20 (SEGHER-EA).
  SEGHERs won 12 series over the three runs, 3 of them against aggro (all in round 1, against MOOO-LEAFX, MOOO-TIE
  and CODY while on the draw in game 1) and 9 against other control entries in the losers bracket.

Caveat: one best-of-three bracket is mostly deck and luck; three brackets are still a small sample.

## seed-18

Champion **CODY** (cody, Amber/Steel, aggro); runner-up MOOO-NODEEP.
Control v aggro: series 1-12, games 8-25 (24%); round 1 (aggro on the play in game 1) 1-7. Going first won 51 of 76 games.

| round | winner | loser | score |
|---|---|---|---|
| wb1 | MOOO-NODEEP (Princess) | ZACH (E/R Portugal) | 2-1 |
| wb1 | MOOO-FUND (Princess) | SEGHER-EA (Emerald/Amethyst) | 2-1 |
| wb1 | MOOO-FOCUS (Amber/Steel) | MOOO-SEARCH (E/R Sky) | 2-0 |
| wb1 | MOOO-TIE (Emerald/Steel) | SEGHER-ER (E/R Portugal) | 2-0 |
| wb1 | CODY (Amber/Steel) | SEGHER-SKY (E/R Sky) | 2-0 |
| wb1 | MOOO-EXPOSE (Amber/Steel) | MATT (Emerald/Amethyst) | 2-0 |
| wb1 | MOOO-NOEXPOSE (Princess) | HUMAN (Circle of Life) | 2-0 |
| wb1 | SEGHER-CIRCLE (Circle of Life) | MOOO-LEAFX (Emerald/Steel) | 2-1 |
| lb1 | HUMAN (Circle of Life) | SEGHER-SKY (E/R Sky) | 2-0 |
| lb1 | MOOO-SEARCH (E/R Sky) | SEGHER-EA (Emerald/Amethyst) | 2-0 |
| lb1 | MOOO-LEAFX (Emerald/Steel) | ZACH (E/R Portugal) | 2-0 |
| lb1 | SEGHER-ER (E/R Portugal) | MATT (Emerald/Amethyst) | 2-0 |
| wb2 | MOOO-FOCUS (Amber/Steel) | MOOO-FUND (Princess) | 2-1 |
| wb2 | MOOO-EXPOSE (Amber/Steel) | MOOO-TIE (Emerald/Steel) | 2-1 |
| wb2 | MOOO-NODEEP (Princess) | SEGHER-CIRCLE (Circle of Life) | 2-1 |
| wb2 | CODY (Amber/Steel) | MOOO-NOEXPOSE (Princess) | 2-1 |
| lb2 | MOOO-LEAFX (Emerald/Steel) | MOOO-TIE (Emerald/Steel) | 2-0 |
| lb2 | MOOO-NOEXPOSE (Princess) | MOOO-SEARCH (E/R Sky) | 2-1 |
| lb2 | MOOO-FUND (Princess) | HUMAN (Circle of Life) | 2-1 |
| lb2 | SEGHER-CIRCLE (Circle of Life) | SEGHER-ER (E/R Portugal) | 2-0 |
| wb3 | MOOO-NODEEP (Princess) | MOOO-FOCUS (Amber/Steel) | 2-1 |
| wb3 | CODY (Amber/Steel) | MOOO-EXPOSE (Amber/Steel) | 2-1 |
| lb3 | MOOO-FUND (Princess) | SEGHER-CIRCLE (Circle of Life) | 2-1 |
| lb3 | MOOO-LEAFX (Emerald/Steel) | MOOO-NOEXPOSE (Princess) | 2-1 |
| wb4 | CODY (Amber/Steel) | MOOO-NODEEP (Princess) | 2-1 |
| lb4 | MOOO-EXPOSE (Amber/Steel) | MOOO-LEAFX (Emerald/Steel) | 2-0 |
| lb4 | MOOO-FUND (Princess) | MOOO-FOCUS (Amber/Steel) | 2-1 |
| lb5 | MOOO-FUND (Princess) | MOOO-EXPOSE (Amber/Steel) | 2-0 |
| lb6 | MOOO-NODEEP (Princess) | MOOO-FUND (Princess) | 2-1 |
| grand-final | CODY (Amber/Steel) | MOOO-NODEEP (Princess) | 2-0 |

## seed-19

Champion **MOOO-LEAFX** (mooo+search:leaf_expose=0.1,expose=0, Emerald/Steel, aggro); runner-up MOOO-FOCUS.
Control v aggro: series 1-12, games 7-24 (23%); round 1 (aggro on the play in game 1) 1-7. Going first won 49 of 80 games.

| round | winner | loser | score |
|---|---|---|---|
| wb1 | MOOO-NODEEP (Princess) | ZACH (E/R Portugal) | 2-1 |
| wb1 | MOOO-EXPOSE (Amber/Steel) | MATT (Emerald/Amethyst) | 2-0 |
| wb1 | MOOO-FOCUS (Amber/Steel) | MOOO-SEARCH (E/R Sky) | 2-0 |
| wb1 | MOOO-FUND (Princess) | SEGHER-EA (Emerald/Amethyst) | 2-0 |
| wb1 | SEGHER-ER (E/R Portugal) | MOOO-TIE (Emerald/Steel) | 2-0 |
| wb1 | CODY (Amber/Steel) | SEGHER-SKY (E/R Sky) | 2-1 |
| wb1 | MOOO-LEAFX (Emerald/Steel) | SEGHER-CIRCLE (Circle of Life) | 2-1 |
| wb1 | MOOO-NOEXPOSE (Princess) | HUMAN (Circle of Life) | 2-0 |
| lb1 | SEGHER-SKY (E/R Sky) | HUMAN (Circle of Life) | 2-1 |
| lb1 | MOOO-TIE (Emerald/Steel) | MATT (Emerald/Amethyst) | 2-0 |
| lb1 | SEGHER-CIRCLE (Circle of Life) | ZACH (E/R Portugal) | 2-1 |
| lb1 | MOOO-SEARCH (E/R Sky) | SEGHER-EA (Emerald/Amethyst) | 2-1 |
| wb2 | MOOO-LEAFX (Emerald/Steel) | MOOO-NODEEP (Princess) | 2-1 |
| wb2 | MOOO-FOCUS (Amber/Steel) | MOOO-FUND (Princess) | 2-1 |
| wb2 | MOOO-EXPOSE (Amber/Steel) | SEGHER-ER (E/R Portugal) | 2-1 |
| wb2 | MOOO-NOEXPOSE (Princess) | CODY (Amber/Steel) | 2-0 |
| lb2 | CODY (Amber/Steel) | MOOO-SEARCH (E/R Sky) | 2-0 |
| lb2 | MOOO-FUND (Princess) | SEGHER-SKY (E/R Sky) | 2-1 |
| lb2 | MOOO-TIE (Emerald/Steel) | MOOO-NODEEP (Princess) | 2-1 |
| lb2 | SEGHER-ER (E/R Portugal) | SEGHER-CIRCLE (Circle of Life) | 2-1 |
| wb3 | MOOO-EXPOSE (Amber/Steel) | MOOO-NOEXPOSE (Princess) | 2-1 |
| wb3 | MOOO-FOCUS (Amber/Steel) | MOOO-LEAFX (Emerald/Steel) | 2-0 |
| lb3 | CODY (Amber/Steel) | SEGHER-ER (E/R Portugal) | 2-0 |
| lb3 | MOOO-FUND (Princess) | MOOO-TIE (Emerald/Steel) | 2-0 |
| wb4 | MOOO-FOCUS (Amber/Steel) | MOOO-EXPOSE (Amber/Steel) | 2-1 |
| lb4 | MOOO-LEAFX (Emerald/Steel) | MOOO-FUND (Princess) | 2-1 |
| lb4 | CODY (Amber/Steel) | MOOO-NOEXPOSE (Princess) | 2-1 |
| lb5 | MOOO-LEAFX (Emerald/Steel) | CODY (Amber/Steel) | 2-0 |
| lb6 | MOOO-LEAFX (Emerald/Steel) | MOOO-EXPOSE (Amber/Steel) | 2-1 |
| grand-final | MOOO-LEAFX (Emerald/Steel) | MOOO-FOCUS (Amber/Steel) | 2-0 |
| grand-final-reset | MOOO-LEAFX (Emerald/Steel) | MOOO-FOCUS (Amber/Steel) | 2-1 |

## seed-20

Champion **MOOO-TIE** (mooo+search:quest_cand=true,leaf_tie=0.05, Emerald/Steel, aggro); runner-up MOOO-EXPOSE.
Control v aggro: series 2-11, games 7-24 (23%); round 1 (aggro on the play in game 1) 2-6. Going first won 52 of 79 games.

| round | winner | loser | score |
|---|---|---|---|
| wb1 | MOOO-NODEEP (Princess) | ZACH (E/R Portugal) | 2-0 |
| wb1 | MATT (Emerald/Amethyst) | MOOO-EXPOSE (Amber/Steel) | 2-1 |
| wb1 | SEGHER-SKY (E/R Sky) | CODY (Amber/Steel) | 2-1 |
| wb1 | MOOO-TIE (Emerald/Steel) | SEGHER-ER (E/R Portugal) | 2-0 |
| wb1 | MOOO-FOCUS (Amber/Steel) | MOOO-SEARCH (E/R Sky) | 2-1 |
| wb1 | MOOO-LEAFX (Emerald/Steel) | SEGHER-CIRCLE (Circle of Life) | 2-0 |
| wb1 | MOOO-NOEXPOSE (Princess) | HUMAN (Circle of Life) | 2-0 |
| wb1 | MOOO-FUND (Princess) | SEGHER-EA (Emerald/Amethyst) | 2-0 |
| lb1 | CODY (Amber/Steel) | HUMAN (Circle of Life) | 2-0 |
| lb1 | MOOO-EXPOSE (Amber/Steel) | SEGHER-ER (E/R Portugal) | 2-0 |
| lb1 | SEGHER-CIRCLE (Circle of Life) | ZACH (E/R Portugal) | 2-1 |
| lb1 | SEGHER-EA (Emerald/Amethyst) | MOOO-SEARCH (E/R Sky) | 2-1 |
| wb2 | MOOO-TIE (Emerald/Steel) | MATT (Emerald/Amethyst) | 2-1 |
| wb2 | MOOO-NOEXPOSE (Princess) | SEGHER-SKY (E/R Sky) | 2-1 |
| wb2 | MOOO-LEAFX (Emerald/Steel) | MOOO-NODEEP (Princess) | 2-1 |
| wb2 | MOOO-FUND (Princess) | MOOO-FOCUS (Amber/Steel) | 2-0 |
| lb2 | SEGHER-EA (Emerald/Amethyst) | SEGHER-SKY (E/R Sky) | 2-1 |
| lb2 | MATT (Emerald/Amethyst) | SEGHER-CIRCLE (Circle of Life) | 2-0 |
| lb2 | CODY (Amber/Steel) | MOOO-FOCUS (Amber/Steel) | 2-0 |
| lb2 | MOOO-EXPOSE (Amber/Steel) | MOOO-NODEEP (Princess) | 2-1 |
| wb3 | MOOO-TIE (Emerald/Steel) | MOOO-NOEXPOSE (Princess) | 2-0 |
| wb3 | MOOO-LEAFX (Emerald/Steel) | MOOO-FUND (Princess) | 2-1 |
| lb3 | SEGHER-EA (Emerald/Amethyst) | MATT (Emerald/Amethyst) | 2-1 |
| lb3 | MOOO-EXPOSE (Amber/Steel) | CODY (Amber/Steel) | 2-1 |
| wb4 | MOOO-TIE (Emerald/Steel) | MOOO-LEAFX (Emerald/Steel) | 2-1 |
| lb4 | MOOO-NOEXPOSE (Princess) | SEGHER-EA (Emerald/Amethyst) | 2-0 |
| lb4 | MOOO-EXPOSE (Amber/Steel) | MOOO-FUND (Princess) | 2-0 |
| lb5 | MOOO-EXPOSE (Amber/Steel) | MOOO-NOEXPOSE (Princess) | 2-1 |
| lb6 | MOOO-EXPOSE (Amber/Steel) | MOOO-LEAFX (Emerald/Steel) | 2-1 |
| grand-final | MOOO-EXPOSE (Amber/Steel) | MOOO-TIE (Emerald/Steel) | 2-1 |
| grand-final-reset | MOOO-TIE (Emerald/Steel) | MOOO-EXPOSE (Amber/Steel) | 2-0 |


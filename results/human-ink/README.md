# Human ink weight

Ink agreement on S14 games held out of the fit (`tools/human_ink.py --holdout 4`, then
`tools/ai_agreement.py --holdout 4 --kinds ink --policy greedy --w '{"human_ink": W}'`), 1,697 ink decisions:

| human_ink | AI inks the same card as the human |
| --- | --- |
| 0 | 37% |
| 1 | 45% |
| 2 | 51% |
| 4 | 55% |
| 8 | 57% |
| 100 | 57% |

The model alone (card preference + position features) picks the human's card 57% of the time on held-out games;
card preference alone gets 52%.

Strength (h2h_all.py, look-ahead AI): weight 1 vs 0: 50.0% +/- 2.4 over 288 games (h2h.txt);
weight 8 vs 0: 51.7% +/- 3.4 over 576 games, SPRT [-3,0] accepted "no loss" (h2h_weight8.txt). Default is 8.

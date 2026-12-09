# Human move model v3 as the tree search's move guide (2026-12-09)

Can ISMCTS (the AlphaZero loop's player) use the human move model (`lorcana/data/human_policy3_nogain.json`,
58.8% top-1 on held-out S14 games) as its PUCT prior instead of gen 4's self-play policy? This would let the
AlphaZero loop start from "plays like people" (AlphaGo's order).

`lorcana/ismcts.py` now loads `humannet.py` files ("kind": "human2") as priors (`_HumanPrior`). The human model
never scores inking (it was trained on the other moves), so inking needs its own share of the prior.

All runs: ISMCTS, 150 iterations, 4-turn leaf, `results/baseline/value.json`, vs the same with gen 4's prior,
paired games over every deck pairing (`h2h_all.py`).

| Human-prior setup | Games | Score vs gen 4 prior |
| --- | --- | --- |
| inking gets 50% of the prior, split evenly (`prior_ink` 0.5) | 288 | 20.8% ± 5.2 |
| same, flatter human model (`prior_temp` 3) | 144 | 20.8% ± 7.4 |
| inking gets 15% (`prior_ink` 0.15) | 144 | 0.7% ± 1.4 |
| **gen 4's prior decides inking, the human model splits the rest** (`prior_base`) | 144 | **45.1% ± 7.5** |

What this says: almost all of the loss was inking. With too little prior on inking the search stops inking
(one test game ended with 1 card in the inkwell), and an even split can't tell which card to ink. With gen 4 handling
inking, the human model guides the other moves about as well as gen 4 (45% ± 7.5: maybe a few points worse, too few
games to tell). The v1 human net cost 16 points as a prior; most of that was likely the same inking problem.

Use: `{"ai":"ismcts","kw":{"prior":"lorcana/data/human_policy3_nogain.json","prior_base":"results/az-run1/gen_4-policy.json"}}`.
Before an AlphaZero run starts from it, confirm with a larger test (`--sprt -3,0`, "no worse than 3 points").
Note: the human model's features call `ai.threatened`, so with this prior ISMCTS is no longer fully independent of
Optimus's code.

Files: `*.txt` (h2h reports), `*.jsonl.gz` (one line per game).

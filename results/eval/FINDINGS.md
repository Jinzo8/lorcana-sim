# Better position evaluation: what we learned (2026-12-09, stopped early at Hayden's request)

Options write-up: https://claude.ai/artifact/A6H9twefADwBvkGfrLt8AY

## Game tests (`tools/eval_ab.py`, 400 games each, duplicate blocks of 4, 95% paired by block)

| # | A | B | A score |
|---|---|---|---|
| 1 | Optimus, Megatron's value net replaces the learned model (`vnet_blend` 0.5, `learned_blend` 0) | Optimus | 52.5% ± 3.2 |
| 2 | Optimus, Megatron's value net added on top (`vnet_blend` 0.5) | Optimus | 51.0% ± 3.3 |
| 3 | Megatron with the AlphaZero gen 4 value net | Megatron | 49.5% ± 3.5 |

A more accurate predictor (82% vs 76%) did not make Optimus clearly stronger. 400 games resolve about ±3.3 points.

## Offline move-ranking check (`tools/rank_gate.py`, 902 decisions from 48 Optimus games)

Each candidate move's rollout end positions are labelled by 48 eval-free playouts to the end (Megatron's
rules-only playout policy). An eval is scored by regret (teacher's best minus the teacher's value of its pick).
Scoring a new eval takes about 20 seconds. Gate file: project files `eval-work/gate.pkl.gz` (54 MB).

| Eval | Regret (win-% points) | Paired vs today |
|---|---|---|
| Today's Optimus | 2.99 ± 0.43 | – |
| Without the learned model | 3.13 | +0.14 ± 0.21 |
| Learned model alone | 3.02 | +0.03 ± 0.35 |
| Megatron's net replaces learned model (test 1) | 2.40 | −0.59 ± 0.29 |
| Megatron's net added (test 2) | 2.56 | −0.43 ± 0.25 |
| Card net v1 replaces learned model | 2.49 | −0.51 ± 0.22 |

The check points the same way as the games for tests 1-2 but is more confident than the games were.
Caveat: the teacher is the same playout policy that produces the card net's Monte Carlo targets, so it favours
nets trained on those targets. Treat it as a screen, then confirm with games.

## Card-level value net v1 (`lorcana/cardnet.py`, `lorcana/cardnet_v1.json`)

Inputs: Megatron's 52 totals plus a learned vector per (zone, card) over 11 zones (hand, ready / exerted /
damaged characters, other cards in play, both discards). 128-64 MLP. Targets: half game result, half Monte Carlo
value. Trained on 39k positions from 1,200 greedy games and 2.7k from 80 Optimus/Megatron games (search games
weighted 3x); data in project files `eval-work/cardnet-data/`.
Held out: 83.9% accuracy, log loss 0.356 (Megatron's net on the same positions: 82.6%, 0.362).

Not game-tested. To use it: Optimus `w={"cnet_blend": 0.5, "learned_blend": 0, "cnet_file": "cardnet_v1.json"}`,
Megatron `MCTSPolicy(value="cardnet_v1.json")`.

## Next steps if picked up again
1. Generate the 1,200 Optimus/Megatron games (`tools/cardnet_data.py --mode search`, ~1 hour on 16 cores), add
   the 114k human-game positions, retrain, and gate.
2. 400-game tests of the net in Optimus and in Megatron.

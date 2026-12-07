# Self-play weight tuning (CMA-ES), 2026-12-07

Tuner: `tune_cma.py`, 19 evaluation weights, CMA-ES (popsize 13). Each candidate played 800 greedy-AI
games vs the PR #2 hand-picked weights (`BASE_W`) over all deck pairings, both seats, both play orders,
fresh seeds every generation. 40 generations total (run 1: gens 0-18, stopped; run 2: 21 more gens,
restarted from run 1's mean with sigma 0.45). ~415,000 games.

| Test | Tuned (`greedy_run2.json`) vs PR #2 weights |
|---|---|
| Greedy AI, 4,000 games | **51.2% ±1.5** |
| Lookahead AI (the real bot), 800 games | **50.4% ±3.5** |

By deck (lookahead): porfiry 54%, porfiry-v1 49%, amber-steel-worlds 62%, lilo-stitch-songs 57%, circle-of-life-worlds 28%.

Verdict: a small edge for the fast greedy bot that does not carry over to the lookahead bot. The PR #2
hand-picked weights were already near a (flat) optimum, so `lorcana/eval_weights.json` keeps them.
The tuned set notably values a character's lore more (c_lore 1.6 -> 3.9) and willpower more
(0.3 -> 0.84), and the lore-race clock and cards in hand less (race 6 -> 2.5, hand 0.8 -> 0.26), and it
hurts the Circle of Life deck (28%), so a per-deck weight set is a possible next step, as is tuning
with the lookahead AI directly (about 100x slower per game).

# AlphaZero-style loop, run 1 (2026-12-08)

`tools/alphazero.py` on Hayden's PC (16 cores), 400 self-play games and about 33-35k decisions per generation,
ISMCTS with 250 iterations and a 4-turn playout leaf, a 240-game paired gate, and a 52% bar to keep a new version.
Stopped by Hayden during generation 8 to reevaluate. Generation 4 is the best version.

| Gen | Value log loss (held out) | Policy CE / top-1 | vs best | Kept | vs Megatron (120) | Min |
|---|---|---|---|---|---|---|
| 1 | 0.672 → 0.459 | 1.84/15% → 1.83/36% | 51.2% ± 5.8 | no | – | 40 |
| 2 | 0.607 → 0.421 | 1.84/15% → 1.82/37% | 55.0% ± 5.4 | yes | 54.2% ± 6.7 | 47 |
| 3 | 0.472 → 0.472 | 1.78/45% → 1.78/43% | 52.9% ± 5.3 | yes | 56.7% ± 7.8 | 50 |
| 4 | 0.431 → 0.425 | 1.78/51% → 1.78/49% | 52.5% ± 4.3 | yes | not run (crash) | 41 |
| 5 | 0.430 → 0.430 | 1.73/57% → 1.72/56% | 47.9% ± 4.7 | no | – | 56 |
| 6 | 0.457 → 0.443 | 1.73/62% → 1.71/59% | 50.0% ± 4.4 | no | – | 67 (shared CPU) |
| 7 | 0.428 → 0.428 (lr 5e-4) | 1.71/65% → 1.70/61% | 46.7% ± 5.0 | no | – | 52 |

Before the loop, ISMCTS scored 51.0% ± 4.6 vs Megatron (`results/ismcts/FINDINGS.md`).

## What we learned

1. **The loop works and gave a small, real-looking gain early.** Three versions were kept in a row (gens 2-4), and
   the score vs Megatron went 51% → 54% → 57%. Each step is inside the error bars, though.
2. **It stalled after generation 4.** Gens 5-7 scored 47.9%, 50.0% and 46.7% against it.
3. **The value net is capped at about 77% accuracy by its inputs.** It only sees 52 totals (lore, number of
   characters, total strength, ink...), not which cards are where. Lower learning rates (5e-4, tested on 102k
   decisions with `tools/az_value_check.py`) stopped it from drifting but couldn't push it past generation 4's net.
4. **The policy net learns which move the search likes (top-1 from 15% to 65%), but the search itself is the
   ceiling.** At 250 iterations spread over a whole turn, its visit counts are noisy targets.
5. **The gate is noisy.** ±4.3 to 5.8 at 240 games against a 52% bar means a version that is no better gets kept
   about 1 time in 4 or 5. Gens 3 and 4 passed by 0.9 and 0.5 points.
6. **Operations:** run long jobs from their own git worktree (another session switching the shared clone's branch
   crashed gen 4's benchmark), and don't share the CPU with other sims.

## Recommended changes for run 2 (in order)

1. **Card-level value net inputs (offline test first, no new games).** Add each card's location to the inputs: own
   hand, both boards (ready / exerted / damaged), and both discards, counted per card for the 8 decks' card pool,
   plus the current 52 totals. Use a bigger net (e.g. 256 → 128). Train on the ~240k decisions already on the PC and
   check that held-out accuracy clearly beats 77% before spending a run on it. This needs the decisions to store the
   card lists, so step 1 is to log them in self-play (old data can be re-featurised only if positions are re-derived,
   so a short fresh self-play batch may be needed).
2. **Better value targets.** Train on a mix of the game result and the search's own estimate at the root
   (what AlphaZero follow-ups such as KataGo do). It is far less noisy than win/loss alone.
3. **More search where it is recorded.** Use 600-800 iterations on a random 25% of moves (only those become policy
   targets) and 150 on the rest (KataGo's playout cap randomization). That gives sharper targets at about the same speed.
4. **More varied self-play.** Dirichlet noise on the root priors, move sampling for the first 6 turns instead of 4,
   and deck pairings spread evenly.
5. **A sharper gate.** 400 paired games, or a sequential test that stops early when the answer is clear, and keep
   a new version only when its lower bound clears 50%.
6. **Benchmark generation 4 vs Megatron and Optimus** (its Megatron run crashed), so run 2 has a fixed yardstick.

## Human-trained nets (2026-12-08)

`tools/human_data.py` turned 3,696 duels.ink replays on Hayden's PC into 114k value positions and 98k policy
decisions (the replay owner's moves that the sim reproduces). Trained with `tools/train_nets.py` (card-level nets):
value net held-out human games 0.613 log loss / 66.1% (the existing card net 0.814 / 62.8%); policy net (rules-only,
linear) 42% top-1 / 75% top-3 on non-turn-end moves (random ≈ 19%).

Game tests, ISMCTS, 240 paired games each:

| Setup | Opponent | Score |
|---|---|---|
| Human value + human policy | gen 4 | 34.6% ± 5.3 |
| Human value + gen 4 policy | gen 4 | 50.8% ± 5.2 |
| Gen 4 value + human policy | gen 4 | 33.8% ± 5.8 |
| Human value + human policy | Megatron | 38.3% ± 5.6 |
| Gen 4 (both nets) | Megatron | **57.9% ± 5.5** |

The human value net is as good as generation 4's; the human policy net, used as search priors, costs about 16 points.
Run 2 starts from the human value net and generation 4's policy net, and keeps the human positions in every value
training (`--human`), with a 400-game gate.

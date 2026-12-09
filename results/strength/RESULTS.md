# Beyond the human baseline: first round (2026-12-09)

Starting point: main after PR 76 (look-ahead AI with `human_prior` 2, the human-style default).
Two ideas built on the human policy net, each tested against that default with `h2h_all.py --sprt 0,3`
(paired blocks, every deck pairing and mirror). Both runs were stopped before the sequential test
decided, once it was clear the gain is at most a couple of points.

| Idea | Option | Games | Score vs default (95%) | SPRT log-likelihood at stop |
| --- | --- | --- | --- | --- |
| Human net picks 2 extra moves for the search to look at (the moves people play that the one-step ranking leaves out; AlphaGo-style candidate prior) | `human_k: 2` | 606 | 51.2% ± 1.6 | -2.08 after 576 (reject at -2.94) |
| Rollout opponent replies like a person: greedy gain + 3 x log P_human(move) instead of plain greedy | `human_roll: 3` | 536 | 51.3% ± 2.3 | -1.36 after 432 |

Both lean slightly positive (about +1 point) but neither is a clear gain, so the defaults are unchanged.
Speed: `human_k` adds 2 candidates on wide decisions; `human_roll` costs ~6% per decision.

Position bank screen (`bank-screen.txt`): the bank's teacher is the pre-human-prior AI, so it favours turning the
human prior down (prior 0 and 1 both score lower regret than 2) even though prior 2 won head-to-head. It can't judge
human-prior ideas; rebuild it with a stronger teacher before relying on it for this line of work.

Also fixed: `tools/position_bank.py score` crashed on the saved bank (positions pickled before `PlayerState`
gained `revealed_ink`, `ink_log`, ...); missing fields are now filled with their defaults.

Files: `h2h-humank2-stopped-606.jsonl`, `h2h-humanroll3-stopped.jsonl` (one line per game), `*-sprt.txt` (run logs).

# Expert iteration, one round on Hayden's PC (2026-12-09, stopped by hand)

`python tools/expert_iter.py --gens 1 --games 300` (needed PR 86 to run on Windows). About 2.5 hours: 30 min for
300 self-play games plus training, then 2 hours of gate before Hayden stopped it. Files stay on the PC under
results/expert/gen01/ (not in git).

| | Result |
| --- | --- |
| Gate: new value + policy nets vs today's default | **51.2% ± 2.7** over 664 paired games; SPRT 0 vs +3 undecided (LLR -0.48, bounds ±2.94) |
| Value net, held-out | best after epoch 1 (log loss 0.432, 80.5% winner called) vs 0.5225 / 74.5% for the logistic model; by epoch 8 it overfit (train loss 0.093, held-out 0.547) and the last epoch is what the gate played |
| Policy net, held-out | top-1 67.1%, top-3 92.4% (greedy's own pick: 60.6%) |

By the new nets' deck: Amber/Steel 67%, Princess Aggro 61%, Porfiry v1 57%, Porfiry 55%, Detectives 51%, Circle of
Life 48%, Emerald/Amethyst/Red 44%, Emerald/Ruby 25% (16-20 games per pairing, so none of these is reliable).

## What we learned (all of round 1 + this)

1. Every idea so far lands within about ±2 points of today's AI: search tweaks (`human_k`, `human_roll`) and one
   round of self-play nets alike. A real gain needs either much more data or a different lever.
2. 300 self-play games are too few for the value net: it memorises them after 1-2 epochs. `train_nets.py` keeps the
   last epoch; keep the best held-out epoch instead (early stopping) and use thousands of games.
3. A gate that has to find a 1-3 point edge needs 1,500-2,000 games (about 5 hours on the PC, 3 in the cloud).
4. The position bank (bank 2: 813 positions from today's AI) screens search and evaluation changes in minutes, but
   its rollout teacher can't judge the human prior.

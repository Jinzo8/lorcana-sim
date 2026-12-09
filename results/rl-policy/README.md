# RL self-play for the human move model (AlphaGo step 2), 2026-12-09

`tools/rl_policy.py` starts from `lorcana/data/human_policy4.json` (the net behind CODY, MOOO and MATT) and improves it
by policy gradient (REINFORCE): it samples its moves (temp 1), and the moves of won games get more likely and those of
lost games less likely. Opponents: half the games against the four human bots (CODY, MOOO, MATT, ZACH; ZACH at a
quarter share because his search is ~10x slower), half against earlier snapshots of itself (AlphaGo's pool, so it
can't over-fit to one opponent). All 12 decks, both seats, random play order. Inking and mulligans stay the bots'
human-like rules, so only move choice learns.

## First cloud run (4 cores, 10 iterations x 128 games, lr 1e-3, about 15 minutes)

`python tools/rl_policy.py --out rl-cloud --iters 10 --games 128 --lr 1e-3 --eval-every 5 --eval-games 400 --snap-every 2`

| After | Games played | vs MOOO, 400 paired games at temp 0 (8 main decks) |
| --- | --- | --- |
| 5 iterations | 640 | **57.5% ± 3.2** |
| 10 iterations | 1,280 | **55.0% ± 3.0** |

MOOO is the starting net playing its top move, so this is the RL policy against its own starting point. A clear gain
after very little training; between iterations 5 and 10 it is flat (inside the error bars). Logs: `cloud-run-LOG.md`,
`cloud-run.log`. Iteration 5's net: `cloud-snap_0005.json`.

## Full run (Hayden's PC, its own git worktree, nothing else running)

```
python tools/rl_policy.py --out rl1 --iters 200 --games 256 --lr 3e-4 --eval-every 10 --eval-games 400
```

200 x 256 = 51,200 games. At ~0.3-1 core-second per game (ZACH games cost more) that is roughly 1-2 hours on 16 cores
plus the evaluations. `LOG.md` gets one line per iteration; stop and restart any time (it resumes from `state.json`).
Add `--eval-vs mooo,zach,optimus` to track it against the stronger bots too (Optimus is slower to evaluate).

AlphaGo's step 2 target: its RL policy beat its SL policy 80% of the time. Things to watch: the score vs MOOO should
keep climbing; if it stalls, lower `--lr` or add `--l2 1e-4` (pulls toward the human weights). If it starts beating
the bots but losing to its own snapshots, raise `--pool-max`.

## Next (step 3)

Value net trained on the RL policy's games, one position per game (AlphaGo's fix for the memorising that stalled
AlphaZero run 1), then both nets into ISMCTS.

## Short runs looking for errors (2026-12-09, cloud, 4 cores)

Every run starts from the same net with the same seed, so iteration 1 is the same games in all of them, and the
evaluations at a given iteration use the same 400 deals (paired vs MOOO, temp 0, 8 main decks). Logs: `short-runs/`.
These runs used MOOO as it was before PR 142, i.e. the plain start net, so 50% = no gain. MOOO now has extra rules on
top of the net, and the start net scores about 40% against it (row 0 of a new run's LOG.md).

| Run | Change | Iter 5 | Iter 10 | Iter 15 | Iter 20 |
| --- | --- | --- | --- | --- | --- |
| first run | lr 1e-3, 128 games/iter | 57.5% ± 3.2 | 55.0% ± 3.0 | | |
| `rv-lr3e4` | lr 3e-4 | 54.5% ± 3.1 | 54.2% ± 2.6 | | |
| `rv-ppo` | lr 3e-4, 4 PPO passes per batch (`--epochs 4`) | 53.2% ± 3.0 | 53.8% ± 2.7 | | |
| `rv-margin` | lr 1e-3, reward + 0.5 x lore difference / 20 (`--margin 0.5`) | 57.8% ± 3.7 | 56.8% ± 3.1 | | |
| **`rw-fix`** | **lr 1e-3, baseline fix (below)** | **60.0% ± 3.6** | **58.2% ± 3.1** | 56.8% ± 3.3 | 57.5% ± 3.7 |
| `rw-t05` | baseline fix, self-play at temp 0.5 (before the temp gradient fix in PR 146, so not a fair test) | 55.5% ± 3.8 | 54.2% ± 3.3 | 53.2% ± 3.7 | 54.2% ± 3.5 |
| `rw-big` | baseline fix, 256 games/iter | 58.8% ± 3.7 | 56.8% ± 3.4 | | |

Checks:
- **The eval is clean.** The untrained start net vs MOOO scores exactly 50.0% ± 0.0 over the same 400 games: same moves, same games.
- **The gain is learning, not noise in the weights.** The same-sized weight change in a random direction (each tensor's change
  shuffled with random signs) scores 51.5% ± 2.4 on iteration 10's deals, where the learned net scores 58.2% ± 3.1. The
  learned change is small (largest single weight change 0.03) and leans toward spending ink and the bigger greedy gain.
- Recorded moves are on-policy: in 20 logged games no recorded choice was replaced afterwards by the support-plan or
  challenge-first overrides (overridden choices are not learned from).

**Error found and fixed: the baseline was per snapshot.** Each snapshot in the pool had its own baseline, the mean result of
the few games played against it (128 pool games over up to 20 snapshots). That shrinks every pool game's advantage by
(n - 1) / n and gives a game against a snapshot met only once an advantage of zero, so it teaches nothing. Snapshots now
share one baseline; each bot keeps its own. Same deals: 60.0 / 58.2% vs the first run's 57.5 / 55.0% (inside the error
bars, but it can only help).

What didn't help: a lower learning rate and PPO reuse of each batch. The temp 0.5 run is void: its gradient ignored the
temperature (fixed separately in PR 146), so it needs a rerun. The lore margin is level with the fix (off by default). Twice the games per
iteration gives the same numbers.

**The real limit: every run reaches about +7 points by iteration 5 and stays there** (55-60% through iteration 20, whatever
the setting). The policy picks up the easy fixes fast, then the win/loss signal (one result for ~30 decisions) is too
noisy to find more. That is what AlphaGo's step 3 is for: a value net trained on these games gives each decision its own
baseline (actor-critic) instead of one per game, and later becomes the search's leaf value.

## Actor-critic: a value net as each decision's baseline (2026-12-09, `--critic`, off by default)

`--critic results/baseline/value.json` records the critic's inputs at every learner decision (dense features plus the
cards in own hand, own play, opponent play and opponent discard), and the advantage of each decision becomes
result - 2 P(win) + 1 from the critic, instead of one per-opponent baseline for the whole game. The critic starts as the
human-trained value net and is fine-tuned on every iteration's games (`critic.json` in the run folder).

Two 20-iteration runs (128 games each, lr 1e-3), same seeds and the same evaluation deals, against today's MOOO (since
PR 142 MOOO has extra rules on top of the net; the start net scores 38.5% ± 4.1). Logs: `critic/`.

| Run | Mean \|advantage\| | Iter 5 | Iter 10 | Iter 15 | Iter 20 |
| --- | --- | --- | --- | --- | --- |
| No critic (per-opponent baseline) | 0.96 | 44.8% ± 3.8 | 46.5% ± 3.6 | 48.2% ± 3.2 | 44.8% ± 3.7 |
| Critic | 0.56 | 43.8% ± 3.4 | 43.5% ± 3.9 | 45.0% ± 2.7 | 43.5% ± 3.7 |

The critic works as a critic: the spread of the advantages drops by 42%, and on each iteration's new games (before it
trains on them) it calls the winner 73% at iteration 1 and 82.5% at iteration 20 (`critic/critic-accuracy.txt`). It
doesn't make the policy play better: on the same deals it is 1 to 3 points behind the run without it at every check.
A likely reason is that its values are biased in the sim (it learned from human games, and the sim's matchups run
far more lopsided), so "result minus value" leans the policy toward whatever the critic misjudges.

What this says about the plateau: both runs gain about 6-10 points over the start net in the first 5-15 iterations and
then stop, with or without 40% less gradient noise. So the limit is not the noise in the win/loss signal. It is more
likely what this small net can express: its move features are fixed, and the learned change stays small (largest
weight change about 0.03). The next levers are search (AlphaGo step 4: ISMCTS with this net as the move prior and the
critic as the leaf value), or a policy net with more inputs.

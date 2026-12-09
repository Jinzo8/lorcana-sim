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

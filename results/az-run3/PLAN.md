# Self-play past human level: plan and run 3 (2026-12-09)

Goal (Hayden, point 3): the AI should learn to play well enough that self-play can take it past human level.
This file covers the self-play half. Imitating real players' moves (human policy net, `human_prior`, `human_ink`)
is worked on separately.

## Where the loop stands

| What | Result |
| --- | --- |
| AlphaZero run 1 (`tools/alphazero.py`, ISMCTS) | gens 2-4 kept, vs Megatron 51% -> 58%, then stalled (gens 5-7: 47-50% vs gen 4). `results/az-run1/FINDINGS.md` |
| Expert iteration round 1 (`tools/expert_iter.py`, Optimus + nets) | 51.2% +/- 2.7 vs default after 664 gate games, undecided. Value net overfit 300 games in 1-2 epochs |
| Human-trained nets | human value net = as good as gen 4's; human policy net as a search prior cost ~16 points |

Why it stalls (from those runs):
1. **Value targets are noisy.** Every position in a game gets the same 0/1 label, so 300-400 games are memorised in
   1-2 epochs.
2. **Policy targets are noisy.** 250 iterations spread over a whole turn give rough visit counts, and every decision
   pays for them.
3. **Self-play is narrow.** Moves are sampled only for the first 4 turns and the root has no exploration noise, so
   the games repeat the current best's habits.
4. **Gates are too small for the edges we're looking for.** 240-400 games at a fixed 52% bar keep a no-better
   version about 1 time in 4, and a real +2 is usually missed.
5. **The yardstick is Megatron, not the main AI.** Optimus is the strongest player, so it should be the bar.

## What's new in `tools/alphazero.py` (all off by default; runs 1-2 and their resumes are unchanged)

| Option | What it does | Fixes |
| --- | --- | --- |
| `--qmix 0.5` | Value target = half who won, half the search's own root value for that decision (KataGo-style). Held-out checks still score against who won | 1 |
| `--full-iters 600 --full-frac 0.25` | Playout cap randomization (KataGo): a random quarter of self-play decisions get a 600-iteration search and only those train the policy net; the rest use `--iters` and give value data only | 2 |
| `--dirichlet 0.3 --noise-frac 0.25` | AlphaZero root noise in self-play (with a policy prior) | 3 |
| `--gate-sprt 0,3` | The gate is `h2h_all.py`'s sequential test, `--gate` games at most; kept only if it accepts "+3 points". Undecided at the cap: the `--accept` score rule decides | 4 |
| `--bench-vs optimus` | Accepted generations are benchmarked against Optimus (default stays Megatron) | 5 |

`lorcana/ismcts.py` gains the matching options (`full_iters`, `full_frac`, `dirichlet`, `noise_frac`) and logs the
root value `q` with every recorded decision. With the options off, games are move-for-move the same as before
(checked on 2 seeded games).

## Offline check of `--qmix`

400 ISMCTS self-play games made in the cloud with run 2's starting nets (250 iterations, 4-turn leaf, baseline value
net, gen 4 prior; 32,892 decisions). Games split 280 train / 40 epoch selection / 80 test. The baseline value net
fine-tuned with each target, scored on the 80 test games against who won (mean of 2 seeds; `tools/az_qmix_check.py`,
output in `qmix-offline.txt`):

| Training games | qmix 0 (runs 1-2) | 0.25 | **0.5** | 0.75 | 1.0 |
| --- | --- | --- | --- | --- | --- |
| 70 | 0.412 / 79.7% | 0.400 / 80.5% | 0.391 / 81.3% | 0.385 / 81.5% | 0.389 / 80.9% |
| 280 | 0.390 / 80.8% | 0.384 / 81.3% | 0.372 / 82.2% | 0.371 / 81.9% | 0.370 / 81.4% |

(held-out log loss / winner called; starting net 0.504 / 75.1%.)

With qmix 0.5, 70 games train a value net as good as 280 games of win/loss labels (0.391 vs 0.390), so each
self-play game is worth about 4 times as much for the value net at this size. The edge shrinks as data grows
(0.390 -> 0.372 at 280 games). 0.5 called the most winners, so it's the suggested setting. This is offline only:
whether the better net plays better still needs the run 3 gate.

## Run 3 command (Hayden's PC, its own git worktree, nothing else running)

```
python tools/alphazero.py --out az3 --gens 10 --games 800 --iters 200 --full-iters 600 --full-frac 0.25 \
    --qmix 0.5 --dirichlet 0.3 --temp 6 --gate 1600 --gate-sprt 0,3 --bench 240 --bench-vs optimus \
    --start-value results/baseline/value.json --start-prior results/az-run1/gen_4-policy.json \
    --human human-nets/data --vlr 5e-4
```

Average search per self-play decision is 0.75 x 200 + 0.25 x 600 = 300 iterations (1.2x run 2), and 800 games per
generation instead of 400, so a generation's self-play takes about 2.4x as long as run 2's. The SPRT gate usually
stops well before 1,600 games when the answer is clear. If run 2 is still going, let it finish first: the two
would share the CPU.

## The road after run 3

1. **Run 3** (above). Success = a generation that passes the SPRT gate and scores over 50% against Optimus.
2. **Start from people.** AlphaGo's order: imitate people, then improve by self-play. The human-imitation work
   (PR 97, not merged yet) has a v2 human move model at 58% top-1 on held-out games (v1: 53%), with a rules-only
   version (`lorcana/data/human_policy2_nogain.json`, 56.7%) meant for search priors. Next step after it merges: a
   small adapter so ISMCTS can load it as `prior`, then screen it against gen 4's prior (the v1 human net cost 16
   points as a prior, so this needs a test before a run starts from it). Its `HumanPolicy` sampler can also make
   self-play openings more varied.
3. **League self-play.** Once a generation beats Optimus, play self-play games against a mix of past generations
   (`tools/league.py` already rates versions), so the loop can't chase its own tail.
4. **Speed.** Self-play is bound by the rules engine: about 25 core-seconds per game at 250 iterations (400 games
   took about 45 minutes on 4 cloud cores). A faster `Game.clone()` and legal-move generation is the biggest lever
   on how many games each generation gets.

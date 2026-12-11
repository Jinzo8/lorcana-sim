# Human move model v6: the overlay's watched games in the Rust model (2026-12-11)

Hayden's ask: take the newest human games the overlay spectated, check how well the human-play prediction model
predicts them, and use them to improve it.

## Which model

The bots' human move model is v5 (`rust/data/policy_v5.json`, [results/policy-v5](../policy-v5/README.md)), trained
in Rust on duels.ink replays only. The overlay's live logs (`data/live-games/`) were never in it: `policy_data`
read `.replay.gz` files only. (v4, `lorcana/data/human_policy4.json`, did use 7.3k overlay positions, but only the
`-v4` bots read it now. The default bots, `mooo`, `cody`, `matt`, `zach` and every `+search` bot, read d1, which is
v5 distilled from MOOO+search.)

New: `policy_data --decisions data/human-live/decisions.jsonl` reads the live logs as `tools/human_games.py` imports
them and writes `live.bin.gz`, flagged `F_LIVE`. Spectated games show neither hand, so nearly all their positions
use the rebuilt hand (what the mover plays later that turn), as v4 and v5 already do for replay opponents.
`policy_train` reports `held_out_live` and takes `--live-weight x`.

## Data (Hayden's PC, copied 2026-12-11 14:30 UTC)

- 555 live-log files -> 525 games (495 spectated, 27 his own, 3 unclear; 19 decoy games skipped) -> **499 games,
  18,587 positions** (18,295 rebuilt-hand). By day: Dec 7 24 games, Dec 8 202, Dec 9 6, Dec 10 88, Dec 11 205.
- 8,450 replays -> 429,884 positions (same as v5's 431k, the replay folder has barely grown).

## How well does v5 predict the newest games?

Time split: every game played from Dec 10 00:00 UTC on (293 games, **10,721 positions**) held out; nothing below
was trained on them.

| Model | Top-1 | Top-3 | Log loss |
| --- | --- | --- | --- |
| Greedy pick (largest one-step gain) | 49.9% | | |
| v4 (`human_policy4.json`) | 64.2% | 91.3% | 0.924 |
| d1 (the default bots' model, without the bot's additions) | 53.9% | 84.8% | 1.419 |
| **v5 (shipped)** | **69.4%** | **93.1%** | **0.794** |

v5 predicts the spectated players' moves well, though less well than replay opponents' (74.4% on held-out
rebuilt-hand replay positions): the overlay watches a different, broader set of players.

## Retraining with the older overlay games (train on games before Dec 10, score on Dec 10-11)

| Run | Newest games top-1 | Top-3 | Log loss |
| --- | --- | --- | --- |
| From scratch, replays only, seed 1 / seed 2 | 69.3% / 69.7% | 93.0% / 93.5% | 0.802 / 0.794 |
| From scratch, + overlay games (weight 1) | 69.6% | 93.4% | 0.785 |
| From scratch, + overlay games (weight 5) | 69.8% | 93.4% | 0.784 |
| From scratch, + overlay games (weight 20) | 68.8% | 92.7% | 0.819 |
| Fine-tune v5 one epoch, replays only (control) | 69.3% | 93.2% | 0.795 |
| **Fine-tune v5 one epoch, + overlay games (weight 10)** | **70.1%** | **93.4%** | **0.779** |
| Fine-tune v5 one epoch, + overlay games (weight 30) | 70.1% | 93.6% | 0.776 |

From scratch the overlay games are 2% of the data and move nothing beyond seed noise (about ±0.2). Fine-tuning v5
with them weighted up gives **+0.8 points top-1 and -0.016 log loss** over the same fine-tune without them, with
the replay held-out sets unchanged. A small, real gain; each day of watching adds about 4k positions.

## v6 (`rust/data/policy_v6.json`)

v5 fine-tuned one epoch on all replays + all 499 overlay games (weight 10, lr 0.0005, anchored to v5), usual md5
split. Held-out (`reports/policy_v6.report.json`):

| Held-out set | Positions | v5 top-1 | **v6 top-1** | v5 log loss | **v6 log loss** |
| --- | --- | --- | --- | --- | --- |
| Overlay games (md5 split) | 1,275 | 68.9% | **70.1%** | 0.797 | **0.778** |
| Rebuilt hand, replays + overlay | 21,444 | 74.4% | **74.6%** | 0.658 | **0.652** |
| Full hand, every format | 22,818 | 65.9% | **66.2%** | 0.863 | **0.860** |
| Full hand, Set 14 | 4,019 | 64.9% | **65.3%** | 0.889 | 0.889 |

Bot names: `mooo-v6`, `cody-v6`, `matt-v6`, `human-v6` (anything with `-v6`). See "The default" below for what the
plain names play on.

## Do the bots get stronger on v6 instead of v5? No.

`search_league`, duplicate deals, both seats:

| Match | Games | Win rate |
| --- | --- | --- |
| mooo-v6 vs mooo-v5 (seed 2001) | 800 | 50.0% ± 3.5 |
| mooo-v6 vs mooo-v5 (seed 3001) | 4,000 | 49.8% ± 1.5 |
| human-v6 vs human (v5) (seed 3001) | 4,000 | 50.5% ± 1.5 |

Predicting people a point better does not make a bot win more: v5 over v4 (+7 points top-1) was also only about
+1 point of win rate. The strength of the default bots comes from d1 (the search's choices) and the search itself.
v6 is for what needs to be human-like: the HUMAN/MIMIC bots and modelling the opponent.

## The default: half human (v6), half search-taught (d1)

Hayden's follow-up: "can we use v6 as default for all bots, and somehow blend the human choice with the search
moves?" The plain bots read d1, which is v5 retrained on the moves MOOO+search chose
([results/distill](../distill/README.md)). New setting `human_mix` (`+cfg:human_mix=x`): the bot's model score for a
move is (1 - x) x log P_d1 + x x log P_v6. Everything the bot adds on top (style lean, gain, trade, fundamentals,
the planner, the search and its `prior` on this score) is unchanged, so with the search on the pick is the search's
win estimate plus a nudge toward what d1 and real players would both do. Playouts inside the search and the planner
stay on d1 (same speed, and the playout bot is not the thing being made human-like).

Without search (the planner on, as the plain bots play), 4,000 games vs `mooo` (d1), seed 4001, ± 1.5:

| MOOO's model | Win rate vs MOOO on d1 |
| --- | --- |
| 25% v6 | 49.8% |
| **50% v6** | **50.0%** |
| 75% v6 | 49.1% |
| 100% v6 (a straight switch) | 48.6% |

With the search, vs `mooo+search` on d1 alone (ladder #1):

| Run | Games | 50% v6 | 100% v6 |
| --- | --- | --- | --- |
| seed 6001 (before rebasing onto main at 0e10f7c) | 384 | 51.0% ± 5.0 | 49.5% ± 5.0 |
| seed 7001, on main | 256 | 46.1% ± 6.1 | |
| seed 8001, on main | 512 | 51.0% ± 4.3 | |
| **all three** | **1,152** | **49.9% ± 2.9** | |

Without search on main (seed 4001 again, 4,000 games): 49.8% ± 1.5.

A straight switch to v6 costs about a point and a half without search; the half-and-half blend costs nothing
measurable either way. So since 2026-12-11:

- every plain bot (`mooo`, `cody`, `matt`, `zach`, the `+search` bots, the overlay's `mooo+search`) plays on the
  50/50 blend. `+cfg:human_mix=0` is the old d1-only bot; `-d1`, `-v5`, `-v6`, `-v4` names are unblended;
- HUMAN and MIMIC read v6 itself (`human-v5` is the old one).

Check that the default is the tested bot: before the rebase, `mooo` vs `mooo+cfg:human_mix=0` on seed 4001 gave the
same 1998-2002 as `mooo+cfg:human_mix=0.5` vs the old `mooo`. Game lines and summaries: `blend/`. Not done: a new distillation round
with v6 as the starting model (100 minutes of search games), which would bake the blend into one model.

## Redo it

```sh
python tools/human_games.py --live data/live-games --replays <empty folder> --out data/human-live --no-sim   # ~1 min
cd rust && cargo build --release --bin policy_data --bin policy_train
target/release/policy_data ../data/replays --out ../data/policy --threads 4                                   # ~2 min
target/release/policy_data --decisions ../data/human-live/decisions.jsonl --out ../data/policy-live           # seconds
mkdir -p ../data/train-all && ln -sf ../policy/shard-0-of-1.bin.gz ../policy-live/live.bin.gz ../data/train-all/
target/release/policy_train --data ../data/train-all --out data/policy_v6.json --init data/policy_v5.json \
    --anchor 0.05 --wd 0.05 --live-weight 10 --lr 0.0005 --epochs 1                                         # ~30 s
```

Time split: add `--test-after <unix time>` to the `--decisions` run. Reports in `reports/`, game lines in `*.jsonl`.

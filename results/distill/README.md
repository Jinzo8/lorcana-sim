# Teaching the no-search bots what the search finds (2026-12-10)

AlphaZero-style policy distillation, one round: MOOO+search played 3,146 games, every move its search chose
became a training target, and the v5 human move model was retrained so that MOOO's own move scores, **without
searching**, pick the move the search would pick. The new model is `rust/data/policy_d1.json`; bots on it are named
`-d1` (`mooo-d1`, `matt-d1`, `cody-d1`). **Since 2026-12-10 (Hayden's call) the plain names `cody`, `matt`, `mooo` play on d1**, and so do ZACH and every
`+search` bot (their instincts and the MOOO rollouts). The v5 bots stay as `cody-v5`, `matt-v5`, `mooo-v5`; the
Python-identical bots stay `-v4`.

## Result: fresh seeds, no search, 4,000 games per opponent (`league-fresh-seed2001.txt`)

`search_league --player X --opp cody,matt,mooo --games 4000 --seed 2001` (seed 2001 was never used for tuning;
settings were chosen on seed 7). ±1.5 points per cell (95%).

| Bot | vs CODY | vs MATT | vs MOOO | Mean |
|---|---|---|---|---|
| mooo | 53.8% | 51.6% | 50.0% | 51.8% |
| **mooo-d1** | **58.9%** | **54.9%** | **54.6%** | **56.1% (+4.3)** |
| matt | 53.2% | 50.0% | 48.4% | 50.5% |
| **matt-d1** | **57.1%** | **52.8%** | **51.9%** | **53.9% (+3.4)** |
| cody | 50.0% | 46.8% | 46.2% | 47.7% |
| cody-d1 | 51.0% | 47.0% | 47.2% | 48.4% (+0.7, within noise) |

Same speed as before (about 0.02 s a game). CODY gains least: it samples its moves at temperature 1, so a better
ranking changes fewer of its moves. For scale, v5 over v4 was about +1 point, and the search itself is ~+18-20.

## With the search on (a small check, `search-check-seed2001.txt`)
96 games per opponent, same seeds: mooo+search 69.8 / 65.6 / 64.6% (mean 66.7%), **mooo-d1+search 76.0 / 69.8 /
68.8% (mean 71.5%)** against CODY / MATT / MOOO. +4.8 points but only 288 games each (about ±5.4), so a hint, not
proof, that the better instincts also make a better search. Since d1 became the default, `mooo+search` and ZACH use it.

## How it works
- **Recording** (`bot/search.rs`, `SearchPolicy.rec`): at every decision the search actually searched, it records
  the v5 model's inputs read from the redealt copy the bot ranks on (`hide`), the bot's own move scores, the
  model's part of them (`Searchable::model_logp`), the search's move and the bot's own top move.
- **Offsets** (`learn/distill.rs`): a bot's move score is log P_model + what the bot adds (style lean, one-step
  gain, trade, fundamentals, deck notes). That added part is stored per move and held fixed in training, so the
  model learns exactly the correction the bot needs and the `-d1` bot is otherwise the same bot.
  `rust/tests/distill.rs` checks the stored inputs rescore to the bot's model part.
- **Data** (`bin/distill_data`): teacher `mooo+search` (the default search: 36 playouts, 3 turns, value-model leaf).
  Opponents in turn: itself (both seats recorded), CODY, MATT, MOOO; the bot league's 8 decks, every pairing and
  mirror. 3,146 games, 104,809 positions, 10.0% where the search overruled MOOO. 100 minutes on the 4-core cloud
  container; no replays used. The teacher won 65.2% of its games against the plain bots.
- **Training** (`bin/policy_train --offsets --init rust/data/policy_v5.json --cands 6 --epochs 6 --lr 0.001`):
  starts from v5, softmax over the 6 moves the bot ranks highest (the moves the search tried), split by game.
  About 30 s. `--sharp` and `--anchor` exist but did not help.

| Tried on seed 7 (2,000 games per opponent, mean vs CODY/MATT/MOOO; mooo = 51.0%) | Mean |
|---|---|
| 6 epochs, lr 1e-3, top-6 moves (chosen) | 56.1% |
| 10 epochs | 56.0% |
| lr 2e-3 | 55.9% |
| all moves in the softmax | 55.9% |
| 4 epochs | 55.5% |
| scores x3 in the loss (`--sharp 3`) | 55.1% |

## Held-out positions (`policy_d1.report.json`, 11,141 positions from held-out games)
The new bot matches the search's choice less often than MOOO did (83.0% vs 89.7%) but with better log loss
(0.583 vs 0.693), and on the positions where the search overruled MOOO it now finds the search's move 14.6% of
the time (MOOO 0%) and in its top 3 78% (74%). Top-1 agreement is not the target: the search's overrules are
noisy (36 playouts and a 3-point margin), and the win rate is what improved.

## Hidden information
The model reads only `learn::policy::observe` (visible zones: own hand, both boards, discards, own inkwell, the
opponent's revealed ink and known hand cards) and the turn context. In data generation everything was read from
the search's redealt copy, so no record holds the opponent's real hand or deck order.

## Round 2: d2 (2026-12-10, `league-d2-fresh-seed2001.txt`)
Hayden asked for a second round. Teacher: the new default `mooo+search` (d1 instincts, d1 MOOO rollouts),
3,149 games, 105,017 positions (10.3% overruled), opponents the d1 CODY / MATT / MOOO; it won 64.1% against them.
d2 = d1 fine-tuned on the new data alone (6 epochs, lr 1e-3, top-6 moves; adding round 1's data or a lower rate was
no better on seed 7). `rust/data/policy_d2.json`, bots `-d2`. **Not the default.**

Fresh seed 2001, 4,000 games per opponent, opponents are the d1 defaults:

| Bot | vs CODY | vs MATT | vs MOOO | Mean |
|---|---|---|---|---|
| mooo (d1) | 58.0% | 52.2% | 50.0% | 53.4% |
| mooo-d2 | 58.6% | 54.0% | 51.8% | 54.8% (+1.4) |
| matt (d1) | 56.4% | 50.0% | 47.8% | 51.4% |
| matt-d2 | 52.9% | 47.2% | 44.7% | 48.3% (-3.1) |
| cody (d1) | 50.0% | 43.6% | 42.0% | 45.2% |
| cody-d2 | 44.4% | 39.8% | 39.2% | 41.1% (-4.1) |

Round 2 gains a third of round 1 for MOOO and hurts the other two. The corrections are learned on top of MOOO's own
added terms (fundamentals, its lean, temperature 0); after two rounds they fit MOOO and no longer suit MATT's and
CODY's styles, which sample at temperature 0.5 and 1. A MATT or CODY version would need its own teacher
(`distill_data --teacher matt+search`).

## Next (not done)
- Per-bot teachers (`matt+search`, `cody+search`) so each bot learns corrections that fit its own style.
- Store the search's playout values per move to train on soft targets, which should cut the label noise.
- More teacher data: positions grow ~60k an hour on 4 cores.

## Reproduce
    cd rust && cargo build --release
    ./target/release/distill_data --out ../data/distill --secs 6000 --threads 4
    ./target/release/policy_train --data ../data/distill --offsets --init data/policy_v5.json --cands 6 \
        --epochs 6 --lr 0.001 --out data/policy_d1.json
    ./target/release/search_league --player mooo-d1 --opp cody,matt,mooo --games 4000 --seed 2001

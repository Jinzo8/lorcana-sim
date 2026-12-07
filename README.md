# lorcana-sim

A Disney Lorcana simulator: a rules engine (Comprehensive Rules v2.0.0) plus AI players, for running
thousands of Bo1 Core games between two decklists and measuring win rates.

## Quick start (Python 3.10+, no dependencies)

```
python run.py --games 20 --deck-a porfiry --deck-b amber-steel-worlds --log      # quick look + one game log
python batch.py --deck-a porfiry --deck-b amber-steel-worlds --games 1000 \
    --ai-a lookahead --ai-b lookahead --out results/run.jsonl                     # parallel, saves per-game results
python tune.py '{"opp_mult":1.3}' --games 3000                                    # test AI weight changes
```

Decks: `porfiry`, `porfiry-v1`, `amber-steel-worlds`, `circle-of-life-worlds`, `lilo-stitch-songs` (see `lorcana/decks.py`).

## Layout

- `lorcana/engine.py` – game state, turn structure, inking, questing, challenges, shift, singing, state checks
- `lorcana/abilities.py` – card abilities, implemented card by card
- `lorcana/cards.py` – card definitions (data from duels.ink)
- `lorcana/ai.py` – `GreedyPolicy` (one-step), `LookaheadPolicy` (plays out the rest of the turn and the
  opponent's next turn over sampled hidden hands). Strongest settings so far:
  `{"all_challenges": true, "top_k": 6, "samples": 4}`
- `decks/`, `docs/strategy-notes.md` – decklists and strategy notes the AI follows

## Results so far (Porfiry going second vs Worlds 2026 Amber/Steel)

| Run | AI | Games | Porfiry win rate | File |
| --- | --- | --- | --- | --- |
| 1 | first look-ahead, both sides | 500 (of 1,000 alternating) | 18.0% | porfiry-vs-amber-steel-lookahead.jsonl |
| 2 | upgraded for Porfiry only (not fair) | 5,000 | 25.6% ± 1.2 | porfiry-second-vs-amber-steel-5000.jsonl |
| 3 | upgraded, both sides (stopped early) | 2,000 | 23.7% ± 1.9 | porfiry-second-vs-amber-steel-fair-partial.txt (totals only) |
| 4 | upgrade round 1, both sides | 5,000 | 25.8% ± 1.2 | porfiry-second-vs-amber-steel-5000-v3.jsonl |
| 5 | upgrade round 2, both sides (stopped early) | 1,126 | 24.7% ± 2.5 | porfiry-second-vs-amber-steel-5000-v4.jsonl |

Summary table: `results/summary-going-second-runs.csv`. Head-to-head AI test results: `results/upgrade-tests-*.txt`.

## Results: Porfiry vs Worlds 2026 #1 Emerald/Amber "Circle of Life"

![Win rate by AI version](results/charts/porfiry-vs-circle-of-life-win-rates.png)

| Run | AI | Games | Porfiry win rate (95%) | First / second |
| --- | --- | --- | --- | --- |
| First AI | look-ahead both sides (`all_challenges`, `top_k` 6, `samples` 4) | 1,000 | 67.8% ± 2.9 | 67.4% / 68.2% |
| Round 1 upgrade | + `feat: "all"` both sides (combos, combo-piece inking), Circle of Life `race` 5.5 | 5,000 | 68.0% ± 1.3 | 65.7% / 70.4% |
| Round 2 upgrade | + `feat: "round2"` (ink past 7 toward big cards, steadier mulligans) | 750 (stopped early) | 64.8% ± 3.4 | not recorded |

A/B screening runs for each AI change are in `results/experiments/`; none moved the win rate past noise.
Logged-game analysis scripts and a 120-game sample are in `results/analysis/`. The AI still plays the
Emerald/Amber combo less often than a strong human would, so treat these numbers as an upper bound for Porfiry.

## AI upgrade round 3 (2026-12-07): 100-game multi-deck sim

`python sim100.py --games 100 --out results/x` plays every deck pairing and mirror (all five decks),
saves every game log and a per-turn audit (unspent ink, cards left in hand). `python h2h_all.py NEW OLD`
plays two AI configs against each other across every pairing, both seats and both play orders.

| Change | Head-to-head vs previous AI |
| --- | --- |
| Look-ahead judges the position from the side about to move, and also tries "play this, then end the turn" (now default) | 52.0% ± 3.5 (800 games) |
| Turn-aware judging alone | 50.5% ± 3.5 (800) |
| Ink every turn up to 7 | 38.5% ± 6.9 (200), rejected |
| Keep removal and combo cards out of the inkwell | 45.5% ± 6.9 (200), rejected |
| Two-step combo search + keep key cards + ink toward 9-drops | 44.5% ± 6.9 (200), rejected |
| 6 samples instead of 2; threat weights; inking thresholds | 47 to 50% (200 each), no gain |

Same 100 seeds, old vs new AI: turns that ended with a castable character still in hand dropped from
11 to 4, and turns spent doing nothing but inking from 66 to 54 (`analysis/blunders.py`).

Deck-by-deck advice for human play, backed by these runs: `docs/playbook.md`.

## Known gaps

Items, locations and moving aren't implemented yet; only cards in the listed decks have abilities.
"Bag" triggers resolve immediately.

## Evaluation weights and self-play tuning

The AI's position evaluation weights live in `lorcana/eval_weights.json` (keys missing there fall back to
`BASE_W` in `lorcana/ai.py`, the PR #2 hand-picked set). `python tune_cma.py --gens 40 --games 800`
tunes them by CMA-ES self-play (`--resume` continues a stopped run). Test a weight file with
`python h2h_all.py '{"w":"path.json"}' '{"w":"base"}' --games 800`. First result: no gain over the
hand-picked weights for the lookahead AI (50.4% ±3.5); see `results/tuning/RESULTS.md`.

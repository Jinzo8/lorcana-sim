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

Decks: `porfiry`, `porfiry-v1`, `amber-steel-worlds`, `circle-of-life-worlds`, `lilo-stitch-songs`, `detectives-worlds` (see `lorcana/decks.py`).

PyPy also works (`pypy3 batch.py ...`) and gives identical games, but it was not faster in testing
(`results/pypy-benchmark/`), so plain Python is the recommended way to run.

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

## Best-of-3 matches across all decks

`python match.py --out results/bo3/x.jsonl` plays 100 Bo3 matches (loser goes first), `python analyze_bo3.py`
summarises them. 600 matches so far: Amber/Steel wins 72% of matches; Porfiry 53% overall, 40% of matches vs
Amber/Steel and 62% vs Circle of Life. Details and caveats: [results/bo3/FINDINGS.md](results/bo3/FINDINGS.md).

Everything learned so far, including the AI skill tests (`skills.py`): [docs/learnings.md](docs/learnings.md).

![Best-of-3 summary](results/charts/bo3-600-summary.png)

## Known gaps

Items, locations and moving aren't implemented yet; only cards in the listed decks have abilities.
"Bag" triggers resolve immediately.

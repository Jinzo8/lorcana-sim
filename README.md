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

Decks: `porfiry`, `porfiry-v1`, `amber-steel-worlds`, `lilo-stitch-songs` (see `lorcana/decks.py`).

## Layout

- `lorcana/engine.py` – game state, turn structure, inking, questing, challenges, shift, singing, state checks
- `lorcana/abilities.py` – card abilities, implemented card by card
- `lorcana/cards.py` – card definitions (data from duels.ink)
- `lorcana/ai.py` – `GreedyPolicy` (one-step), `LookaheadPolicy` (plays out the rest of the turn and the
  opponent's next turn over sampled hidden hands). Strongest settings so far:
  `{"all_challenges": true, "top_k": 6, "samples": 4}`
- `advisor/`, `extension/` – live move advisor for duels.ink: a local server that runs the AI on a
  real game position, and a Chrome overlay that reads your game and shows the move (see `extension/README.md`)
- `decks/`, `docs/strategy-notes.md` – decklists and strategy notes the AI follows

## Results so far (Porfiry vs Worlds 2026 Amber/Steel)

| Run | AI | Games | Porfiry win rate |
| --- | --- | --- | --- |
| Alternating first player | look-ahead, both sides | 1,000 | 27.1% (36% first, 18% second) |
| Porfiry going second | upgraded for Porfiry only | 5,000 | 25.6% ± 1.2 |
| Porfiry going second | upgraded for both sides | 2,000 (stopped early) | 23.7% ± 1.9 |

## Known gaps

Items, locations and moving aren't implemented yet; only cards in the listed decks have abilities.
"Bag" triggers resolve immediately.

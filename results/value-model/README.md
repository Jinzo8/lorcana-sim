# Value model (2026-12-10)

> **2026-12-11: the shipped model is now trained on Hayden's replays only** (no bot games; Hayden: the rules-only
> bots are too weak to learn from, add bot games back once the bots are better). The previous replays + 80k bot
> games model is kept as `rust/data/value_model_botmix.json` (`leaf=value@data/value_model_botmix.json` or
> `LORCANA_VALUE_MODEL` to use it). Details: `replays-only/README.md`.

A Rust-native model of **a player's chance to win from what that player can see**, built as the evaluation
function for the look-ahead search (`leaf: "value"`). First layer of the AlphaGo-style stack (value, then hand
guesser, policy, MCTS).

## What it reads (`rust/src/value/features.rs`, `value::observe(g, p)`)
- 78 numbers: per side (lore, race clock, board lore, lore questable now, strength, willpower left, threatened and
  evasive characters, bodyguards, wards, items, locations, ink and ready ink, hand / deck / discard sizes, ...),
  p's own hand (playable now / next turn, inkable, songs, shift targets, costs), the turn, who moves, the
  hand-written `evaluate` and the old learned logit.
- A bag of visible cards in 10 zones: own hand, both boards (ready / exerted), both discards, own inkwell, the
  opponent's revealed ink, opponent hand cards p saw go there.
- Never the opponent's unseen hand or either deck. `rust/tests/value_hidden.rs` redeals and rewrites every hidden
  card at thousands of positions and checks the inputs don't move (and fails if the opponent's hand is added).

## Model and training (`tools/value_train.py`, plain numpy)
Each card has one 32-number vector shared by all zones; each zone projects the sum of its cards into the first
layer. Dense + cards -> 128 tanh -> 64 tanh -> logit, plus a linear path, then a temperature fitted on the
validation games. Weights: `rust/data/value_model.json` (0.6 MB; override with `LORCANA_VALUE_MODEL`).

Data, all made by `rust/target/release/valuedata`:
- 8,456 duels.ink replays (669k positions, the replay owner's view only), on Hayden's PC; replay data stays off git.
- 80,000 bot games (CODY / MATT / MOOO, all named decks; 3.76M positions, both players' views), 3M used.

Split by game, never by position. Replays: the newest 15% by play time are the test set (1,263 games), the 10%
before them validation. Self-play: 5% / 5%. Variant chosen on validation loss (`round2_*.json`; round 1 without
the temperature was overconfident, `report_*.json`).

## Held-out results (`report.json`)
| Test set | Value model | evaluate, T=25 (search leaf before) | evaluate, calibrated | human value net (results/baseline) |
|---|---|---|---|---|
| replays, 1,263 games (log loss / accuracy) | **0.553 / 69.6%** | 0.823 / 62.3% | 0.684 / 62.4% | 0.625 / 66.2% |
| account 2 replays, 619 games | **0.537 / 71.0%** | 0.820 / 62.8% | 0.677 / 63.0% | 0.620 / 66.6% |
| main account replays, 644 games | **0.570 / 68.2%** | 0.827 / 61.8% | 0.691 / 61.8% | 0.631 / 65.7% |
| self-play, 4,000 games | **0.370 / 83.4%** | 0.486 / 77.1% | 0.464 / 77.1% | 0.627 / 68.5% |

Accuracy on replays by turn: 55% (turns 1-4), 61% (5-8), 72% (9-12), 80% (13+). The human value net was trained
on some of these replays, so its numbers may flatter it.

## In the search (`league_value.jsonl`, `league_eval.jsonl`)
ZACH (MOOO + search) vs CODY / MOOO / MATT, 504 games each way on the same seeds, only the leaf changed:

| Leaf | ZACH score | vs CODY | vs MOOO | vs MATT |
|---|---|---|---|---|
| value model | **69.4%** | 72.0% | 69.6% | 66.7% |
| evaluate | 62.3% | 63.1% | 60.1% | 63.7% |

Paired difference **+7.1 points (95% interval +3.8 to +10.5)**; 57 games flipped to wins, 21 to losses. About
10% slower per game. Run on the search before PR 158 (main's ZACH search).

**Default since 2026-12-10 (Hayden's call):** every bot's search scores its leaf with the value model
(`SearchConfig::default` and the roster's `default_search`; `leaf=eval` / `leaf=learned` still work). On main's
search layer with policy v5, `mooo+search` (36 playouts, 3 turns) over CODY / MATT / MOOO, 144 games each,
seed 7, same deals both ways:

| Leaf | vs CODY | vs MATT | vs MOOO | total |
|---|---|---|---|---|
| value model | 69.4% | 73.6% | 72.9% | **72.0%** (311 / 432) |
| learned model (previous default) | 68.1% | 73.6% | 70.1% | 70.6% (305 / 432) |

+1.4 points, inside the noise (about +-4 points), and slightly faster per game.

## Rerun
    rust/target/release/valuedata selfplay --games 80000 --seed 7 --threads 14 --out data/value/self
    rust/target/release/valuedata replays <path>/data/replays --out data/value/human
    python tools/value_train.py data/value/human data/value/self --self-max 3000000 --l2-card 1e-3 \
        --out rust/data/value_model.json --report results/value-model/report.json
    rust/target/release/valuedata score data/value/human --n 5     # Rust reads the same numbers numpy wrote

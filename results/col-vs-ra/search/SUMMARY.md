# Search on KRISTON: Circle of Life vs MOOO (Ruby/Amethyst), Rust, 2026-12-10

After merging main (Rust search layer, MOOO = human model + fundamentals, fund 2.0). Opponent: MOOO without search.
Seeds 1209*100000+i, first player alternates. "+search" = roster default_search (36 playouts a move, 3 turns, learned
leaf, 3-point margin). KRISTON-LITE = old MOOO (no fund term) + principles.

| Circle of Life bot | Games | Win | First / second |
|---|---|---|---|
| KRISTON-LITE+search | 4,000 | 72.3% ±1.4 | 76% / 68% |
| MOOO+search (control) | 2,000 | 72.9% ±1.9 | 78% / 68% |
| KRISTON-LITE | 10,000 | 50.5% ±1.0 | 56% / 45% |
| MOOO (mirror) | 10,000 | 49.7% ±1.0 | 55% / 45% |

On the 2,000 shared seeds: KRISTON+search 73.4 vs MOOO+search 72.9 (paired +0.5 ±1.6); search alone adds ~21-23
points to either bot. With search, Circle of Life holds Ruby/Amethyst to 10.8 final lore (14.4-14.8 without).

## Value-model leaf (leaf=value: rust/src/value + data/value_model.json, from branch claude/project-thread-gtalcy)
2,000 games each, same first 2,000 seeds:

| Circle of Life bot | Value leaf | Learned leaf (same seeds) | Paired diff |
|---|---|---|---|
| KRISTON-LITE+search | 73.5% | 73.3% | +0.1 ±1.8 |
| MOOO+search | 74.1% | 72.9% | +1.2 ±1.9 |

KRISTON vs MOOO with the value leaf: -0.7 ±1.5. The leaf choice barely matters here; the principles still add nothing on top of search.

## Blending the principles into the search (2,000 games each, same seeds, paired)
1. Principled rollouts (`kriston-lite+search:roll=kriston-lite`, learned leaf): 73.0%, -0.4 ±1.6 vs the same bot
   with MOOO rollouts. In the Rust HumanPolicy the turn assessment is now kept in rollouts too (no parity effect).
2. Principles head on the value leaf (`leaf=value+princ`): value-model logit + logistic head on 10 principle features
   (bot/principles.rs `features`), fitted by tools/princ_head.py on 9,000 MOOO vs CODY games over 12 decks
   (rust/target/release/princdata; held-out games: log loss 0.414 -> 0.402, accuracy 80.6 -> 80.7%;
   rust/data/princ_head.json, LORCANA_PRINC_HEAD to override). Result 72.9%, -0.6 ±1.4 vs the plain value leaf.
Neither blend changes the win rate.

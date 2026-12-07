# Optimus vs Megatron, Detectives vs Amber/Steel, decks and play order swapped every game (2026-12-07)

Planned 2,000 games; stopped at 363 on request. Report uses the 360 games in complete blocks of 4 (same shuffle seed, each AI plays each deck on the play and on the draw), seeds from 20261208. Raw file has all 363.

`python tools/swap_sim.py --games 2000 --out results/swap/x.jsonl` (resumable), `python tools/swap_sim.py --report results/swap/optimus-vs-megatron-swap-360.jsonl`

```
# 360 games, Optimus vs Megatron, detectives-worlds vs amber-steel-worlds

## By AI
- optimus: 56.7% ± 5.1 (204/360)
  - on the play: 71.1% ± 6.6 (128/180)
  - on the draw: 42.2% ± 7.2 (76/180)
- megatron: 43.3% ± 5.1 (156/360)
  - on the play: 57.8% ± 7.2 (104/180)
  - on the draw: 28.9% ± 6.6 (52/180)
## By deck
- detectives-worlds: 28.9% ± 4.7 (104/360)
  - on the play: 43.3% ± 7.2 (78/180)
  - on the draw: 14.4% ± 5.1 (26/180)
- amber-steel-worlds: 71.1% ± 4.7 (256/360)
  - on the play: 85.6% ± 5.1 (154/180)
  - on the draw: 56.7% ± 7.2 (102/180)
## Player going first
- first player wins: 64.4% ± 4.9 (232/360)
## Every combination (Optimus win rate)
- Optimus on detectives-worlds, Optimus first: 51.1% ± 10.3 (46/90)
- Optimus on detectives-worlds, Megatron first: 20.0% ± 8.3 (18/90)
- Optimus on amber-steel-worlds, Optimus first: 91.1% ± 5.9 (82/90)
- Optimus on amber-steel-worlds, Megatron first: 64.4% ± 9.9 (58/90)

Draws / turn cap: 0. Median game length: 13 turns.
```

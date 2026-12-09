# Megatron play_guard (2026-12-09)

Megatron on `amethyst-steel-ccq` vs Optimus on `amethyst-ruby-glasgow`, 300 games on the same seeds (40000+i;
seats and play order alternate). `tools/pass_check.py` logs every turn Megatron ends while it could still play a card.

| | Before (play_guard off) | After (play_guard on, items too, outs tie-break) |
|---|---|---|
| Megatron wins | 64 / 300 (21.3% ± 4.6) | 63 / 300 (21.0% ± 4.6) |
| Turns ended with a castable card | 476 (1.59 a game) | 44 (0.15 a game) |
| What was left in hand | characters and items (Luisa, Jafar, Benja, Shere Khan, Demona...) | only actions held for a target (Can't Hold It Back Anymore 15, Strength of a Raging Fire 13) |
| Average game length | 25.6 turns | 26.5 turns |

Same win rate (79 games flipped, 39 one way and 40 the other), so this is a behaviour fix, not a strength gain.
It removes play no human would make. The Bo3 that found it: game 1 T20, Demona in hand, 6 ink, 1-18 down; every move
lost next turn, and "end" won the "play to your outs" tie by 0.03 turns of survival.

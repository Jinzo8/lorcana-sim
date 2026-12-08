# Fixes for the 2026-12-08 100-game sim findings

Findings: `../sim100-2026-12-08/FINDINGS.md`. Every test: `h2h_all.py`, 200 games in paired blocks of 4, the
7 current decks (porfiry-v1 left out) with mirrors, seed 1209000. Intervals are 95%, paired by block.

| Problem | Change | Test | Result | Kept? |
|---|---|---|---|---|
| Optimus took 4.5 min on one turn (game 34) | `endgame_budget` 48: at most 48 endgame rollouts per decision (fewer samples, then fewer extra challenges) | budget vs none | 49.0% ± 1.4 (`optimus-endgame-budget-200.txt`) | yes: about even, game 34 went from 277 s to 35 s |
| Optimus never inked past 7 | `ink_big` 1 in `eval_weights.json`: keep inking toward a big card in hand, up to 9 | with vs without | **52.5% ± 2.5** (`optimus-ink-big-200.txt`) | yes |
| 0-strength challenges that do nothing | `sanity.wasted_challenge` also drops a challenge whose attacker has 0 strength and that changes nothing (both AIs) | unit tests only | removes do-nothing moves; shield pops (Lilo - Bundled Up) stay allowed | yes |
| Megatron discarding 7+ cost cards | default discard choice: cheapest card (`choices: "cheap"`) | new vs old | 46.0% ± 4.7 (`megatron-discard-cheap-200.txt`) | no |
| same | default: anything but the most expensive (`choices: "notmax"`) | new vs old | 46.5% ± 5.0 (`megatron-discard-notmax-200.txt`) | no |

The discard defaults lose mostly with Circle of Life (29% with "notmax"): that deck wants Prince Phillip in the
discard for Circle of Life to play for free, so Megatron's search was often right to throw it away. Both stay
available as opt-in options. (In the .txt files the old side is labelled `choices: "nodiscard"`, which is the
plain search.)

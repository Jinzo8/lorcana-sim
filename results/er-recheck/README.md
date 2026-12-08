# Optimus Emerald/Ruby vs Megatron after PR 69 (2026-12-08, main 403e018)

`python tools/er_recheck.py --games 20 --out results/er-recheck` (seed 1240000, 20 games per opposing deck,
first player alternates). The "off" run uses the same 160 deals with `OPT_KW='{"er_plan": false}'` (the plan before PR 69).

| Megatron deck | new plan | plan off |
|---|---|---|
| porfiry | 4/20 | 0/20 |
| porfiry-v1 | 5/20 | 0/20 |
| amber-steel-worlds | 2/20 | 0/20 |
| circle-of-life-worlds | 4/20 | 5/20 |
| detectives-worlds | 2/20 | 2/20 |
| princess-aggro-worlds | 5/20 | 1/20 |
| emerald-ruby-worlds (mirror) | 12/20 | 8/20 |
| emerald-amethyst-red | 5/20 | 3/20 |
| **total** | **39/160 (24.4%)** | **19/160 (11.9%)** |

Paired by deal: the new plan won 31 games the old one lost, and lost 11 the old one won (sign test p ≈ 0.003).

Same 9 deals as the earlier 72-game run (`tools/mvo_logic.py --seed 1210000 --opt-deck emerald-ruby-worlds`):
Optimus now wins 2/9 (was 1/9): wins vs emerald-amethyst-red and in one mirror game.

Lethal audit (hard rules re-run every time an AI ends its turn): 0 missed lethal, 0 missed lethal defense, for
both AIs, in all 320 games.

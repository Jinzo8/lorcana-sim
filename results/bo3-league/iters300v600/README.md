# MCTS 300 vs 600 iterations (2026-12-11)

Seed-paired: KRISTON-M1 and ZACH-M1 (entries-de16fix.json) at iters=300 and iters=600, each against the other 15
entrants, 2 rounds (both seatings), seeds 850000 and 860000 (`b-` files). Same seeds, same opponents; only the
focus bot's iterations differ. `python3 an.py` (paths point at /tmp/it; adjust).

| bot | matches 300 | matches 600 | same-seed games | winner changed | 600 won those | 300 won those |
|---|---|---|---|---|---|---|
| KRISTON-M1 | 48/60 | 52/60 | 146 | 20 | 12 | 8 |
| ZACH-M1 | 38/60 | 37/60 | 139 | 18 | 8 | 10 |

Total: doubling the search changed the winner in 38 of 285 same-seed games and won 20 of them (53%, p = 0.87):
no measurable gain. So spending a speedup on more iterations (or lighter rollouts to afford them) isn't worth it.

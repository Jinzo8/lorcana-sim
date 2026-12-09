# Position bank 2 (2026-12-09)

813 positions from 64 games of today's default AI (human_prior 2, after PR 83/86), every deck pairing.
Teacher: 12 re-dealt hands, one extra turn (same as bank 1). Built with
`python tools/position_bank.py build --games 64 --seed 515000 --out results/bank2/bank.pkl.gz` (~15 min, 4 cores).

| AI | Regret (win-% points per decision) | Picks the teacher's move |
| --- | --- | --- |
| today's default | 0.82 ± 0.19 | 72% |
| greedy | 1.21 ± 0.27 | 67% |
| default with human_prior 0 | 0.63 ± 0.16 | 76% |

Default vs greedy: better by 0.38 ± 0.24 (paired). The teacher scores moves by rollouts only, so it still prefers
human_prior 0 (by 0.19 ± 0.14) even though prior 2 won head-to-head: use it to screen search and evaluation
changes, not changes to the human prior.

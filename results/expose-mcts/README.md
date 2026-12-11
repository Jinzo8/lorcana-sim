# Free-kill quest penalty under MCTS: no gain (2026-12-11)

Hayden asked to turn the free-kill penalty (`expose`, bot/expose.rs) on for all bots. It was on only for the flat
search; MCTS skipped it. Test: the MCTS root's halving score (prior bonus) less `expose` x quest risk, the same
0.01 weight as the flat search. MOOO-M2's bot (`mooo+search:algo=mcts,iters=100,cands=6,depth=3,quest_cand=true`)
vs the same with `-noexpose`, mirror matches on the 8 old-vs-new test decks: 10 Bo3 rounds (seed 890000, deck*.jsonl)
then 30 more (seed 891000, big*.jsonl).

| deck | EXPOSE won-lost |
|---|---|
| Emerald/Steel | 45-57 |
| Amber/Steel | 49-56 |
| Detectives | 43-63 |
| Amethyst/Steel | 51-54 |
| Princess | 51-58 |
| Circle of Life | 60-44 |
| Merida | 56-49 |
| Mickey & Minnie | 47-49 |
| **all** | **402-430 = 48.3% ± 3.4** |

No gain under MCTS (the flat search gained ~12 points, results/feature-ablation). The MCTS change was not kept; MCTS
plays as before. The patch was 6 lines in mcts.rs (`bonus` minus `cfg.expose * quest_risks(seen, acts)[key]`).

# ISMCTS vs Megatron (2026-12-08)

`lorcana/ismcts.py`: Megatron with a search tree over its own turn (single-observer ISMCTS, 250 iterations
per decision, hidden cards re-dealt every iteration). Each line: 288 paired games vs current Megatron
(`h2h_all.py`, every deck pairing of the 8-deck pool, blocks of 4 on one seed, seed 777000).

| ISMCTS leaf (what happens after the tree's last action) | Score vs Megatron |
| --- | --- |
| rest of turn + 4 turns of playouts, value net blend 0.5 (default) | **51.0% ± 4.6** |
| rest of turn + 1 turn of playouts, value net blend 0.5 | 44.4% ± 4.5 |
| rest of turn, then value net only (AlphaZero-style leaf) | 31.9% ± 5.7 |

Reading:
- The tree over the whole turn is now on par with Megatron's flat search, not ahead of it.
- The value net is the weak link: judging positions with it alone (the AlphaZero way) loses badly, and
  every turn of real playout we drop costs strength. It was trained on greedy-AI games, so it doesn't know
  what a position is worth when a searching player plays it.
- Next lever: retrain the value net on ISMCTS/Megatron self-play games (expert iteration), then re-run
  the horizon 1 and horizon 0 rows. If those catch up, the search gets faster and can go deeper.

Raw games: `h1-vs-megatron.jsonl`, `h0-vs-megatron.jsonl`, `h4-vs-megatron.jsonl`; reports in the `.txt` files.

# DEVEN head-to-head (2026-12-11)

DEVEN (`deven` in `lorcana/bots.py`) is Optimus plus the card-text roadmap (PRs 202-209): ability-aware
scoring (W `c_abil` 0.25, `tag_keep` 1.0) and search over effect choices (feats `search_targets`, `may_rollout`;
boost targets left out of the search). Code at main 9915f9a.

Each line: `LORCANA_ENGINE=python python h2h_all.py NEW OLD --games 200` (seed 777000, every deck pairing, both
seats and play orders). Score is NEW's share of games, with the paired 95% interval over 50 blocks of 4.

| NEW | OLD | NEW's score | Games file |
|---|---|---|---|
| DEVEN | Optimus | **47.0% ± 2.7** | optimus.jsonl |
| DEVEN | Megatron | 62.0% ± 5.3 | megatron.jsonl |
| DEVEN | ZACH | 59.5% ± 6.4 | zach.jsonl |
| DEVEN | MOOO | 63.0% ± 6.0 | mooo.jsonl |
| Optimus + ability scoring only (`{"ai":"optimus","w":{"c_abil":0.25,"tag_keep":1.0}}`) | Optimus | **47.0% ± 2.3** | abil_only.jsonl |
| Optimus + effect-choice search only (`{"ai":"optimus","kw":{"feat":["search_targets","may_rollout"]}}`) | Optimus | 49.5% ± 1.7 | search_only.jsonl |

## Reading

- DEVEN is clearly worse than plain Optimus (the interval tops out at 49.7%).
- The loss comes from the ability-aware scoring (step 7): on its own it scores the same 47.0%, at c_abil 0.25
  as well as the earlier 0.5 (46.5% ± 3.4). The effect-choice search (step 8) is neutral against Optimus.
- DEVEN beats Megatron, ZACH and MOOO, but these runs have no same-seed Optimus baseline against those bots,
  so they don't show whether DEVEN does better or worse there than Optimus would.
- Next step: retune or rework the step 7 weights (e.g. a `tune.py` / CMA run over c_abil and tag_keep, or a
  smaller c_abil such as 0.1) before DEVEN can replace Optimus. DEVEN with search only would match Optimus.
- Not run: the replay match check (`tools/human_games.py --replays data/replays`), because the replays are not in
  the repository.

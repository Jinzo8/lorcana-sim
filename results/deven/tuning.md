# Retuning DEVEN's ability scoring (2026-12-11)

Goal: find step-7 weights that let DEVEN beat Optimus. Every run is NEW vs Optimus,
`LORCANA_ENGINE=python python h2h_all.py NEW optimus --games 200` (seed 777000, all deck pairings, both seats and
play orders), paired 95% interval over 50 blocks. All runs have the step-8 search on
(`"kw": {"feat": ["search_targets", "may_rollout"]}`), like DEVEN.

| Weights (`w`) | vs Optimus | Games file |
|---|---|---|
| c_abil 0.25, tag_keep 1.0 (old DEVEN) | 47.0% ± 2.7 | ../optimus.jsonl |
| c_abil 0.25, tag_keep 0 | 47.0% ± 2.7 | tuning/abil25_nokeep.jsonl |
| c_abil 0.1, tag_keep 1.0 | 48.0% ± 2.4 | tuning/abil10.jsonl |
| c_abil 0.05, tag_keep 1.0 | 48.0% ± 2.4 | tuning/abil05.jsonl |
| c_abil 0.25 on the board only (not ink / mulligan / hand choices), tag_keep 1.0 | 47.5% ± 2.5 | tuning/board25.jsonl |
| c_abil 0.25 on own board characters only, tag_keep 1.0 | 47.5% ± 2.5 | tuning/own25.jsonl |
| **c_abil 0, tag_keep 1.0 (new DEVEN)** | **49.5% ± 1.7** | tuning/keep_only.jsonl |

The board-only and own-only rows used two temporary knobs (`c_abil_static`, `c_abil_opp`) that are not kept,
since neither helped.

## Reading

- tag_keep is harmless: it changes 4 of 200 games against search-only Optimus.
- Any c_abil above 0 costs about 2-3 points, even at 0.05 and wherever it is applied. The IR-tag ability value
  (`ABIL_W` in lorcana/ai.py) is the problem, not its size: at 0.05 it is tiny next to lore and stats, yet still
  moves the score the same way. Small shifts in how characters rank seem to change challenge and ink picks for the
  worse.
- No setting found beats Optimus. DEVEN now runs with c_abil 0 and plays Optimus even. Beating Optimus will need
  a better ability signal, for example learning `ABIL_W` from replay outcomes or with tune_cma.py, rather than
  hand-set tag weights.

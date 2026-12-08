# New vs old Optimus and Megatron, 100 games each (2026-12-08)

New = main at 4546fa7 (PRs 38, 42, 39). Old = the same AIs with those changes switched off by their flags,
so both sides play under the same (fixed) rules engine. `h2h_all.py`, seed 912000, games in blocks of 4
(same shuffles, each AI plays each deck on the play and on the draw), deck pairings cycle through all 8 decks.

| Matchup | New AI score | 95% interval (paired) |
|---|---|---|
| New Optimus vs old Optimus | 51.0% | +/- 2.0 |
| New Megatron vs old Megatron | 56.0% | +/- 7.6 |

- Optimus: 24 of 25 blocks were exact splits; the new rules (no 0-lore quests, no wasted challenges,
  lethal_defense) almost never change a game's result.
- Megatron: 7 blocks favoured new, 3 favoured old. Consistent with the earlier 400-game run (54.5% +/- 3.6).

Old Optimus: `{"ai":"optimus","kw":{"lethal_defense":false,"feat":["no_sanity"]}}`
Old Megatron: `{"ai":"megatron","kw":{"ink_cap":null,"quest_lore":false,"hand_w":0,"zero_quest":true,"skip_waste":false,"choices":"raw"}}`
Re-run: `results/new-vs-old/run.sh` (about 13 minutes on 4 cores).

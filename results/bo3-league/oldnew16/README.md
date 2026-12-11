# Current bots vs the original Rust league bots (2026-12-11)

Hayden: a 16-bot tournament, our current best bots against the old ones, 8 proven decks of different archetypes,
each new bot and its old counterpart on the same deck. "Old" = the original league roster from when the Rust league
was first built (commit 63da520, 2026-12-10). Main on Dec 8 had no Rust engine and none of these bots (only the Python
Optimus/Megatron). Everything runs in Rust on today's engine, so rules and card fixes apply to both sides.

Old bots are rebuilt by switching off everything added to the roster bots since then: v5 move model instead of d1
(`-v5`, which also drops the learned mulligan and the CODY/MATT upgrade), no Emerald/Ruby line (`-noerl`), no deep
principles (`-nodeep`), no deck notes (`-notes`), no focus fire (`-nofocus`), no free-kill penalty (`-noexpose`),
rollouts by `mooo-v5`, and the original search settings (flat, 36 sims; ZACH 96 sims, prior 0.02, margin 0,
roll_temp 0.5; STARSCREEN leaf_fund 0.05). Old MATT = value model only (`value` 4, `policy` false), no search, no
turn planner. The value model file is unchanged since then. Small bot-internal changes without a switch could not be removed.

New bots = the top of de16-2/de16-3 (entries-de16fix.json), same settings.

Files: `../entries-oldnew16.json` (seeds 1-8 new, 9-16 old, so round 1 is each new bot vs its own old version),
`de.jsonl`/`de.txt` (bracket, seed 800000), `mirror-<deck>.json/.jsonl/.txt` (10 Bo3 rounds per deck, seed
860000, `mirror.sh`), `report.py` -> `summary.txt`.

## Bracket

1 NEW-MOOO-F2 (Amethyst/Steel), 2 NEW-MOOO-M2 (Amber/Steel), 3 NEW-ZACH-M1 (Detectives), 4 OLD-KRISTON (Emerald/Steel),
5-6 NEW-MATT-M3, NEW-MATT-F4; 7-8 OLD-MOOO (Amethyst/Steel), OLD-ZACH (Detectives). 28 minutes on 4 cores.
New won 6 of 8 round-1 mirrors (lost: KRISTON-M1, STARSCREEN-M2). New-vs-old games 30-17, matches 13-5.

## Mirror series (new vs its own old version, same deck)

| deck | new bot | old bot | matches | games | new win % |
|---|---|---|---|---|---|
| Princess | MATT-F4 | MATT | 10-0 | 20-0 | 100% |
| Circle of Life | MATT-M3 | MATT | 10-0 | 20-1 | 95% |
| Detectives | ZACH-M1 | ZACH | 7-3 | 16-7 | 70% ± 19 |
| Emerald/Steel | KRISTON-M1 | KRISTON | 7-3 | 16-11 | 59% ± 19 |
| Amber/Steel | MOOO-M2 | MOOO | 6-4 | 14-10 | 58% ± 20 |
| Amethyst/Steel | MOOO-F2 | MOOO | 6-4 | 14-12 | 54% ± 19 |
| Amber/Amethyst Merida | STARSCREEN-M2 | STARSCREEN | 5-5 | 14-14 | 50% ± 19 |
| Emerald/Sapphire Mickey & Minnie | ZACH-F1 | ZACH | 5-5 | 12-13 | 48% ± 20 |

All: matches 56-24, games 126-68, new 64.9% ± 6.7. Without the two MATT decks (old MATT had no search): 86-67,
56% ± 8. The MATT gain is search vs no search. Among the search bots, the MCTS 300 bots (ZACH-M1, KRISTON-M1) gained the most,
and the flat-96 ZACH-F1 and MCTS-100 STARSCREEN-M2 show no gain over the originals.

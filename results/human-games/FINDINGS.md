# Human games, first import (2026-12-08)

`python tools/human_games.py` over the 35 overlay logs from 7 Dec 2026 (Hayden's PC). Full output: [report.md](report.md).

**Data.** 35 files are 24 games once files of the same game are merged (page reloads, spectating). 11 are Hayden's
own games, 12 were spectated, 1 is the overlay demo. 12 run from turn 1 or 2 to a result. 8 own games carry every
move exactly (duels.ink's `lastAction`, 281 moves); spectated games don't, so their 161 moves are worked out from
snapshot diffs and are approximate (several moves between two snapshots can be missed).

**Sim check.** The sim made 230 of the exact moves (turn ends are not checked) and compared the change each made
with duels.ink's: 187 match (81%). Ink, quest and move to location match almost always (114 of 118).

| Status | Moves | What it usually means |
| --- | --- | --- |
| ok | 187 | |
| diverged | 33 | Mostly challenges and plays whose ability needs a choice: the next snapshot was taken before duels.ink resolved it, or the sim chose differently. A few look like real gaps: defenders that duels.ink banishes but the sim leaves damaged (Nick Wilde, Francine, Elinor, Merlin's Shop as defenders), and Benja questing for 1 in the sim vs 2 on duels.ink |
| illegal | 5 | The sim refuses a play duels.ink allowed: 4 plays with less ready ink than the printed cost (cost reductions the sim misses, or a move logged out of order) and 1 challenge |
| unknown card | 5 | Cards the sim has no stats for (Rafiki - Mystical Fighter 3-54, card 1-216) |

**Result fields.** The two overlay readers log the winner differently (duels.ink reader: seat 0/1; generic reader
on spectate pages: duels.ink player id 1/2). The importer maps both to seats. One spectated game has two conflicting results.

**Next.** Download replays (own and top players' games) into `data/replays/` and rerun; fix the capture gaps in the
overlay (log every move on spectate pages, one result per game); chase the illegal and banish-gap moves above.

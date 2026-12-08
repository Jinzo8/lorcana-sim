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

## Set 14 replays checked by card id (2026-12-08)

Replays from duels.ink's API name the card in each move but not its instance id, so until now the importer
skipped the sim check on them. The check now finds the card by id (any copy in hand; every copy on the board,
keeping the one whose result matches duels.ink). Moves that name no card, and lobby actions (choose who goes
first, AFK pings), are skipped instead of counted as illegal.

Same 1,015 Set 14 replays (`--queue S14`, 83,181 moves), before and after:

| | Checked | ok | diverged | illegal | unknown card | unmatched |
| --- | --- | --- | --- | --- | --- | --- |
| before | 921 | 0 | 0 | 659 | 0 | 262 |
| after | 53,926 | 45,822 (85%) | 5,705 | 1,406 | 298 | 695 |

By move: ink 99.7% ok, quest 94.8%, challenge 72.5%, play 75.9%, ability 65.8%, boost 73.2%. Still skipped:
turn ends and mulligans (19,893), moves whose choice was still open in the next snapshot (6,705), moves that name
no card (1,710), lobby actions (947).

Where to look next (each a candidate rules or mapping gap):
- Illegal: challenges by Demona - Imperious Spellcaster (143) and Scourge of the Wyvern Clan (59), Roller Bob (38);
  plays of Marie - Caught in the Act (114), Angel - Siren Singer (91), Cinderella - Dream Come True (61),
  Aurora - Holding Court (38), Elinor (34), Don Karnage (33); Hyperia City Express ability (39).
- Diverged: Merlin's Shop and Smithy (419), Rivera Family Photo ability (384), Strength of a Raging Fire (259),
  Strike a Good Match (200), Tod - Clever Fox (190), Hades - Looking for a Deal (147).
- Unmatched: 432 of 695 are challenges on Merlin's Shop and Smithy (14-68), a location the check doesn't find
  as a target.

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

### Second pass: reader fixes (same day)

Most of the remaining mismatches were the replay reader, not card rules:
- **Turns** (Angel - Siren Singer's first-turn discount): turnNumber counts rounds in some replays and single turns
  in others, and the base snapshot's firstPlayer is set before the coin toss. `replay_steps` now counts turns itself.
- **Granted keywords** (Demona - Imperious Spellcaster gives a Gargoyle Rush and Evasive): temporary keywords and
  flags in duels.ink's `appliedEffects` now carry into the sim position (`effects` in the advisor state).
- **Locations** (Merlin's Shop and Smithy): locations were left off the board, and characters' `locationInstanceId`
  was ignored. Both are read now (`at` in the advisor state).
- **Printings** (Marie - Caught in the Act 14-238 is the enchanted 14-187): ids the sim doesn't list are matched to a
  known card by full name.
- **Our deck order**: `deckOrder` is bottom first (a draw removes the last entry); it was read top first.
- **Choices** (Rivera Family Photo's mode, Tod's and Strike a Good Match's discards): the check compares with the
  position after the move's prompts are answered, tries the other answers to the move's first two questions when
  the AI's own answers don't match, and treats cards milled or discarded from a deck or hand the sim had to guess
  as wildcards.

| | Checked | ok | diverged | illegal | unknown card | unmatched |
| --- | --- | --- | --- | --- | --- | --- |
| first pass | 53,926 | 45,822 (85.0%) | 5,705 | 1,406 | 298 | 695 |
| second pass | 60,590 | 56,929 (94.0%) | 2,477 | 1,026 | 11 | 147 |

Demona 2,093 ok (13 illegal left), Angel 1,128 (6), Merlin's Shop 594 (0), Marie 684 (0 unknown), Rivera Family
Photo 1,318 (52 diverged). 1,992 moves match only with an answer the AI wouldn't have picked.

### Third pass: cost discounts and the opponent's side of Hades

- **"Pay N less for the next character this turn"** (Grandmother Willow at the start of the turn, Akood et Emuti,
  Good Dog, Loose Change...) is not in duels.ink's snapshot, only in the log. `replay_steps` now follows it per
  player until a play names it or the turn ends (`discounts` in the advisor state). This was behind most illegal
  plays: Milo Thatch, Cinderella - Dream Come True, Chernabog, Max Goof, Aurora, Elinor, Meilin Lee, Don Karnage.
- **Hades - Looking for a Deal:** the opponent's tuck-or-let-them-draw answer was a fixed rule in the sim. It now goes
  through `Game.decide`, which keeps the rule for every AI but lets the check try the other answer.

| | Checked | ok | diverged | illegal | unknown card | unmatched |
| --- | --- | --- | --- | --- | --- | --- |
| second pass | 60,590 | 56,929 (94.0%) | 2,477 | 1,026 | 11 | 147 |
| third pass | 60,590 | 57,916 (95.6%) | 2,324 | 192 | 11 | 147 |

Plays now: Milo Thatch 278 ok (29 diverged), Cinderella 290 ok (7 illegal), Hades 309 ok (2 diverged).

Where to look next: illegal abilities of Peter Pan's Shadow - Elusive Prankster (30), Retro Evolution Device (17),
Jebidiah Farnsworth (17); diverged Judy Hopps - Day Camp Instructor (143), Circle of Life (97), Cheshire Cat boost (87),
Roller Bob (85), Firefly Swarm (72), Aurora - Delightful Musician (70).

# Human move model v4: the overlay's watched games, and every hidden-hand move (2026-12-09)

Follow-up to [results/human-v3](../human-v3/README.md). Hayden's ask: get the games the auto-watch overlay saved
(`data/live-games/`) into the human model so the bots (CODY, MOOO, MATT, ZACH) learn from them.

## The overlay's games

252 files in `data/live-games/` (Dec 7 14:26 to Dec 9 13:59 UTC, 109 MB), which `tools/human_games.py` merges into
**241 games: 227 spectated, 13 of Hayden's own, 1 unclear**. Formats: S14 Bo1 186, JA Bo1 14, unlabeled 40, S14 Bo3 1.
67 were watched from turn 1 or 2 to the result. **11,982 moves**, 11,658 of them logged exactly by duels.ink (the
rest worked out from snapshot diffs). One game is flagged `exclude_from_training` (turn-3 concede when the old reader
misread the board). Per-game table: `overlay-games-report.md`.

The catch: when spectating, **neither hand is visible**, and the model so far only learned from positions where the
mover's hand is known. As-is only 181 of these positions (Hayden's own games) were usable, next to 154k from the
replays: no measurable effect.

## Rebuilding the hidden hand (`tools/human_policy2.py --partial-hands`)

Every card a player plays, shifts, sings or inks later in the same turn was in their hand at each earlier decision
that turn. `with_partial_hands` gives the mover exactly those cards and leaves out the rest of the hand, so each
position offers the moves we can see were possible plus every board move (quest, challenge, abilities, end turn).
The model can then learn ordering and board decisions from anyone whose moves duels.ink logged.

That covers the spectated games and also **the opponent seat of every replay**, which was never used before (same
hidden hand). Usable positions: 154,496 -> **284,366** (+185k rebuilt-hand positions, 7.3k of them from the overlay).

## Results (same 90/10 split by game id; nothing below was trained on its held-out games)

Two held-out sets: Hayden's account's moves in Set 14 games (full hand, the set v3 was scored on) and every
rebuilt-hand position in held-out games (14,583 positions, other players).

| Model | Hayden's moves top-1 | top-3 | log loss | Other players top-1 | top-3 |
| --- | --- | --- | --- | --- | --- |
| Greedy pick | 49.6% | | | 55.2% | |
| v3 (shipped, `human_policy3.json`) | 60.6% | 90.7% | 1.020 | 66.1% | 92.9% |
| Refit, + Hayden's 181 overlay positions | 61.4% | 91.3% | 1.005 | 66.2% | 92.6% |
| + rebuilt hands, overlay games only | 60.7% | 91.1% | 0.995 | 66.8% | 93.2% |
| **+ rebuilt hands, overlay + replay opponents (`human_policy4.json`)** | **60.5%** | **91.4%** | **0.995** | **70.7%** | **93.9%** |

2,498 positions in the first set, so top-1 differences under ~2 points there are noise. v4 is level with v3 on
Hayden's moves and better on log loss and top-3, and **4.6 points better on other players' moves**. That is the
point: v3 learned from 3 accounts, v4 from everyone those accounts played and everyone the overlay watched.

The overlay's 7.3k positions alone are too few to move the numbers (+0.7 on other players); they matter as the
start of a stream. Every game the overlay watches from now on adds about 30 usable positions.

Logs: `base.log`, `live.log`, `partial_all.log`, `v3-on-same-positions.txt`.

## Bots on v4 (`lorcana/bots.py` now points every bot at `human_policy4.json`)

`python tools/bot_league.py --bots cody,mooo,matt,zach --games 96 --out results/human-v4/league-v4-96.jsonl`
(576 games, `league-v4-96.md`). Compared with round 2 on v3 (`results/bots/league2-96.md`):

| Bot | Win rate v3 -> v4 (no Optimus in v4 run) | Habits off by, v3 -> v4 |
| --- | --- | --- |
| CODY | 31.5% -> 37.8% | 11% -> **7%** |
| MOOO | 43.5% -> 50.3% | 8% -> 12% |
| MATT | 42.4% -> 47.6% | 10% -> 12% |
| ZACH | 57.8% -> 64.2% | 16% -> **10%** |

Win rates aren't comparable across the two runs (v3's included Optimus, which every bot lost to); the order is the
same, ZACH > MOOO > MATT > CODY. Habit gaps move about 5 points between runs, so MOOO/MATT are within noise; CODY and
ZACH got closer to real players. Optimus keeps v3 as its tie-break prior until a strength check says otherwise.

## Redo it with new overlay games

```
python tools/human_games.py --live data/live-games --replays data/replays --out data/human --no-sim   # ~20 min
python tools/human_policy2.py --data data/human --queue '' --hidden 64 --partial-hands \
    --rows data/human/rows4.pkl.gz --out lorcana/data/human_policy4.json                               # ~5 min
```

# Human-like bots: CODY, MOOO, MATT, ZACH (2026-12-09)

Four named bots built on the human move model v3 (`lorcana/humannet.py`, trained on duels.ink players' moves), so
human-style players can play each other. Definitions: `lorcana/bots.py`. Use them anywhere a config goes:
`python h2h_all.py cody zach --games 200`, or the round-robin `python tools/bot_league.py`.

| Bot | How it plays |
| --- | --- |
| CODY | casual: picks each move at random by how often real players make it there (temp 1.0) |
| MOOO | steady: always the move real players make most often there (temp 0) |
| MATT | racer: human model nudged toward questing and playing characters, away from challenges (temp 0.5) |
| ZACH | thinker: Optimus's look-ahead with a strong human tie-break (`human_prior` 4) |

## League: 960 games (96 per pairing, Optimus included as a yardstick)

`python tools/bot_league.py --bots cody,mooo,matt,zach,optimus --games 96 --out results/bots/league-96.jsonl`
(full output: `league-96.md`). Each pairing is ±10 points at 95%, so 49/51 splits are even.

| | CODY | MOOO | MATT | ZACH | OPTIMUS | Overall |
| --- | --- | --- | --- | --- | --- | --- |
| CODY | | 38% | 36% | 14% | 14% | 25.3% |
| MOOO | 62% | | 51% | 23% | 23% | 39.8% |
| MATT | 64% | 49% | | 19% | 21% | 38.0% |
| ZACH | 86% | 77% | 81% | | 50% | 73.7% |
| OPTIMUS | 86% | 77% | 79% | 50% | | 73.2% |

## Realism: habits per turn vs 1,031 real Set 14 games (`lorcana/data/human_style.json`)

| Player | Quest share | Ink left / turn | Characters / turn | Player turns / game | Off by |
| --- | --- | --- | --- | --- | --- |
| Real players | 0.664 | 0.86 | 0.94 | 17.6 | |
| CODY | 0.636 | 0.84 | 1.13 | 16.9 | 8% |
| ZACH | 0.768 | 0.87 | 1.19 | 16.3 | 13% |
| OPTIMUS | 0.767 | 0.88 | 1.19 | 16.3 | 13% |
| MOOO | 0.720 | 0.71 | 1.15 | 16.8 | 13% |
| MATT | 0.832 | 0.71 | 1.11 | 16.0 | 18% |

Quest share = quests / (quests + challenges). "Off by" is the average relative gap over the four columns.

## What this says

- **The skill ladder is clear:** ZACH ≈ Optimus > MOOO ≈ MATT > CODY. The pure human-model bots lose about 4 games in 5
  to search, which fits: they copy typical moves, not the best ones.
- **CODY plays most like a person** by these habits (8% off), even though he is the weakest. Sampling by real
  players' odds brings back their challenges and loose ink, where always taking the top move (MOOO) quests more and
  floats less ink than people do.
- **ZACH is Optimus in practice** (50/50, same habits). The human tie-break only changes near-ties, so it doesn't make
  the search play differently. To make ZACH a distinct "good human", the next step is a smaller search (fewer samples,
  no end-game extension) or sampling among the search's close moves.
- **Every bot plays more characters per turn than real players** (1.1-1.2 vs 0.94). Part of that is deck pool (ours
  vs the whole Set 14 ladder), part may be that people hold cards back. Real games also include concessions, which
  shortens them.
- MATT's lean works (most quests, 0.83) but he is no stronger than MOOO; the bias is a style, not an edge.

## League 2: 504 games, the four bots only (2026-12-09)

`python tools/bot_league.py --games 84 --seed 9000 --out results/bots/league-504.jsonl` (full output: `league-504.md`).
84 games per pairing on fresh seeds, so each pairing is about ±11 points at 95%.

| | CODY | MOOO | MATT | ZACH | Overall |
| --- | --- | --- | --- | --- | --- |
| CODY | | 45% | 40% | 11% | 32.1% |
| MOOO | 55% | | 51% | 19% | 41.7% |
| MATT | 60% | 49% | | 19% | 42.5% |
| ZACH | 89% | 81% | 81% | | 83.7% |

- Same ladder as league 1: ZACH far ahead, MOOO and MATT even (51/49), CODY last.
- Going first won 262 of 504 (52.0%), within noise. No draws, stalls or crashes; games ran 8 to 36 player turns (mean 16.4).
- Realism ranking moved: MOOO 9% off, CODY 13%, MATT 15%, ZACH 22%. CODY floated more ink this time (1.08 vs 0.86 for
  real players), so with ~84 games per bot per opponent the habit gaps of a few points are noise.

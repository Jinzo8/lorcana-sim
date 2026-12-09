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

## Round 2 (same day): ZACH's search shrunk, MATT's quest lean cut, two new decks

Hayden's asks: make ZACH distinct from Optimus, dial MATT's questing down. ZACH is now a small look-ahead
(2 candidates, 1 sample, no end-game or close-call extras) where an uncapped human prior at 8 decides anything the
search sees no clear edge in; MATT's bias went from quest +0.8 / challenge -0.6 to quest +0.25 / challenge -0.15.
Chosen from quick screens: 3 ZACH variants (48 games each vs Optimus and vs MOOO) and 3 MATT variants (96 vs MOOO).

League: 960 games, pool = the 8 DECKS plus `amethyst-steel-ccq` and `amethyst-ruby-glasgow` (PR 123)
(`league2-96.md`, `league2-96.jsonl`).

| | CODY | MOOO | MATT | ZACH | OPTIMUS | Overall |
| --- | --- | --- | --- | --- | --- | --- |
| CODY | | 43% | 35% | 29% | 19% | 31.5% |
| MOOO | 57% | | 51% | 40% | 26% | 43.5% |
| MATT | 65% | 49% | | 33% | 23% | 42.4% |
| ZACH | 71% | 60% | 67% | | 33% | 57.8% |
| OPTIMUS | 81% | 74% | 77% | 67% | | 74.7% |

| Player | Quest share | Ink left / turn | Characters / turn | Player turns / game | Off by |
| --- | --- | --- | --- | --- | --- |
| Real players | 0.664 | 0.86 | 0.94 | 17.6 | |
| MOOO | 0.687 | 0.82 | 1.16 | 17.5 | 8% |
| MATT | 0.707 | 0.78 | 1.16 | 17.1 | 10% |
| CODY | 0.636 | 1.04 | 1.12 | 17.8 | 11% |
| ZACH | 0.750 | 1.07 | 1.18 | 17.5 | 16% |
| OPTIMUS | 0.777 | 0.99 | 1.21 | 16.9 | 16% |

ZACH is now his own player: a clear step below Optimus (33%) and above the pure human-model bots (60-71%).
MATT's quest share fell from 0.83 to 0.71. Habit numbers move a few points between runs with the deck pool
(MOOO 13% -> 8%, CODY 8% -> 11%), so differences under ~5 points are noise. Optimus isn't needed in future league
runs: it was here once as a yardstick for ZACH.

## Tournament

`python tools/bot_tournament.py --seed 1209`: double elimination, best of 3, each bot one random deck for the event
(`tournament-1209.md`). MOOO (Amber/Steel) won from the losers bracket, beating ZACH (CCQ Amethyst/Steel) 2-0 and
2-1 in the grand final and reset. One event is mostly deck and shuffle luck; rerun with other seeds for more.

## League 3: 504 games, the four round-2 bots only (2026-12-09)

`python tools/bot_league.py --games 84 --seed 9000 --out results/bots/league3-504.jsonl` (full output: `league3-504.md`).
The round-2 settings (smaller-search ZACH, milder MATT), no Optimus, 84 games per pairing on a fresh seed (about ±11
points per pairing at 95%).

| | CODY | MOOO | MATT | ZACH | Overall |
| --- | --- | --- | --- | --- | --- |
| CODY | | 45% | 39% | 24% | 36.1% |
| MOOO | 55% | | 45% | 29% | 42.9% |
| MATT | 61% | 55% | | 29% | 48.0% |
| ZACH | 76% | 71% | 71% | | 73.0% |

- Same order as league 2: ZACH well ahead (but now beatable, about 1 game in 4), MATT and MOOO close, CODY last.
- Going first won 277 of 504 (55.0% ± 4.3), a small edge. No draws, stalls or crashes; 8 to 38 player turns, mean 17.0.
- Realism: MOOO 10% off real players' habits, MATT 11%, CODY 14%, ZACH 17%. MATT's milder lean shows: his quest share
  is 0.76, down from 0.83 in league 1.

## Round 3: human model v4 (PR 137), four bots only, all 12 decks

`python tools/bot_league.py --games 192 --decks <DECKS + EXTRA_DECKS>` (`league3-v4-192.md`, `.jsonl`), 1,152 games,
±7 points per pairing. Optimus left out (not comparable with round 2's overall win rates).

| | CODY | MOOO | MATT | ZACH | Overall |
| --- | --- | --- | --- | --- | --- |
| CODY | | 44% | 41% | 27% | 37.2% |
| MOOO | 56% | | 52% | 34% | 47.2% |
| MATT | 59% | 48% | | 39% | 48.8% |
| ZACH | 73% | 66% | 61% | | 66.8% |

| Player | Quest share | Ink left / turn | Characters / turn | Player turns / game | Off by |
| --- | --- | --- | --- | --- | --- |
| Real players | 0.664 | 0.86 | 0.94 | 17.6 | |
| MOOO | 0.690 | 0.92 | 1.06 | 18.7 | 7% |
| MATT | 0.735 | 0.89 | 1.07 | 18.2 | 8% |
| CODY | 0.687 | 1.00 | 1.07 | 18.5 | 9% |
| ZACH | 0.757 | 0.93 | 1.12 | 18.0 | 11% |

With v4 every bot is closer to real players (7-11% off, was 8-16%); characters per turn fell from ~1.16 to ~1.07.

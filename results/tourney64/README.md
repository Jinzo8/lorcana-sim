# 64-bot double-elimination bracket (seed 64)

`league_season --entries entries.json --seed 64 --legs 0 --playoff 64 --best-of 3 --double --out run`
(126 series, 325 games, ~45 min on 4 cores). Bracket page: `bracket.html` (`tools/bracket_html.py entries.json run
bracket.html "64-bot bracket"`); raw results `run/standings.md`, `run/games.jsonl`.

**Champion: SEGHER-SONG** (`segher+search+cfg:song_keep=2`, Circle of Life), unbeaten 7-0 in series (14-6 in games).
It beat STARSCREEN-PLAN (Amber/Amethyst) 2-1 in the winners semifinal and again 2-1 in the grand final. 3rd MOOO-PLAN
(Amethyst/Ruby), 4th MOOO-QUEST (Amber/Amethyst).

## Roster (Hayden's spec)

- 8 bot families x 7 versions (STARSCREEN, KRISTON, DEVEN, ZACH, MOOO, CODY, MATT, HUMAN) + 8 SEGHERs = 64, all
  with search. Each version adds one tool that is off by default for that bot (never one it already has on):
  QUEST `quest_cand=true`, TIE `leaf_tie=0.05`, CARDS `leaf_cards=0.1`, LINES `lines=true`, SONG `+cfg:song_keep=2`,
  HANDINK `+cfg:hand_ink=16,hand_mull=0.05`, INKSEARCH `ink_search=true`, FUND `leaf_fund=0.05`, PUNISH
  `leaf_expose=0.1`, PLAN `plan=race/stabilize/develop`, INFER `infer=true`.
- Decks: the 9 proven decks x 7 pilots; the 64th entry is SEGHER on Emerald/Ruby Sky. SEGHERs play only control:
  Circle of Life x4, Emerald/Amethyst x3, E/R Sky x1. Each other family pilots 7 different decks.
- Draw: entries shuffled with random.Random(64); the higher draw number goes first in game 1.

## Aggregates (game win rate over all series played)

- Bots: MOOO 55%, KRISTON 54%, STARSCREEN 51%, SEGHER 50%, MATT/DEVEN/HUMAN 49%, CODY 48%, ZACH 41%.
- Decks: Amber/Amethyst 61%, Amethyst/Ruby 56%, Princess 51%, Amber/Steel 49%, Circle of Life 48%, Amethyst/Steel
  48%, Emerald/Steel 46%, Detectives 41%, Emerald/Amethyst 38%.
- Tools: PLAN 58% (3 of the top 10 entries), INKSEARCH 54%, HANDINK 53%, QUEST 52%, SONG 50% ... TIE 39%.
- Control (Circle, E/A, Sky) v the rest: 46-60 in games (43%). Going first won 60%.

Caveat: one run of best-of-three series is mostly deck and luck; a bot or tool with 6-10 series is a small sample.

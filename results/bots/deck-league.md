# Style-matched deck league: 500 games (2026-12-09)

Same four bots as `README.md` here, but each always plays one deck picked to fit its style
(`python tools/deck_league.py --games 500 --out results/bots/deck-league-500.jsonl`, seed 9100; raw report:
`deck-league-500.md`). Games come in pairs on one seed, each bot going first once; 82 to 84 games per pairing,
so each pairing is about ±11 points at 95%.

| Bot | Style | Deck | Why |
| --- | --- | --- | --- |
| CODY | casual, makes real players' slips | amber-steel-worlds | cheapest, most linear deck (avg cost 2.5, 56 characters, no removal to aim) |
| MOOO | steady, always the most common move | porfiry | fair Amber/Sapphire midrange where the typical play is usually right |
| MATT | racer, quests over challenges | princess-aggro-worlds | 60 characters, no actions: go wide and quest |
| ZACH | thinker, look-ahead | circle-of-life-worlds | Worlds #1 combo/control, most decisions (19 non-characters, 14 removal) |

## Standings

| Bot | Deck | Win rate | Last league (random decks) |
| --- | --- | --- | --- |
| ZACH | Circle of Life | 68.1% | 73.7% |
| MATT | Princess Aggro | 64.0% | 38.0% |
| CODY | Amber/Steel | 46.4% | 25.3% |
| MOOO | Porfiry | 21.6% | 39.8% |

## Head to head (row bot's win rate)

| | CODY | MOOO | MATT | ZACH |
| --- | --- | --- | --- | --- |
| CODY | | 76% | 36% | 27% |
| MOOO | 24% | | 17% | 24% |
| MATT | 64% | 83% | | 44% |
| ZACH | 73% | 76% | 56% | |

## Findings

- **Decks reshuffled the middle of the ladder.** MATT on Princess Aggro jumps from 38% to 64% and plays ZACH close
  (44%, was 19%). Racing with a deck built to race works; the bias alone did nothing last league.
- **MOOO on Porfiry collapses to 21.6%**, last in every pairing. Porfiry's slower midrange plan loses the lore race
  to both aggro decks, and MOOO's always-the-common-move play doesn't find the swings it needs. This is deck and bot
  together; the data can't split them.
- **CODY's sloppy play is forgiven by Amber/Steel**: 46% overall and 76% vs MOOO.
- **ZACH is still on top but the gap shrank**, and on Circle of Life his habits match real players almost exactly
  (2% off, best ever; 13% last league).
- **Going first is huge here: 62% of games went to the first player** (311/500). MATT wins 79% first, 49% second.
- Aggro mirrors are fast: CODY vs MATT games average 10.9 player turns vs 17.6 in real games.

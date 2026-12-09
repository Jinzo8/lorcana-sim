# Skill round for CODY, MOOO and MATT (2026-12-09)

Goal (Hayden): bring MOOO, MATT and CODY closer to ZACH while they keep playing like people, fix the missed lethals
the seed-60000 audit found, and make them challenge more like real players.

## What changed (lorcana/ai.py HumanPolicy, lorcana/bots.py)

Three opt-in knobs on the human move model, the same for all three bots:

- **guard**: the hard rules Optimus and Megatron already use (lorcana/hardrules.py): quest for the win when the
  ready characters reach 20, and keep a lethal opponent below 20 with the cheapest challenges or removal. The audit
  league had them sitting on 19 lore with a winning quest up in 28 games.
- **gain 0.3**: 0.3 x the move's one-step board gain is added to log P_human. Between moves people pick about
  equally often, the one that looks better wins. Not a search.
- **trade 2.0**: challenges read the way players count damage: +2 for "banish it and survive", -4 for "lose my
  character and leave theirs alive".
- **challenge lean** (CODY +2, MOOO +1, MATT +0.5, MATT still the questing racer): the bots quested much more than
  real players.

Personalities are kept: CODY still samples moves at temperature 1 (his slips), MOOO still takes the top move,
MATT keeps his quest/play lean at temperature 0.5. Also: lethal_defense_challenge (Optimus' older lethal defense)
is memoised; on a wide board it took minutes per call.

## Deck vs bot (why MOOO was last with Porfiry)

Same bot on both sides, 200 games per deck pair (old MOOO): Porfiry lost 15-85 to Amber/Steel and Princess Aggro and
went 50-50 with Circle of Life. Same deck on both sides (old bots, 100 games per mirror): MOOO was about even with
MATT and beat CODY 54-67%. So MOOO's 22.8% in the style-matched leagues was mostly the deck; CODY was the weakest
player.

## League (tools/bot_league.py, 504 games, mixed deck pool, seed 71000, same deals both runs)

| Bot | Current main | This branch | vs ZACH before | vs ZACH after |
| --- | --- | --- | --- | --- |
| ZACH | 71.0% | 59.1% | | |
| MOOO | 50.4% | 51.2% | 35% | 48% |
| MATT | 43.3% | 46.4% | 31% | 37% |
| CODY | 35.3% | 43.3% | 21% | 38% |

The gap to ZACH shrank from 21 / 28 / 36 points to 8 / 13 / 16. ZACH is unchanged; he drops because the
others got better. Reports: [skill-round-league.md](skill-round-league.md), baseline
[skill-round-baseline.md](skill-round-baseline.md).

## Human-likeness

| Bot | Quest share before -> after (people 0.664) | "Off by" before -> after |
| --- | --- | --- |
| CODY | 0.704 -> 0.654 | 11% -> 10% |
| MOOO | 0.726 -> 0.691 | 9% -> 12% |
| MATT | 0.755 -> 0.708 | 12% -> 11% |
| ZACH | 0.769 -> 0.700 | 13% -> 10% |

Quest share moved toward real players for every bot. MOOO's "off by" rose mainly through ink left per turn
(0.86 -> 0.98). Second yardstick, move agreement: how often the bot plays the human model's top move (real players
do ~59%, the v3 model's held-out top-1). Fast screens: CODY ~0.58-0.60 (unchanged, right on people), MOOO
1.00 -> ~0.71, MATT ~0.73 -> ~0.65. The bots still disagree with the model mostly where the board gain or a clean
trade is clearly better.

## Screens (lab runs, not committed)

MOOO on Porfiry vs MATT/CODY/MOOO, 600 games per setting: old 31.8%, guard 39.8%, + gain 0.03 / 0.1 / 0.3 / 1 / 3:
45.3 / 51.8 / 56.2 / 60.2 / 65.5%, agreement 0.79 / 0.68 / 0.58 / 0.53 at 0.1-3. gain 0.3 was the compromise.
Challenge lean and trade raised CODY's challenges per turn 0.28 -> 0.38 at no cost in wins. floor (cut the rarest
moves from CODY's sampling) made no difference and is left off.

ZACH: his mulligan (~3 cards back) matches people (3-4). Wider search screens were too slow to finish here; next
step if ZACH should stay well ahead.

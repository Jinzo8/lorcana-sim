# Megatron vs Optimus, Amber/Steel vs Detectives, 3,000 games (2026-12-07)

`python tools/mega_vs_opt.py --games 3000 --chains 4 --out results/mega-vs-opt-3000/games.jsonl`
Report: `python tools/mega_vs_opt_report.py results/mega-vs-opt-3000` (saved as `report.txt`).
Rule audit: `tar xf logs.tar && python tools/log_audit.py logs`.

Rules (Hayden): the two AIs swap decks every game, the loser of the previous game goes first, Megatron goes
first in game 1 (on Amber/Steel). Default settings for both AIs (Optimus = LookaheadPolicy, Megatron =
MCTSPolicy, both `mull: "duels-hand"`). Because each game depends on the one before, the run is 4 chains of 750
games (one per core), each following the rules from its own game 1. Seeds 20261208 + chain * 100000 + game.
Games replay exactly from their seed (checked on chain 1 game 246).

## Results

| | Result (95% interval) |
| --- | --- |
| Megatron overall | **47.7%** (45.9 to 49.5), Optimus 52.3% |
| Amber/Steel beats Detectives, on the play | 87.3% (n = 2,503) |
| Amber/Steel beats Detectives, on the draw | 63.6% (n = 497) |
| First player wins | 78.9% |
| Draws / deck-outs | 0 / 0 |

Same deck, same play order, AI swapped (this is the fair AI comparison):

| Spot | Megatron wins | Optimus wins | Gap |
| --- | --- | --- | --- |
| Amber/Steel on the play | 84.5% (n = 1,287) | 90.3% (n = 1,216) | Optimus +5.8 |
| Amber/Steel on the draw | 60.1% (n = 213) | 66.2% (n = 284) | Optimus +6.1 |

Optimus is about 6 points stronger in every spot. The four chains agree (Megatron 47.1 to 48.4%).

## Findings

1. **The 79% first-player win rate is mostly the deck, not a bug.** Amber/Steel wins about 80% of games, so
   the loser is usually the Detectives player, who then takes Amber/Steel (decks swap) and goes first. Amber/Steel
   was on the play in 83% of games. Within a deck the play/draw gap is about 24 points for both decks.
   duels.ink's real games show Amber/Steel 66% on the play vs 45% on the draw (+21, close to ours) and Detectives
   57% vs 48% (+10, much smaller than ours).
2. **Amber/Steel vs Detectives is lopsided for these AIs**: about 75% for Amber/Steel averaged over play and draw.
   The earlier 200-game run (Optimus on Detectives always on the play: 43.5%) fits: here Optimus on Detectives
   on the play won 39.9% (n = 213). Detectives is the harder deck to pilot (search,
   shift and removal timing), so part of this is likely the AIs, not the deck.
3. **Megatron mulligans harder on Amber/Steel**: 3.33 cards bottomed on average (18.5% of games bottom 5+), vs
   Optimus 2.77 (10%). On Detectives they are about equal (3.2). Hands that bottomed 0 to 1 cards won 59 to 67%,
   2+ cards about 49% (partly because good hands get kept).
4. **Megatron skips inking more on Amber/Steel** (1.16 of turns 1 to 6 vs Optimus 0.60). On Detectives both skip
   about 0.58. Amber/Steel has 11 uninkable cards and a cheap curve, so some skips are right; worth a look as a
   Megatron tuning target.
5. **No rules bugs found.** Engine turn flow, challenges, Bodyguard, shift dryness, ink drops (they persist
   until spent, per CR 2.3.0) and the card code for both decks were reviewed. The new `tools/log_audit.py` checks
   every log for characters acting the turn they were played (shift keeps the base's dryness), more than one ink
   per turn, and lore that doesn't add up: 0 real issues in 3,000 games. Its one flag (chain 1 game 246) is the
   log not saying which of two same-named characters was shifted onto; replaying the game showed the move was legal.

## Files

- `games.chain0-3.jsonl`: one line per game (seed, first, winner, decks, turns, lore, ink, mulligans, openers,
  plays by turn, lore by card, seconds).
- `logs.tar`: all 3,000 game logs (`c{chain}g{game}.log.gz`).
- `report.txt`: full report, including card-played win rates per AI and deck.

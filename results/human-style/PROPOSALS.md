# More ways to make the AI play like people (2026-12-09)

Survey of lorcana-sim main @ 45a9404 (after PR 120) plus the 32 logged Megatron vs Optimus games in
`mvo-sim-2026-12-09/`. Nothing was built.

## What already imitates people
- Main-phase moves: human move net v3 (`lorcana/humannet.py`, `lorcana/data/human_policy3.json`), 5,990 of Hayden's
  duels.ink replays. It picks the human's move 61% of the time alone; as Optimus's prior, 57%.
- Which card to ink: `human_ink` (57% same card as the human).
- Opponent style in rollouts (P12 `human_style.json`), `HumanGreedy` rollouts, `human_k` (both opt-in, about +1 pt).
- Mulligan: duels.ink keep rates exist (`duels_openers.json`, `duels_panel.json`) but only as `mull="blend"` at
  weight 0.01, off by default.

## Not covered by any human data
| Decision | How it is made today |
| --- | --- |
| Mulligan | Learned win model (`mull="model"`) + playouts (Megatron) |
| Whether to ink this turn | Rules (`ink_stop`: soft cap 5, cap 7, `ink_big`) |
| Effect choices (targets, discards, shuffles, modes) | 33 hand-written `kind ==` branches in `ai.py` `_choose`, separate ones in `mcts.py` |
| Megatron's move choice | Playouts only; no human prior (the `prior_file` hook is there) |
| Order of moves within a turn | Search; 15% of the model's "misses" are the human's move made later in the turn |
| Holding cards with ink up | Hard rule forbids ending a turn with 2+ ink and a playable card |

## Measured gaps from the 32 sim games
| | Megatron | Optimus | People (duels.ink, same decks) |
| --- | --- | --- | --- |
| Cards put back per opening hand | 2.8 | 2.9 | 2.9 (Amber/Steel) to 4.2 (Circle of Life) |
| Amber/Steel | 2.6 | 2.1 | 2.9 |
| Detectives | 2.3 | 2.5 | 3.9 |
| Circle of Life | 3.4 | 4.3 (twice all 7) | 4.2 |
| Turns with an ink | 78% | 66% | not measured yet (needs data/human on Hayden's PC) |
| When a turn has both a quest and a play: quest first | 26% | 20% | not measured yet |

People's put-back count is the share of opener cards tossed x 7 from `duels_openers.json` (approximate). The
mulligan doc already shows the learned model keeps the wrong cards by human standards (Don Karnage kept 99% vs
people 16%, Angel - Siren Singer 9% vs 73%).

## Proposals, ranked by value for effort
1. **Human-likeness scorecard** (small). One script that prints the same style stats for AI games and for
   `data/human`: put-backs per hand, ink rate by turn, quest/challenge/play mix, move order, unspent ink, cards in
   hand at end of turn, turn of first challenge. Every proposal below gets measured on it. Needs the human data,
   which is on Hayden's PC.
2. **Human mulligans** (small). A `mull="human"` mode built from duels.ink keep rates per card (play vs draw),
   with the learned model only breaking near-ties; never mulligan 7 unless people would. Score: keep agreement
   with people, then a strength check (the earlier 0.03 blend lost 48.2%, so expect a small cost).
3. **Human prior for Megatron** (small). Plug `human_policy3_nogain.json` into Megatron's existing root prior
   hook, and measure agreement with `tools/ai_agreement.py`. Megatron currently has no human input at all.
4. **Learn when to ink, not just what** (small to medium). Fit ink/skip from the replays (turn, ink, hand size,
   costs in hand) and replace or blend the `ink_stop` thresholds.
5. **Human choice model for effect prompts** (medium). The replays carry the human's answers to prompts (the
   importer already compares them). Start by scoring the AI's answer vs the human's per prompt kind, then fit a
   small per-kind ranker for the kinds that disagree most. This is also where the last review's bugs were
   (Chernabog, Taran, Retro Evolution Device).
6. **Human guardrail on the search** (small to test). Optimus agrees with people 57%, the net alone 61%. Let the
   search leave the net's top 3 only when it's clearly better (`human_floor` exists, untested). Measure agreement
   and strength.
7. **Turn-plan agreement and an order prior** (medium). Score whole turns as sets of moves, then add a small
   prior for the human's order (e.g. quest before or after playing) where the search is indifferent.
8. **Allow human-style holding** (medium, lower value). People sometimes pass with ink up to hold an answer.
   Only worth it if the scorecard shows people do this often; the hard rule stops it today.
9. **Games from more players** (large, Hayden's time). All replays are from 3 accounts, so "strong play" can't be
   learned from ratings (results/human-strong). Spectated top-ladder games through the overlay would fix that.

Suggested first batch: 1, 2 and 3 (one session, no new data needed beyond the PC folder for 1).

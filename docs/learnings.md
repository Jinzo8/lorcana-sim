# What we've learned so far (2026-12-07)

Goal now: build the best Lorcana AI player, tested across all decks and matchups.

## About the decks and the format (600 best-of-3 matches, `results/bo3/FINDINGS.md`)
- Amber/Steel (Worlds #6) is the strongest deck in the sim: 72% of matches, favored against everything.
  Porfiry 53%, Lilo & Stitch 52%, Porfiry v1 47%, Detectives (Worlds #4) 43%, Circle of Life 31%
  (the AI under-plays Circle of Life's combo, so that number is a floor).
- Best-of-3 widens edges: a 30% game matchup becomes 17% of matches.
- Game 3 happens in 51% of matches; the game 1 winner takes the match 78% of the time.
- Going first is worth +4 pts overall, but it depends on the deck: race decks gain a lot
  (Amber/Steel +22, Lilo & Stitch +16), grind decks barely care (Porfiry +3, Circle of Life +1).

## About the AI
- How it plays: it tries each move, plays out the rest of its turn and the opponent's reply on
  4 guessed hands, and scores the result with a hand-written formula (lore, a turns-to-20 race
  clock, board value, cards in hand, ink).
- Tuning that formula's weights doesn't help: about 14 A/B tests never moved results past noise.
- Broad play upgrades do matter: the round 1 upgrade (`feat: "all"`) moved Porfiry vs Amber/Steel
  from 25-27% to 43% of games.
- What it lacks compared with a strong human: planning more than one turn ahead, reading the
  opponent's hand from what they didn't play, adjusting mulligans and plans to the matchup,
  judging trades by what a card does in this matchup, and remembering earlier games in a match.

## Skill test, round 1 (`skills.py`, `results/skills/`; stopped at 596 of 2,000 games by a cloud restart)
Each deck got the skill and played every other deck (which kept the normal AI), on the same shuffles
as a no-skill baseline. About 120 paired games per skill:

| Skill | Win points vs baseline (95%) | Cost per game |
| --- | --- | --- |
| Think harder (10 candidate moves, 10 guessed hands instead of 6 and 4) | +5.0 ± 8.1 | 1.7× slower |
| Two turns ahead (also play out our next turn and their reply) | +2.5 ± 9.5 | 1.9× slower |
| Matchup-aware mulligan (vs fast decks ship 5+ costs and dig for a cheap blocker; vs slow decks keep a 2nd big card) | +2.5 ± 4.9 | same |
| Hand reading (keep cards we saw return to hand; prefer guesses that explain unspent ink) | +1.7 ± 8.1 | same |

- None is a proven gain yet; all lean positive. Effects are a few points, so each needs roughly
  1,000+ paired games to confirm. Paired shuffles help less than hoped, because games split apart
  after the first different decision.
- Two-turn lookahead looked bad for Amber/Steel and Circle of Life (-21, -17) and good for
  Lilo & Stitch and Detectives (+21, +22), but that's about 24 games per deck, so it may be noise.

## What this suggests for building a better AI
1. The biggest lever is probably the scoring formula itself (the AI's sense of who's winning), not
   search depth: deeper search with a rough formula only goes so far. We now have thousands of logged
   games; a win-probability model fitted to them could replace the hand-written formula.
2. Then re-test deeper search and thinking harder on top of it.
3. Keep matchup-aware mulligans and hand reading: cheap, and they lean positive.
4. Run skill tests as long head-to-head runs (1,000+ games per skill); short runs can't see 2-5 point effects.

## Learned position scoring (2026-12-07)
- `train_eval.py` logged 636k end-of-turn positions from 20,000 fast (greedy) games across all decks and fitted a
  logistic win-probability model (`lorcana/learned.py`, weights in `lorcana/learned_weights.json`).
  On held-out games it calls the eventual winner 75.9% of the time vs 71.5% for the hand-written formula
  (93% vs 86% late in games). Biggest factors: lore on board, whose turn it is, lore, the race-clock gap.
- Plugged into the AI with `w={"learned": 1}`. A/B, 200 paired games across all 5 decks vs every other deck:
  **+9.5 ± 7.2 win points** over the current formula, positive for every deck (Porfiry +5, Amber/Steel +15,
  Lilo & Stitch +8, Circle of Life +2, Detectives +18). First AI change to clear noise. About 1.4× slower per game.
- Next: refit on positions from look-ahead games (and from the new AI itself), then retest deeper lookahead on top.

## Sim-and-improve loop (2026-12-07, results/loop/LOG.md)
- Blending the learned model into the formula at 0.5 gained +5 points; replacing the formula with it (1.0 or alone)
  or blending at 0.3 lost. Use the learned model as one more opinion, not the only one.
- Retraining the learned model on the AI's own games predicted better (log loss 0.461 -> 0.450) but played worse.
- Search-budget tweaks (more samples, earlier endgame, more endgame samples, ink by simulation) are all within noise.
- Final AI vs round 0 on fresh deals: 57.0% +/- 3.1 over 400 paired games.

## Deep macro study: 1,000 Bo3 matches, Megatron vs Optimus (2026-12-08, `results/deep-bo3/FINDINGS.md`)
- Megatron (value net on) now beats Optimus: 52.9% ± 3.1 of matches. With loser-goes-first, going first is worth ~0 (51.0%).
- Win now beats win later: Optimus skipped on-board lethal in 23% of such turns (every winning line scored 1e6, ties broken
  toward challenges); now fixed on main for both AIs by `lorcana/hardrules.py` lethal rule. Search should discount wins by the turns they take.
- Lore tempo: first to 5 lore wins 68%, to 10 wins 79%. Optimus quests with only ~55% of its available lore and is
  slower to bank lore; Megatron loses more questers (30% vs 19%) but still wins more. Optimus over-prices exposing a quester.
- Board lore beats banked lore early (61%). Resource values in lore (fit on outcomes): early a character ~6, ink ~5;
  mid-game a card in hand ~1.8, ink ~1.4. Optimus's weights price a card at ~0.27 lore: test a higher hand weight vs Megatron.
- Ink to 5 by turn 5 (+2 ink lead: 62-75% wins), then stop: past ~7 ink each ink trades a ~2-lore card for <1 lore.
  Megatron keeps inking (7.5/game, 23% of inks are 2+-lore characters).
- Both AIs challenge least when the race clocks are even, which is where a removal flips the race.

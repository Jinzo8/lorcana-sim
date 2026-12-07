# Opponent prediction: results (2026-12-07)

## Built (lorcana/opponent.py, hooked into LookaheadPolicy; off unless the feature is named)
- `infer_deck` (decklist tracking): the AI no longer peeks at the opponent's real cards. It keeps a
  posterior over the known decks (decks.DECKS) from cards it has seen (play, discard, under shifted
  characters, cards seen going back to hand; inkwell is face down) and refills the opponent's hidden
  hand + deck from that list minus seen cards. Identifies the deck from about 2-5 seen cards.
- `play_around` (ink and cost reads): from the opponent's next-turn ink (inkwell + 1) and singers on
  board, lists the interaction cards they could cast next turn and the exact odds they hold one
  (hand + next draw). Look-ahead splits guessed hands half "they have an answer" / half "they don't",
  weighted by those odds.
- Merged the look-ahead speed-up branch (claude/project-thread-atzq2v): about 1.4x faster here.
  Fixed its fast state copy dropping `known`/`unspent`.

## Test: 298 paired games (skills.py --learned --games 5 --seed 11), all 5 decks vs every other deck,
both sides on the learned eval; summary in round2-summary.txt (analyze_predict.py)
| Arm | Win % (arm) | Win % (baseline, same shuffles) | Diff (95%) |
| --- | --- | --- | --- |
| play_around (ink reads, peeking at deck) | 42.4 | 54.5 | -12.1 +- 7.6 |
| predict_both (ink reads + deck inference) | 51.5 | 54.5 | -3.0 +- 7.7 |
Per deck, play_around: Amber/Steel -30, Porfiry -16, Lilo & Stitch -15, Circle -5, Detectives +5.

## What it means
- Ink reads as built hurt. A check on fixed positions (60 rollouts per move) shows the split estimate
  matches plain sampling, so the logic is right; the loss is most likely noise: with 4 guessed hands
  each half gets only 2, which makes move scores noisier when the odds are far from 50/50.
  The answer cards in these decks also barely change outcomes (hands with and without one scored
  only a few points apart), so there is little to gain from playing around them.
- Deck inference costs nothing measurable: predict_both is ~9 pts better than play_around alone
  (same ink reads), within noise of zero vs baseline. It makes the AI honest (no peeking), which matters
  for the duels.ink advisor, where the real deck isn't known.
- Neither feature is on by default. Recommendation: keep infer_deck for the advisor; drop play_around
  or retry it with odds-proportional hand counts and 6+ guessed hands.

## Decision (Hayden, 2026-12-07)
Keep decklist tracking, on by default (feat "peek_deck" restores the old peeking). Ink reads (`play_around`) removed from the code;
its test data stays in round1/round2.jsonl for reference.

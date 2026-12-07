# Opponent prediction: status (paused 2026-12-07)

## Built (lorcana/opponent.py, hooked into LookaheadPolicy; off unless the feature is named)
- `infer_deck` (decklist tracking): the AI no longer peeks at the opponent's real cards. It keeps a
  posterior over the known decks (decks.DECKS) from cards it has seen (play, discard, under shifted
  characters, cards seen going back to hand; inkwell is face down) and refills the opponent's hidden
  hand + deck from that list minus seen cards. Identifies the deck from about 2-5 seen cards.
- `play_around` (ink and cost reads): from the opponent's next-turn ink (inkwell + 1) and singers on
  board, lists the interaction cards they could cast next turn and the exact odds they hold one
  (hand + next draw). Look-ahead splits guessed hands half "they have an answer" / half "they don't",
  weighted by those odds. Fires on almost every decision; odds seen 16-88%.
- skills.py: arms play_around, infer_deck, predict_both; `--learned` puts both sides on the learned eval.

## Test (stopped by request at 62 of 600 games, ~21 per arm, far too few to read)
`skills.py --learned --decks all --games 10 --arms baseline,play_around,predict_both --seed 11`
Win rate of the deck with the arm: baseline 61.9% (21), play_around 42.9% (21), predict_both 55.0% (20).
Noise at this size is about +-21 pts, so nothing is shown yet.

## Next
- Speed: these games run about 5/min on 4 cores (learned eval), so 600 games is ~2 h.
  Consider merging the speed-up branch claude/project-thread-atzq2v first.
- Resume the run (same command, maybe --games 5 for 300 games) and check whether play_around's early dip is real.
  If it is, likely cause: half the guessed hands always hold an answer, so with samples=4 each stratum
  is only 2 hands; try samples=6, or only stratify when q is between 0.2 and 0.8.

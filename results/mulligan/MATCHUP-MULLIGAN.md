# Matchup mulligans + Bo3 deck memory (2026-12-07)

- Opening-hand models (lorcana/mulligan.py, weights in lorcana/mulligan_weights.json, fitted in thread 6l9g55 on
  4,496 keep-7 games; per-card keep values in keep-values.md): one general model per deck, plus one per matchup.
- `mull="model"` (now the look-ahead default): game 1 uses the general model (opponent unknown);
  once earlier games of a Bo3 identify the opponent's deck (posterior >= 0.9, lorcana/opponent.update_prior,
  carried by match.py / mull_test.py), it switches to that matchup's model. It never looks at the real deck.
- Detectives (Worlds #4) has no model yet (no keep-7 data); it falls back to the checklist mulligan.

## Test (mull_test.py, 48 Bo3 matches, 117 games, learned eval, both sides remember the opponent's deck)
Matchup mulligan vs checklist mulligan: 54.2% of matches (+-14), 54.7% of games (+-9);
game 1 56.2% (n=48), games 2-3 53.6% (n=69). Small run: consistent with the earlier 800-game test
(+6.6 +- 3.5 pts, h2h-model-vs-checklist-800.txt) but not proof on its own.

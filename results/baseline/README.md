# Lorcana value net: handoff (provisional baseline, 2026-12-09)

**Status:** provisional. This is the best value net so far, but AlphaZero run 2 is still training. If a later generation passes its gate (at least 52% over 400 games), it will replace this one at the same path, and that will be announced.

## What it is
- File: `results/baseline/value.json` in this repo (a copy of the run 2 starting net, `human-nets/value-all.json`).
- A card-level value net, trained on 5,990 duels.ink games (157,600 positions, 16,144 held out).
- Output: the chance that player `p` wins from game state `g`, between 0 and 1.
- Accuracy on held-out human positions: 66.6% picks the winner, with log loss 0.602. The older 52-feature logistic model scores 62.6% and 0.907 on the same positions.
- It is "run 2 generation 0": the net the self-play loop started from. Generation 1 fine-tuned it to 76.4% on self-play positions, but it didn't win more games (51.5%), so it wasn't kept.

## Inputs (lorcana/encode.py)
- Dense: 24 numbers. These are the 19 features from `lorcana/learned.py`, plus turn, lore clock for each side, own deck size and the opponent's hand size. They are standardised using the mean and std stored in the file.
- Sparse: a bag of (zone, card id) pairs over own hand, own play, opponent play and opponent discard. The opponent's hand is hidden, so only its size is used.
- Model: one tanh hidden layer, plus a linear path on the dense features, into one logit. The JSON stores its own card vocabulary, so new decks don't scramble it, and unknown cards map to index 0.

## Load and score (plain numpy, no deep-learning package)
```python
from lorcana import nets
net = nets.load("results/baseline/value.json")      # cached by path
z = net.logit(g, p)                                   # g: lorcana.engine.Game, p: 0 or 1
win = nets.sigmoid(z)                                 # P(player p wins)
```
To use it inside the tree-search AI (ISMCTS), as the baseline opponent for testing an improvement:
```
python h2h_all.py --games 400 '<candidate config>' '{"ai":"ismcts","kw":{"value":"results/baseline/value.json","prior":"results/az-run1/gen_4-policy.json","horizon":4,"iters":250,"cpuct":1.0}}'
```
ISMCTS options must go under "kw". A candidate counts as better at 52% or more over 400 paired games.

## Caveats
- It was trained on one strong player's games, mostly from the replay owner's side, so the replay owner's own decks are over-represented.
- Hand-level and matchup numbers are calibrated against human results only loosely. The sim's matchups run 3.5 times too lopsided (see results/handodds).
- Don't use the human-trained *policy* net as a move prior. It cost about 16 points in testing. Use `results/az-run1/gen_4-policy.json`.

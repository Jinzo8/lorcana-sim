# Opponent hand guesser (rust/src/guess)

Question: the look-ahead search redeals the opponent's hidden hand uniformly from their unseen cards. Would it
play better if it guessed their likely hand from what they did, the way a player does?

## What it is

For each card the opponent hasn't shown (their hand, except cards we saw go there, plus their deck), the guesser
gives a chance that a copy is in their hand. It reads only public information: the opponent's inkwell and board,
their discard, which cards they inked, how much ink they left unspent in each of their turns, whether they skipped
inking, their mulligan, the turn, the hand size, and the card itself (cost, type, inkable, shift target in play).
The strongest signals it learned:

- **could have played it, didn't**: if they ended last turn with at least the card's cost unspent, a copy is much
  less likely in hand (and this adds up over their last three turns). Songs are the exception: held songs are
  common, since they wait for a singer.
- **inked a copy**: players ink spare copies, so a card they inked is more likely to have another copy in hand.
- **expensive cards pile up**: high-cost cards are more likely in hand, more so as the game goes on.
- **skipped ink**: if they didn't ink, they likely hold no inkable card.

Model: logistic regression on 38 inputs plus a 16-unit hidden layer, and three weights per card (bias, by game
length, "could have played it"). Probability = sigmoid(logit(k / N) + score), k the hidden hand size and N the
unseen pool. The search draws the hidden hand from the pool with weights exp(score) (successive sampling).

## Data

- **Bot self-play**: 40,000 games of CODY / MATT / MOOO over the 8 league decks, one position per turn per side,
  633k positions, labels are the real hands (`handguess selfplay`, 4 min on 4 cores).
- **Your duels.ink replays**: a replay shows its owner's hand and deck order, so each position is the *other*
  seat guessing the owner's hand at the start of its turn. The owner's history (inked cards, unspent ink, skipped
  inks) is rebuilt from the replay's decisions; the mulligan isn't known. 8,476 replays -> 64k positions
  (`handguess replays data/replays`, ~10 min on 4 cores).

Split by game: 10% test, 10% validation.

## How well it guesses

"Top-k" = share of the real hidden hand among the k cards the model rates likeliest (k = hand size).

| test set | guess | log loss per card | top-k |
| --- | --- | --- | --- |
| bot games (42k positions) | uniform | 0.2540 | 7.2% |
| | logistic | 0.2436 | 14.3% |
| | **hidden 16 (shipped: data/hand_model.json)** | **0.2399** | **16.3%** |
| your replays (6.4k positions) | uniform | 0.2647 | 7.7% |
| | logistic, trained on replays | 0.2584 | 13.0% |
| | **hidden 16, trained on replays (data/hand_model_human.json)** | **0.2571** | **13.6%** |
| | logistic, trained on bot games | 0.2600 | 12.8% |
| | hidden 16, trained on bot games | 0.2816 | 11.7% |
| | hidden 16, bots + replays | 0.2606 | 12.5% |

The guesser about doubles how much of the hand it can name, but most of the hand stays unknowable, and humans
are harder to read than the bots. A simple bot-trained model transfers to human games fairly well, but the
bigger bot model is overconfident on humans (worse log loss than uniform in the first turns), and mixing the two
data sets hurts on human games (the 10x larger bot set dominates). So there are two weight files: bots
(default, data/hand_model.json) and humans (`LORCANA_HAND_MODEL=rust/data/hand_model_human.json`, for play
against people).

## Does the search win more?

`search_league`, mooo+search with the roster defaults (36 rollouts, 3 turns, value leaf, margin 0.03) against
CODY, MATT and MOOO, the same games for each setting. "oracle" lets the search redeal with the opponent's *real*
hand, which is cheating but shows the most any guesser could add.

RESULTS_TABLE

## Use

- Search setting `guess`: `"uniform"` (default), `"model"`, `"oracle"`, e.g. `mooo+search:guess=model`.
- `guess::redeal(h, p, rng, Guess)` replaces search::determinize; `Guess::Uniform` is draw-for-draw identical.
- `guess::hand_probs(g, p)` gives each unseen opponent card's chance to be in hand (for MCTS or the overlay).
- Retrain: `handguess selfplay --games 40000 --out bots.bin`, `handguess replays data/replays --out human.bin`,
  `handguess train bots.bin --hidden 16 --lr 0.005 --epochs 4 --out rust/data/hand_model.json`,
  `handguess score human.bin --model ...`.
- tests/guess.rs checks that the guesser's inputs don't change when the hidden cards are redealt.

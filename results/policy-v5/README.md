# Human move model v5: trained in Rust on every replay (2026-12-10)

Follow-up to [results/human-v4](../human-v4/README.md). Hayden's ask: develop the policy model so the human-like bots
play more like real players, and so the look-ahead search can look at likely moves first.

v5 is a new model, trained and run entirely in Rust (`rust/src/learn/`), on positions rebuilt from all of Hayden's
duels.ink replays (both accounts). The replays never left his PC: the extractor and trainer ran there.

## What the model sees

Only what the mover can see (`learn::policy::observe`; a test redeals the opponent's hidden hand and deck and both
deck orders at every move of two full games and checks the inputs and scores don't change):

- the position: v4's dense numbers (`nets::dense`: the learned model's 19 features, turn, both race clocks, deck
  size, opponent's hand size) and a learned 32-number embedding of every visible card, summed per zone: my hand,
  my characters ready / exerted, theirs ready / exerted, both discards, my inkwell, their revealed ink, cards of
  theirs I know are in their hand. The zones are the same 10 the value model thread uses;
- the turn so far: the kind of move the player made just before (ink, play, quest, ...) and how many moves they
  have made this turn;
- each legal move: v4's 37 move features (cost, ink left, challenge outcomes, quest into a counter-attack, the
  one-step greedy gain and its rank, ...), its kind, and the embeddings of its card and of the card it targets.

Score of a move = a 256-unit position network feeding a 128-unit move network, plus a linear term and a per-card,
per-move-kind bias; softmax over the legal non-ink moves. Inking stays with the existing ink model.

## Data

`policy_data` over 8,450 replay files: **431k positions** (main-phase, non-ink, the human's move legal in the sim,
2+ different moves; 6 legal moves on average). About half have a rebuilt hand: the opponent seat, with the hand
rebuilt from what they play later that turn, as v4 did. Where both players' replays of a game exist, each seat's
full-hand view is used. Same md5 split by game id as v4: under 10% held out, 10-20% validation (picks the epoch),
the rest training (339k positions).

## Picks the human's move (held-out games; v4 and the greedy pick scored on the very same positions)

| Held-out set | Positions | Greedy | v4 top-1 | **v5 top-1** | v4 top-3 | **v5 top-3** | v4 log loss | **v5 log loss** |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Full hand, Set 14 games | 4,019 | 47.1% | 57.5% | **64.8%** | 89.8% | **91.7%** | 1.059 | **0.888** |
| Full hand, every format | 22,812 | 45.8% | 59.2% | **65.9%** | 90.6% | **92.7%** | 1.026 | **0.863** |
| Rebuilt hand (other players) | 20,177 | 56.0% | 70.5% | **74.7%** | 94.0% | **95.4%** | 0.759 | **0.651** |

+7 points top-1 on full-hand positions. (v4's own report had 60.5% on its Set 14 set; these are different
positions, because here a move counts as right when it does the same thing as the human's, e.g. either copy of
the same card, and v4 is scored that way too.)

By the human's move kind (full hand, every format): end turn 62.0 -> 69.9%, play 66.1 -> 70.4%, quest 52.9 -> 62.2%,
challenge 45.2 -> 52.9%, sing 62.5 -> 62.1%, shift 53.3 -> 70.3%, abilities 39.2 -> 55.3% / 58.3 -> 63.4%,
move to location 32.6 -> 45.3%.

### What each part is worth (full hand, every format, top-1 / log loss)

| Model | Top-1 | Log loss |
| --- | --- | --- |
| v4 | 59.2% | 1.026 |
| v5 small (128/64 units, 16-number embeddings) without the turn context | 63.2% | 0.932 |
| v5 small without the greedy gain inputs | 63.9% | 0.906 |
| v5 small | 65.4% | 0.884 |
| v5 big (256/128, 32), little weight decay | 65.6% | 0.873 |
| **v5 big, weight decay 0.05 (`policy_v5.json`)** | **65.9%** | **0.863** |
| v5 big without the greedy gain inputs (`policy_v5_fast.json`) | 64.9% | 0.893 |

The turn context is worth about 2 points: people do things in a fairly fixed order (ink, play, then quest), which
the position alone doesn't show. The fast model needs no one-step simulation of each move, so it suits move
ordering inside the search, and gives up only 1 point.

Reports with epoch logs: `policy_v5.report.json`, `policy_v5_fast.report.json`, `ablation-*.report.json`.

## Bots

**CODY, MATT and MOOO now play on v5 by default** (Hayden's call, 2026-12-10), and so does ZACH, which is MOOO with
the search. The Python bots live on as `cody-v4`, `matt-v4`, `mooo-v4`, move for move the same as lorcana/bots.py
(checked with `bottrace` against main; the parity harness now compares `py_bots.py cody ...` with
`bottrace cody-v4 ...`). As a result the bot tools' Rust games no longer equal `LORCANA_ENGINE=python`'s.
Other names, usable anywhere a bot name is taken (`league`, `games`, `bottrace`, the search's base / roll):

- `cody-v5` etc.: the same as the plain names; `-v5fast`: on the fast model;
- `mimic` (`mimic-fast`): no style of its own, samples its move straight from v5 at temperature 1, with the hard
  rules (lethal quest / defense) and the human mulligan model. The closest thing to "a typical ladder player".

8,064-game league, random decks from the pool ([league-v5.md](league-v5.md)); it ran before the switch, so its
plain names are the v4 bots:

| Bot | v4 win rate | v5 win rate |
| --- | --- | --- |
| MATT | 56.3% | 57.2% |
| MOOO | 54.8% | 55.8% |
| CODY | 51.0% | 51.9% |
| MIMIC | | 37.9% (fast: 35.0%) |

The v5 variants are about a point stronger (within noise of 1.1 points). MIMIC is much weaker, as expected: it
copies people's mistakes along with their habits, and the other bots add a nudge toward the greedy gain and
good trades. The league's coarse habit numbers (quest share, ink left, characters per turn, turns per game) don't
separate the bots: all are 9-12% off real players, and the gaps come from inking (not part of this model) and the
deck pool. MIMIC's quest share is the closest to real players' (0.665 vs 0.664).

## For the search

`learn::policy::order_scores(g, p, acts, ctx)` gives v5-fast's log P_human for every move (inks last), with no
simulation, for move ordering. A search whose `base` is a `-v5` bot also ranks its candidates by v5 through
`HumanPolicy::instinct` (the default bots now do), and `Searchable::note_move` keeps its turn context right.

## Redo it

On a machine with the replays (here the Linux VM on Hayden's PC, 4 cores; about 15 minutes to extract, 2 to train):

```sh
cargo build --release --bin policy_data --bin policy_train
for k in 0 1 2 3 4 5 6 7; do target/release/policy_data data/replays --out data/policy --shard $k/8 --threads 4; done
target/release/policy_train --data data/policy --out rust/data/policy_v5.json --epochs 4 --dim 32 --hidden 256,128 --wd 0.05
target/release/policy_train --data data/policy --out rust/data/policy_v5_fast.json --epochs 4 --dim 32 --hidden 256,128 --wd 0.05 --no-gain
target/release/policy_train --data data/policy --eval rust/data/policy_v5.json     # score a saved model
```

`--ckpt FILE --budget SECONDS` makes training stop and resume, for machines that limit how long a job may run.
`data/policy/` is gitignored.

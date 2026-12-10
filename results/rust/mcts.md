# Monte Carlo tree search for the look-ahead layer (2026-12-10)

`rust/src/bot/mcts.rs`, switched on per bot name with `algo=mcts`, e.g. `mooo+search:algo=mcts`. Off by default:
`+search` still means the flat search (`roster::default_search`).

## What it is

The flat search plays each root candidate out with MOOO and compares the averages. The tree search keeps the same
root (the bot's top 6 moves after its inking, the rules-only filters and the hard rules, shared out by sequential
halving with common deals) but every walk then descends a tree over both players' moves:

- PUCT below the root, with the rollout bot's instincts (human move model log P + its added terms, the same
  scores the bots sample from) as priors, top `tree_cands` (4) moves per node;
- single-observer information-set tree: every walk starts from a fresh redeal of what we can't see, moves are
  keyed by what they do (a card in hand by its name, a card on the table by its uid), and only the moves legal in
  this walk's deal compete at a node;
- moves without a real choice (one legal move, inking as the bot inks, hard rules) are played without a node;
- a new leaf: the rollout bot finishes the turn and plays `leaf_turns` (2) more, then the value model judges it
  from the searching player's view. The tree itself stops `depth` (3) turns after ours.

Hidden information goes through one hook, `SearchPolicy::guess` (trait `HandGuess`, default `Uniform` = the old
`determinize`), used by every rollout, walk and redealt copy of both the flat and the tree search. That is where
the opponent hand guesser plugs in.

Settings (any `SearchConfig` field in the bot name): `iters` (walks per decision, 100), `root` (`halving` or
`puct`), `cpuct` (1.5), `ptemp` (prior temperature, 1), `tree_cands` (4), `tree_gain`, `leaf_finish` (true),
`leaf_turns` (2), `fpu` (0.05).

## Results (seed 2001, cloud container, 4 threads)

vs CODY, MATT and MOOO, 96 games each (288 per row, about +-5.5 points on "All"). Time per game is wall time with
4 games running at once; rows in the same batch are comparable, rows in different batches only roughly.

| Player | Settings | All | vs CODY / MATT / MOOO | Time per game |
| --- | --- | --- | --- | --- |
| flat search (default `mooo+search`) | 36 playouts, 3 turns | 66.3% | 69.8 / 67.7 / 61.5 | 5.4 s |
| flat search, 3x | `sims=108` | 68.0% | 70.8 / 67.7 / 65.6 | 17.9 s |
| tree, PUCT root | 100 walks, value leaf at once | 60.1% | 59.4 / 63.5 / 57.3 | 6.3 s |
| tree, PUCT root, flatter priors | `ptemp=2` | 64.2% | 67.7 / 64.6 / 60.4 | 5.0 s |
| tree, PUCT root, `cpuct=3` | | 57.6% | 58.3 / 59.4 / 55.2 | 5.5 s |
| tree, PUCT root, no finish of the turn | `leaf_finish=false` | 60.4% | 61.5 / 65.6 / 54.2 | 4.3 s |
| tree, PUCT root, 2-turn leaf playout | `root=puct,leaf_turns=2` | 61.1% | 62.5 / 62.5 / 58.3 | 18.1 s |
| tree, halving root | 100 walks, value leaf at once | 66.0% | 68.8 / 68.8 / 60.4 | 5.4 s |
| tree, halving root | 300 walks | 67.0% | 72.9 / 65.6 / 62.5 | 19.0 s |
| tree, halving root, 1-turn leaf playout | 100 walks | 67.4% | 67.7 / 69.8 / 64.6 | 8.4 s |
| **tree, halving root, 2-turn leaf playout (the `algo=mcts` default)** | 100 walks | **71.5%** | 76.0 / 68.8 / 69.8 | 14.8 s |
| tree, halving root, 2-turn leaf playout | 36 walks | 67.4% | 72.9 / 66.7 / 62.5 | 4.5 s |

Head to head, 192 games each, every deck pairing, both seats:

| Tree (`algo=mcts`, 100 walks) vs | Score | Time per game (both sides searching) |
| --- | --- | --- |
| flat search with 108 playouts (about the same time) | **47.4% +- 7.1** | 30.8 s |
| flat search default (36 playouts, about a third of the time) | **47.9% +- 7.1** | 16.1 s |

## Reading

- The tree is no stronger than the flat search. Its best row against the plain bots (71.5%) did not hold up head
  to head: against the flat search it scores 47 to 48%, at equal time and even with three times the flat
  search's time. Against the plain bots every search setting lands within noise of 66 to 71%.
- A PUCT root loses 5 to 9 points: with ~100 walks the priors decide the move (it overruled the bot only 2 to 4%
  of the time against the flat search's 9 to 10%). Sequential halving at the root (as in Gumbel MuZero) fixes it.
- Judging leaves with the value model alone (`leaf_turns=0`) is weaker than playing a couple of turns out first,
  as the Python ISMCTS found (results/ismcts). More walks with value-only leaves (300) did not help either.
- Why the depth doesn't pay yet: the opponent's hand is redealt every walk, so their replies differ from walk to
  walk and the tree below their nodes stays thin; most walks end one or two real choices below the root. The
  likely levers are (1) the hand guesser, so the deals the tree sees are the likely ones (and an oracle run gives
  the ceiling), (2) better priors and leaf values from further distillation rounds, (3) more walks per decision
  once a walk is cheaper (reusing the tree between moves of the same turn, cheaper priors).

Raw output: `results/rust/mcts/*.txt` (each file starts with the full settings).

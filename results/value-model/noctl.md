# Value model without the bot-played control games (2026-12-10)

**Question.** The shipped value model learned from 80,000 bot games in which the control decks nearly always
lose (Circle of Life 36%, Emerald/Amethyst 34%, Emerald/Ruby 12%). Does dropping those games, and keeping the
human replays, make `mooo+search` play better?

**Answer.** It fixes the model's early-game pessimism about control on human games, but it does not change
results in play: **+0.7 points, 95% interval -2.4 to +3.8** over 432 paired games. The candidate is selectable
(`leaf=value_noctl`) and is not the default.

## Data
| Set | Games | Notes |
|---|---|---|
| duels.ink replays | 8,456 (669k positions) | all kept. Replay owner on Circle of Life about 500 games (55% wins), Emerald/Amethyst 44, Emerald/Ruby 14; 7,733 have no deck label |
| bot games (CODY / MATT / MOOO) | 80,000 (3.76M positions) | 46,360 have a control deck in either seat: dropped from training and validation |

Human control data is thin outside Circle of Life: 58 owner games for the two Emerald decks together. Without the
bot games the model sees those decks' cards mostly from the other side of the table.

Training: `tools/value_train.py data/value/human data/value/self --l2-card 1e-3 --zones-like
rust/data/value_model.json --drop-self-decks circle-of-life-worlds,emerald-amethyst-red,emerald-ruby-worlds`.
1.89M training positions (493k from replays) against 3.49M. Human weight 3 was worse than 1 on held-out replays
(log loss 0.563 vs 0.558), so replays are not upweighted. A control retrain on all games through the same
pipeline reproduces the shipped model (replay log loss 0.553 both), so differences below come from the filter.

## Held-out positions (`noctl/report_*.json`, `noctl/mean_prediction.json`)
| Test set | Shipped | Control retrain | No bot control |
|---|---|---|---|
| replays, 1,263 games (log loss / accuracy) | 0.553 / 69.6% | 0.553 / 69.2% | 0.565 / 68.6% |
| bot games, 4,000 games, control games included (log loss) | 0.363 | 0.365 | 0.440 |

Mean predicted chance to win against what happened, held-out **human** games seen from the control player:

| Viewer deck, turns | Positions | Actual | Shipped | No bot control |
|---|---|---|---|---|
| Circle of Life, 1-4 | 6,723 | 54.8% | 50.5% | 56.3% |
| Circle of Life, 9+ | 19,298 | 58.9% | 58.3% | 53.5% |
| Emerald/Ruby, 1-4 | 210 | 55.2% | 39.9% | 57.3% |
| Emerald/Ruby, 5-8 | 238 | 56.3% | 45.7% | 56.5% |
| Emerald/Amethyst, 1-4 | 221 | 31.2% | 46.2% | 55.2% |

So the audit was right about the direction: the shipped model starts a human Circle player 4 points low and a
human Emerald/Ruby player 15 points low, and the filter removes that. The cost is the late game (Circle turns 9+
gets worse) and bot-played control positions, where the new model is now far too hopeful (Emerald/Ruby bot games,
turns 1-4: actual 12%, predicted 54%). The Emerald rows are 13 to 16 games each.

## In play (`noctl/league_*.jsonl`, `noctl/paired.json`)
`mooo+search` (36 playouts, 3 turns) vs CODY / MATT / MOOO, 144 games each, seed 7000, the classic 8-deck pool, same deals for both
models, only the leaf changed. `tools/value_paired.py` gives the paired difference.

| | Games | Shipped | No bot control | Difference (95%) | Flipped to win / loss |
|---|---|---|---|---|---|
| all | 432 | 71.3% | 72.0% | +0.7 +- 3.1 | 25 / 22 |
| vs CODY | 144 | 70.8% | 72.2% | +1.4 +- 6.1 | 11 / 9 |
| vs MATT | 144 | 70.8% | 70.8% | 0.0 +- 4.7 | 6 / 6 |
| vs MOOO | 144 | 72.2% | 72.9% | +0.7 +- 5.3 | 8 / 7 |
| playing Circle of Life | 54 | 74.1% | 75.9% | +1.9 +- 9.7 | 4 / 3 |
| playing Emerald/Amethyst | 54 | 53.7% | 57.4% | +3.7 +- 8.9 | 4 / 2 |
| playing Emerald/Ruby | 54 | 24.1% | 18.5% | -5.6 +- 8.1 | 1 / 4 |
| three control decks together | 162 | 50.6% | 50.6% | 0.0 | 9 / 9 |

Only 47 of 432 games changed result at all. Direct match, candidate vs shipped, both `mooo+search`, 144 games
(seed 9000): candidate **45.8% +- 5.7** (66-78).

## Reading
- No measurable gain, overall or on any control deck. The per-deck intervals are wide (54 games), so an effect
  under about 9 points per deck would not show; overall, anything over about 4 points would have.
- Likely reason (not tested): the bias is close to a constant offset for the searching player. Every candidate
  move is judged with the same deck in hand, so shifting all of them up 5 to 15 points rarely changes which move
  ranks first.
- Emerald/Ruby stays at 19 to 24% with either model, so its weakness is probably in how the bot pilots the deck
  (the plan, the rollout bot), not in how positions are scored.

## Rerun
    rust/target/release/search_league --player mooo+search --decks classic --games 144 --seed 7000 --out old.jsonl
    rust/target/release/search_league --player mooo+search:leaf=value_noctl --decks classic --games 144 --seed 7000 --out new.jsonl
    python tools/value_paired.py --old old.jsonl --new new.jsonl

# Principles the bots still miss, from 255 spectated human games (2026-12-11)

Hayden asked for a deep look at the newest watched duels.ink games for the reasons behind human choices that the
bots and engine still lack. Earlier threads already cover focus fire, holding back exposed questers, over-questing
(mostly a counting artifact), abilities (mostly a partial-hand artifact), song-engine and recursion inking, hand-aware
ink and mulligan, ink_reach, information-first ordering (PR 173), and the five deep principles (wipe threat,
deterrence, option value of removal, beatdown role, kill the engine). This note looks for what is left.

## Data

- 255 spectated games with moves: the 221 of `spectate-2026-12-10` (project files) plus **34 new** files from
  Hayden's PC after 01a263ff (15 of them after the last import, 01a26444, up to 01a26480). The new import is in the
  project files under `spectate-2026-12-11/`.
- 2,015 complete turns that also have a `mooo+search` line on the same position (`turns*.jsonl`; the 313 new turns are
  `results/spectate-2026-12-10/turns-latest.jsonl`). The bot's hand is only the cards the human used that turn.
- 2,412 turn-start positions from the 239 games with a result, each scored by the value model (new rust bin
  `humanvalue`, mean over 4 redeals of the hidden hands; `tools/spectate_value.py`).

## 1. Humans turn a lead into a win far more surely than the value model expects

The value model (the search's leaf) is trained on bot games, so on bot games it is calibrated by construction. On human
positions it is badly **underconfident**:

| model says | positions | humans won |
|---|---|---|
| 10-20% | 184 | 4% |
| 20-30% | 228 | 11% |
| 30-40% | 251 | 28% |
| 50-60% | 330 | 52% |
| 70-80% | 274 | 83% |
| 80-90% | 237 | 95% |

Refitting `won ~ a + b * logit(V)` gives **b = 1.56** (game-clustered bootstrap 95% range 1.36 to 1.86). The hidden
hands are redealt, which adds noise to V and should flatten the slope, so the true gap is if anything larger.

**Principle: an edge compounds.** Between good players a small lead in board, cards or ink snowballs; comebacks are
rare. Among bots, the side that is behind comes back about twice as often as among people at the same position (at a
model 20-30%, bots win about 25%, people 11%). Either the leading bot fails to close the game or the trailing bot gets
let back in. This is the same picture as `results/aggro-gap` (sim matchups 16-24 points off the human table) seen from
the evaluation side: the sim's games are noisier than human games, so anything learned from them (the value model,
the distilled move model) learns that leads matter less than they do.

**Engine piece built (opt-in): `leaf_temp`.** `SearchConfig.leaf_temp` multiplies the leaf's win logit
(`mooo+search:leaf_temp=1.5`), so the search sees leads as as decisive as people do. 0 = off.

Ladder, `--among` vs cody / matt / mooo, 8 blocks (84 paired games, seed 1001):

| | temp15 | temp-off | difference |
|---|---|---|---|
| all | 78.6% | 77.4% | +1.2 ± 6.6 pts |
| head to head | 14 | 14 | |

Flat, like every evaluation change against the sim's own bots: they don't punish what a better-calibrated leaf would
avoid. It stays off. The calibration itself is useful today: the overlay's displayed win chance comes from the same
model, so on real games a "70%" is really about 80%.

## 2. Falling behind on cards hurts people much more than the model thinks

After the recalibration above, the leftover error by hand-size difference (mover minus opponent, turn start):

| cards in hand vs opponent | positions | recalibrated model | humans won | residual (95%) |
|---|---|---|---|---|
| 3+ fewer | 86 | 39% | 26% | -13 (-23 to -2) |
| 2 fewer | 106 | 50% | 40% | -11 (-21 to -1) |
| 1 fewer | 212 | 49% | 45% | -3 (-10 to +3) |
| even | 411 | 49% | 53% | +3 (-1 to +8) |
| 1-2 more | 1054 | 51% | 52% | +0 |
| 3+ more | 542 | 54% | 56% | +2 |

Board width, board lore and lore score show no leftover once recalibrated; ink is borderline (+6 at 2+ more ink).
**Card advantage is the one resource the model undervalues for people**: two cards down costs about 11-13 points of
win chance beyond what the model sees. (The early turns, 0-5, also lean -6: fewer positions, mostly games watched from
the start.)

**Engine piece built (opt-in): `leaf_cards`.** `SearchConfig.leaf_cards` subtracts W x the cards we are behind in
hand beyond the first (capped at 2) from the leaf's win logit (`mooo+search:leaf_cards=0.3`). 0 = off.

Ladder vs cody / matt / mooo, paired with `temp-off` (plain `mooo+search`, same seeds):

| W | games | difference |
|---|---|---|
| 0.3 | 144 | -2.1 ± 2.9 pts |
| 0.8 | 84 | -3.6 ± 8.6 pts |

At 0.3 it changes the game in 10 of 84 games and the result in 2. Within noise, leaning slightly negative, so it stays
off. Inside the search's three-turn horizon the bot rarely has a way to stay level on cards that it isn't already
taking, and the sim's opponents don't punish a card deficit the way people do. A test against human-like play (the
HUMAN imitation bot, when it lands) is the fairer check.

## 3. Information before commitment (already built, PR 173, open)

The largest ordering difference between the human and bot lines: the bot **always inks first** (`ink_step` runs before
every other move; average position of the ink in the bot's turn 0.02), while **45% of human ink drops (592 of 1,325)
come after a draw earlier in the same turn**: The Torn Corner, Tod - Clever Fox, Akood et Emuti, Max Goof - Karaoke Star,
Junior Woodchuck Guidebook, Hades - Looking for a Deal. Humans also put draw/dig plays before their first challenge
far more (318 vs 198) and quest with look-at-the-top questers (Judy Hopps - Uncovering Clues, Mike Wazowski) before
challenging (69 vs 25). The search can't see this value: its redeals fix the draws, so order looks free. PR 173 already
built information-first as `+info` / `info_tie` and found no gain (search 47.2% ± 3.1, off by default). Not repeated
here; the human data confirms it is the most common thing people do differently.

## 4. Smaller: people accept even trades

Challenges where both characters die: humans 31% of their 1,161 exact challenge results. With the same start-of-turn
estimate for both lines, humans 15.6% vs bot 12.7% trades, attacker dies 29.6% vs 23.0%, clean kills 34% vs 41%.
Consistent with principle 2 seen from the other side: a 1-for-1 trade keeps card parity, which people protect, while
the bot prefers keeping its body. Small; not built.

## Not gaps (checked, nothing new)

- Removal-spell targets (74 clean cases from board diffs): humans hit the top-lore (81%) and top-cost (64%) character,
  more often evasive ones (20% vs 11% at random). In line with the `engine` and `par` pieces.
- Quest and challenge counts by lore race (who has the shorter clock): the bot's extra quests show in every race state,
  which matches the counting artifact of PR 229 (the old import has no singers).
- "Cards the bot held that the human played": mostly id stand-ins (Set 14 promos) and replay errors.

## Reproduce

```
cd rust && CARGO_PROFILE_RELEASE_LTO=off CARGO_PROFILE_RELEASE_CODEGEN_UNITS=16 cargo build --release --target-dir /tmp/tgt
python tools/human_games.py --live <new live files> --replays <empty dir> --out /tmp/new/out
python tools/spectate_vs_bot.py --decisions /tmp/new/out/decisions.jsonl --games /tmp/new/out/games.jsonl \
    --bot mooo+search --out results/spectate-2026-12-10/turns-latest.jsonl
python tools/spectate_value.py --games <spectate-2026-12-10>/games.jsonl --decisions <...>/decisions.jsonl \
    --games /tmp/new/out/games.jsonl --decisions /tmp/new/out/decisions.jsonl --out /tmp/sv
/tmp/tgt/release/ladder add --name temp15 --bot "mooo+search:leaf_temp=1.5" --name temp-off --bot "mooo+search" \
    --among --vs cody,matt,mooo --blocks 8
```

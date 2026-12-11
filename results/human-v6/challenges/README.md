# Why the human move model misses challenges (2026-12-11)

Hayden's ask: improve challenge prediction, the one move type where v6 did slightly worse than v5 on the 42 unseen
spectated games (54% vs 57% top-1, 164 moves; see [../unseen-2026-12-11.md](../unseen-2026-12-11.md)).

## The data is right

Every challenge in the overlay's logs (166 of 166 in the unseen games, 2,487 of 2,537 overall) comes from duels.ink's
own log with the damage dealt; only 50 are worked out from snapshot diffs. Odd-looking misses such as
"Grandmother Willow challenges Grandmother Willow" are real mirror-match plays.

## Where v6 misses (held-out positions, `policy_train --eval --dump`, scripts here)

v6 on 2,499 held-out full-hand replay challenges: **53.1% top-1, 81.0% top-3**. What it picks instead:

| v6's top pick | Share of challenges |
| --- | --- |
| a play | 14.1% |
| a challenge on the same target, other attacker | 8.3% |
| a quest | 6.0% |
| a challenge by the same attacker, other target | 5.9% |
| end turn | 4.6% |
| a challenge, other attacker and target | 3.1% |
| a sing / ability / other | 4.9% |

Rebuilt-hand replays (2,363) and overlay games (194) look the same (53.9%, 50.5%).

**Order, not judgement, is the biggest part.** In 67% of the "a play" misses the player plays that same card later in
the same turn: they challenged first, the model played first. Over all v6 misses of every kind, 42% are a move the
player makes later that turn. Top-1 can't tell "challenge, then play" from "play, then challenge"; for the overlay's
use (what will the opponent do this turn) both are right.

## Tried: new challenge inputs (no gain)

Eight new move features (target strength, overkill, attacker's margin after the hit back, attacker exposed next turn,
target is the opponent's best quester, other attackers that also kill it, target is a location, target evasive;
quests: could this character kill something instead), as extra model inputs only a new model reads
(`extra-features-experiment.patch`; v5/v6/d1 load and score unchanged).

| Run (held-out) | Full hand top-1 | Log loss | Rebuilt hand top-1 | Overlay games top-1 | Challenges top-1 |
| --- | --- | --- | --- | --- | --- |
| v6 | 66.2% | 0.860 | 74.6% | 70.1% | 53.0% |
| v6 + 1 epoch, no new inputs | 66.1% | 0.865 | 74.7% | 70.6% | 52.5% |
| v6 + 1 epoch, new inputs | 66.1% | 0.864 | 74.6% | 70.4% | 52.4% |
| From scratch, no new inputs (seed 1) | 65.9% | 0.873 | 74.3% | 69.7% | 50.9% |
| From scratch, new inputs (seed 1) | 66.0% | 0.870 | 74.2% | 71.0% | 50.8% |

The model already works out trade quality from what it has (kill / survive flags, stats, card embeddings). The
features aren't merged.

## What would help

- Score the overlay's opponent prediction per turn ("which challenges will they make this turn"), not per move: the
  order ambiguity drops out.
- The remaining real misses (which attacker, which target: about 17% of challenges) are close calls between similar
  trades; more data of the same kind adds little (v6's extra overlay games moved challenges by 0 points).

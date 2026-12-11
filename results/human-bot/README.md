# HUMAN: a bot that plays like the people in the replays (2026-12-11)

Hayden's ask: a new bot, HUMAN, that plays as close to a strong human as possible, built on the human game data
and kept apart from the MOOO family.

## What it is

`human` (roster name; `bot_config` in `rust/src/bot/human.rs`, `pure` flag):

- **Moves:** it plays the top move of the v5 human move model (`rust/data/policy_v5.json`), which was trained on
  431k positions from the 8,450 duels.ink replays (results/policy-v5). It uses v5, not d1, because d1 was
  retrained to pick what MOOO+search picks. HUMAN takes the top move rather than sampling: a strong player plays
  their read, they don't roll for it. `+cfg:temp=1` samples the way MIMIC does.
- **Inking:** the hand-aware human ink model (bot/handink.rs, PR 232) alone picks the card (`human_ink_pick`,
  flag `ink_human`; `+cfg:hand_ink=-1` = the older card-only `human_ink.json`). When to ink is still
  GreedyPolicy's rule.
- **Mulligan:** the hand-aware human mulligan model (`hand_mull=1`: send back what people send back more often
  than not; `+cfg:hand_mull=0` = the duels.ink per-card keep rates at temperature 0).
- **Nothing from MOOO:** no style lean, one-step gain nudge, trade term, fundamentals, deck notes, deep
  principles, turn planner, Support plan, challenge-first reordering, recursion keep, learned mulligan or
  Emerald/Ruby line.
- **Kept as guards:** the hard rules (lethal checks and the like) and the pruning of moves that can't help.
- **Effect choices** (targets, discards and so on) are still GreedyPolicy's. There is no human model for them yet.

`human+search`: HUMAN's instincts rank the candidate moves and make the ink, effect and mulligan choices. The
default search plays out the rollouts with MOOO and judges the leaves with the value model.
`human+search:roll=human` puts HUMAN in the rollouts too. `human-v4` is HUMAN on the v4 model.

## Yardstick 1: does it pick the human's move? (`human_agree`, new)

`rust/src/bin/human_agree.rs` scores any roster bots, decision by decision, against logged human moves. This run
used the 230 spectated duels.ink games of 2026-12-10 (`results/spectate-2026-12-10`, mostly top-ladder games).
**v5 never trained on these games**; it learned from the replays only.

The positions are every main-phase non-ink decision with 2+ different moves where the human's move is legal in
the sim. The spectated hand is rebuilt from the cards the player used later that turn, so "play" is easier to
guess than in a real game. That holds for every bot alike, so compare the bots with each other, not with v5's
own held-out numbers. The run used every 8th position: 994 positions.

| Bot | All | Play | Quest | Challenge | End turn | Ability |
|---|---|---|---|---|---|---|
| **human** | **65.8%** | 76.6% | 56.9% | 52.1% | 51.5% | 75.9% |
| human+search (MOOO rollouts) | 63.6% | 72.5% | 57.3% | 52.1% | 52.9% | 66.7% |
| human+search:roll=human | 62.3% | 71.4% | 53.8% | 50.7% | 58.8% | 64.8% |
| mooo+search (ZACH's search) | 57.4% | 66.6% | 51.9% | 54.3% | 41.2% | 38.9% |
| mooo (with the turn planner) | 55.2% | 65.5% | 54.2% | 47.1% | 25.0% | 37.0% |

Every 3rd position (2,595), no-search bots only: human 64.5%, mimic (v5 sampled, with the planner) 57.0%, mooo
55.6%, mooo without the planner 57.1%.

The MOOO family's biggest misses against people are ending the turn (25% vs 52%) and activated abilities (37% vs
76%). Those are the same "spare ink" and Merlin's Shop gaps the spectate analyses found.

Rows: `agree-spectate-1210.jsonl` (the human's move and each bot's pick, per position).

## Yardstick 2: does it win? (vs MOOO, `search_league --seed 2001`, proven decks, both seats)

| Bot | Games | Win vs MOOO |
|---|---|---|
| mooo+search | 144 | 63.9% |
| **human+search** (MOOO rollouts) | 144 | **53.5%** |
| human+search:roll=human | 144 | 45.1% |
| human + greedy ink + learned mulligan (`+cfg:ink_human=0,mull_model=1`) | 400 | 40.0% |
| human + learned mulligan | 400 | 39.5% |
| human + greedy ink | 400 | 38.2% |
| **human** | 400 | **35.0%** |
| human, temperature 0.3 | 400 | 33.2% |
| mimic-turnplan (v5 sampled at temperature 1) | 400 | 25.2% |

The margins are about ±4.7 points at 400 games and ±8 at 144. All runs use the same seeds, so they face the same
deals.

Game files: `vs-mooo-*.jsonl`.

## Update: the hand-aware ink and mulligan models (PR 232), same seeds, after merging main

| Bot | Games | Win vs MOOO |
|---|---|---|
| mooo+search (this build) | 144 | 63.9% |
| **human+search** with hand-aware ink + mulligan | 144 | **63.9%** |
| human+search with the older card-only ink + keep rates (this build) | 144 | 53.5% (unchanged) |
| human, hand-aware | 800 | 35.9% |
| human, older ink + keep rates | 800 | 34.4% |
| human, hand-aware ink + learned mulligan (`mull_model=1,hand_mull=0`) | 800 | 39.4% |
| human, greedy ink | 800 | 34.0% |

Under the search, the hand-aware models are worth +10.4 ± 9.2 points (paired, 47 of 144 games differ). That puts
HUMAN+search level with MOOO+search (+0.0 ± 8.4, 38 games differ). Without the search they are worth only about
1.5 points. Game files: `vs-mooo-human+search-handink.jsonl`, `vs-mooo-mooo+search-1211b.jsonl`.

## Ladder (2026-12-11, main at 7ac4a48)

`ladder add --name human-search --bot "human+search" --name zach-1211 --bot zach --among --vs cody,matt,mooo
--blocks 16`, after a first pass on 8 blocks that also played today's cody-4, matt-4 and zach-3.

| Entry | Rating | 95% range | Games |
|---|---|---|---|
| human-search | 1702 | 1619 to 1802 | 276 |
| zach-1211 (ZACH, same build) | 1661 | 1555 to 1761 | 192 |

- **Paired on the same gauntlet games:** human-search vs zach-1211 is +1.4 ± 13.5 points over 144 games
  (cody +4.2, matt +2.1, mooo -2.1).
- **Head to head:** HUMAN+search won 27 of 48 games (56%).
- **First pass, 28 games each:** 50% against zach-3, 50% against cody-4 and 46% against matt-4.

HUMAN+search is level with ZACH. The data can't separate the two.

## What this says (first version, before the update above)

- **HUMAN is the most human-like bot we have**, by 8 to 10 points over every MOOO-based bot, on games its model
  never saw. Adding the search costs 2 to 3 points of that.
- **Imitation alone is weak against bots.** Plain HUMAN wins 35% against MOOO. MOOO is built on the same human
  model plus hand-written leans and the turn planner, and those additions are what win bot-vs-bot games.
- **The search closes about half of that gap.** HUMAN+search beats MOOO (53.5%) but is still about 10 points
  behind MOOO+search. HUMAN in the rollouts makes the search worse (45%): the look-ahead needs a sharp rollout
  player more than a human-like one.
- **Where HUMAN loses, part of it is the human data.** The deck-blind human ink model costs about 3 points against
  greedy inking, and the human keep rates cost about 4.5 against the learned mulligan. The hand-aware ink and
  mulligan models from the "Value cards by hand synergy" thread are the natural replacements: they fit the same
  replays, agree with people more, and know the rest of the hand.

## Next steps (not done here)

1. Done (see the update above).
2. Retrain the move model on the strongest players only. The 2026-12-09 test found no gain from rating filters,
   but those were 3 accounts. The spectated top-ladder games (now 400+) are many different strong players.
3. Done (see the ladder section above).
4. Add a human model for effect choices (targets, discards), which are still greedy.

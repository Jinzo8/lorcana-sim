# Bo3 bot league (Rust)

`rust/target/release/bo3_league` (source: `rust/src/bin/bo3_league.rs`). Round robin of six bots, best of 3, every
bot on its own deck. Game 1 first player by seeded coin flip, then the loser of each game goes first.

| Bot | How it plays | Deck |
|---|---|---|
| STARSCREEN | MOOO's instincts (v5 policy model) + search; leaf = value model + fundamentals position score (0.05 logit/lore) | emerald-ruby-worlds |
| KRISTON | MOOO + start-of-turn principles (ported from the KRISTON-LITE branch) + search, leaf = value model | circle-of-life-worlds |
| MOOO | MOOO + roster default search, leaf = value model | amethyst-ruby |
| ZACH | MOOO + ZACH's search (96 rollouts, 6 candidates, 3 turns), leaf = value model | amethyst-steel-ccq |
| CODY | policy model only, no search | princess-aggro-worlds |
| MATT | value model only: each move scored by the change in the value model's win logit (x4, temperature 0.5), no search | amber-steel-worlds |

The value model is PR 159's (`rust/src/value`, `leaf=value`).

## smoke-1 (2026-12-10, cloud, 4 threads)

`bo3_league --rounds 1 --threads 4`: 15 matches, 40 games, 6 min. Standings in `smoke-1.txt`, games in `smoke-1.jsonl`.
Too few games to read anything into the order. ~18 s a game on average; ZACH games are the slowest (one took 272 s).

## er-1 (2026-12-10, cloud, 4 threads): ZACH on the Emerald/Ruby Leviathan plan

Same swapped decks as swap-1, but ZACH plays `zach-er` (the Leviathan plan, commit 84da983; his search samples still
use plain MOOO). Seed 530000, 15 matches, 41 games, 2.3 min. `bo3_league` now writes per-seat move counts
(`moves`: quests, Malicious / Wither / Leviathan plays, Wither on a turn after Malicious, Retro Evolution Device
uses, Leviathans that reached play) on each game line.

Standings: MOOO 4-1, STARSCREEN 4-1, CODY 3-2, KRISTON 3-2, MATT 1-4, ZACH 0-5 (2-10 in games; swap-1 had 3-10).
ZACH quested 30 times in 12 games (the other bots 7-14 a game), Retro Evolution Device fired 10 times and put
The Leviathan into play 6 times in 3 games (never hard cast; 1 of those 3 games won), and To Wither a Flower was
played 7 times, 2 of them behind Malicious, Mean, and Scary (7 Malicious plays).

## er-focus-1..3 (2026-12-10, cloud): why Emerald/Ruby loses

`bo3_league --focus ZACH --rounds 6` (only ZACH's pairs) with ZACH on `zach-er+search:leaf=value`, seeds 540000,
550000, 560000 (bot code at d1a494e for batches 2-3, 8c2606e-era for batch 1). 90 matches, 202 games. Game lines now
also log challenges, inks, characters played, first quest turn, lore at the start of each of our turns, Leviathan
turn and wipe size, Olaf / Strange Things plays, and a per-turn hand/board flag string (`turn_state`).

- ZACH won 56 of 202 games (28%). When The Leviathan reached play (87 games) he won 50 (57%); when it didn't
  (115 games) he won 6 (5%). Nearly every Leviathan came off Retro Evolution Device on Olaf, not a hard cast.
- By opponent (games, wins, Leviathan games, wins with it): CODY 38/2/4/1, MOOO 38/5/18/5, STARSCREEN 42/6/14/6,
  KRISTON 43/14/26/14, MATT 41/29/25/24. Aggro kills him before the combo; Circle of Life survives the wipe.
- He plays ~4.7 characters a game to the opponent's ~9, quests ~4 times to their ~15, and is at 0-1 lore through
  his 6th turn while the opponent has 5-8. First Leviathan lands on his turn 5-9 (median 7), often with the
  opponent already on 12+.
- When Leviathan, Olaf in play and a ready Device all lined up, he fired the combo (12 such turns in batch 3, 10
  used). The misses are assembly: in no-Leviathan games he never held The Leviathan in 18 of 40, never had Olaf in
  play at a turn start in 26 of 40 (Olaf removed before it could be used in 9), and held the Device in hand with 3+
  ink for 137 turns over 70 games (first in play median turn 7).
- Test (not kept): a nudge to play the Device as soon as possible moved it to turn 5 and cut held turns to 44, but
  Leviathan games (30 -> 28) and wins (20 -> 23 of 70) didn't change: Device timing isn't the bottleneck.

## er-fix (2026-12-10, cloud): dig + early board for Emerald/Ruby, tested

Two opt-in nudges on top of the Leviathan plan (`rust/src/bot/human.rs` `er_extra_logit`): dig (+2 logit for
Tod / Lyle / Max Goof / Strike a Good Match / Improvise / Inner Strength / Another Tale to Spin / Strange Things,
+1 for The Torn Corner's draw, while The Leviathan isn't in hand or no Olaf is in hand or play) and early board
(+2 for a character costing 3 or less on our first 5 turns while the opponent has characters, +2 for challenging an
exerted character then). Bot names: `<bot>-erd` (dig), `-erb` (board), `-erx` (both). Each version played the same
60 ZACH matches (`--focus ZACH --rounds 12 --seed 570000`, bot code at 9b8f2f9 + this). Files in `er-fix/`.

| ZACH plays | games won | Leviathan landed (won) | chars/game |
|---|---|---|---|
| zach-er (search, current) | 42/146 (29%) | 56 (33) | 5.0 |
| zach-erx (both) | 44/147 (30%) | 57 (33) | 5.2 |
| zach-erd (dig) | 42/144 (29%) | 52 (32) | 5.2 |
| zach-erb (board) | 42/146 (29%), move for move the same as zach-er | 56 (33) | 5.0 |
| mooo-er (no search) | 33/136 (24%) | 55 (29) | 4.6 |
| mooo-erx (no search, both) | 28/132 (21%) | 49 (21) | 4.9 |

Neither helps. Under search the nudges only reorder the candidates, and the search (value-model leaves) picks the
same moves; without search they make it slightly worse. The early board barely grows (+0.3 characters a game): the
list has few cheap characters to play. Left in as opt-in switches, off for `-er`.

## de-1 (2026-12-10, cloud): double-elimination tournament, tiered search

`bo3_league --double-elim --entries entries-de1.json --seed 700000`: 6 bots, Bo3 matches, seeded by quick3-allsearch
standings (1 STARSCREEN, 2 MATT, 3 ZACH, 4 CODY, 5 KRISTON, 6 MOOO). All search with the value model at the leaf and
the v5 policy model as instincts, in three tiers:

| Tier | Bots | Search |
|---|---|---|
| 1 | STARSCREEN, KRISTON | 96 rollouts, 6 candidates, 3 turns deep; fundamentals leaf weight 0.15/lore (was 0.05), KRISTON's principles 2.0 (was 1.0) |
| 2 | MOOO, ZACH | 36 rollouts, 6 candidates, 3 turns deep |
| 3 | CODY, MATT | 12 rollouts, 3 candidates, 1 turn deep |

Decks as quick3 (Detectives, Amethyst/Emerald RED, Amethyst/Ruby, Amethyst/Steel, Princess, Amber/Steel).
10 matches, 4 min. Champion ZACH (undefeated: 3v6 MOOO 2-1, semi MATT 2-1, final CODY 2-1, grand final MATT 2-0).
Placings: 1 ZACH, 2 MATT, 3 CODY, 4 STARSCREEN, 5-6 MOOO and KRISTON. Full log `de-1.txt`, games `de-1.jsonl`.
One run only: single Bo3 matches are noisy, so this is a snapshot, not a ranking.

## de-2 (2026-12-10, cloud): the same tournament with every deck rotated

`entries-de2.json`: same bots, tiers, weights, seeding and seed (700000) as de-1, but each bot takes the next seed's
de-1 deck, so no bot keeps its deck: STARSCREEN Amber/Steel, MATT Amethyst/Steel, ZACH Princess, CODY
Amethyst/Emerald RED, KRISTON Amethyst/Ruby, MOOO Detectives. 11 matches (grand final reset), 11 min.

Champion STARSCREEN: lost the grand final to ZACH 1-2, won the reset 2-1. Placings 1 STARSCREEN, 2 ZACH, 3 MATT,
4 CODY, 5-6 MOOO and KRISTON. Log `de-2.txt`, games `de-2.jsonl`.

| Deck | de-1 place (bot) | de-2 place (bot) |
|---|---|---|
| Amber/Steel | 2 (MATT) | 1 (STARSCREEN) |
| Amethyst/Steel | 1 (ZACH) | 3 (MATT) |
| Princess | 3 (CODY) | 2 (ZACH) |
| Detectives | 4 (STARSCREEN) | 5-6 (MOOO) |
| Amethyst/Emerald RED | 5-6 (KRISTON) | 4 (CODY) |
| Amethyst/Ruby | 5-6 (MOOO) | 5-6 (KRISTON) |

The same three decks (Amber/Steel, Amethyst/Steel, Princess) took 1st-3rd in both runs, whichever bot played them.
ZACH is the only bot in the top 2 both times. MOOO and KRISTON were out first both times, but both drew two of the
three weaker decks, so that doesn't separate bot from deck. Two single runs: a hint, not a measurement.

## de-3 (2026-12-10, cloud): new decks for the two weakest, tree search for one bot per tier

`entries-de3.json`: de-2 with the two weakest decks over de-1 + de-2 swapped out (Amethyst/Ruby won 2 of 10 games,
Amethyst/Emerald RED 5 of 15) for the two remaining non-Emerald/Ruby ink pairs: CODY Ruby/Steel (`ruby-steel`),
KRISTON Ruby/Sapphire (`ruby-sapphire`). One bot per tier switched to the Monte Carlo tree search (`algo=mcts`,
results/rust/mcts.md, halving root, 2-turn leaf playouts): KRISTON 300 walks, 3 turns, fundamentals leaf 0.15,
principles 2.0; MOOO 100 walks, 3 turns; CODY 30 walks, 3 candidates, 1 turn. Same seed (700000) and seeding.

Champion STARSCREEN (undefeated; grand final MOOO 2-1). Placings 1 STARSCREEN, 2 MOOO, 3 MATT, 4 ZACH, 5-6 CODY
and KRISTON. 10 matches, 6 min. Log `de-3.txt`, games `de-3.jsonl`.

- Same seed, decks and bots replay the same games: the matches
  between unchanged flat-search bots repeat de-2 exactly (MATT v ZACH, STARSCREEN v MATT), so only matches with a changed bot
  or deck carry new information.
- MOOO, on the same Detectives deck that went out first in de-2 with flat search, reached the grand final with the
  tree search: beat CODY 2-0, ZACH 2-1, MATT 2-0, lost to STARSCREEN 1-2 (ZACH 2-0 over him in round 1).
- KRISTON (tree search, Ruby/Sapphire) lost all four games; CODY (tree search, Ruby/Steel) beat KRISTON 2-0, lost
  to STARSCREEN and MOOO 0-2.

## de-4 (2026-12-10, cloud): de-3 on a new seed

Same entries as de-3 (`entries-de3.json`), seed 710000 so every game is new. 11 matches (grand final reset), 11 min.
Champion ZACH: lost round 1 to MOOO 1-2, won the losers' bracket (CODY 2-0, MATT 2-1, MOOO 2-0), then beat STARSCREEN 2-0 twice (grand final and reset).
Placings 1 ZACH, 2 STARSCREEN, 3 MOOO, 4 MATT, 5-6 CODY and KRISTON. Log `de-4.txt`, games `de-4.jsonl`.

- MOOO (tree search, Detectives) again made the top 3: beat ZACH 2-1 and MATT 2-0, lost to STARSCREEN 1-2 and ZACH 0-2.
- KRISTON (tree search, Ruby/Sapphire) went out first again (1-4 in games); CODY (tree search, Ruby/Steel) beat
  KRISTON 2-0 and lost to STARSCREEN and ZACH 0-2.

## de-5 (2026-12-10, cloud): tournament-proven decks only

`ruby-steel`, `ruby-sapphire` (de-3, de-4) and `amethyst-ruby` (de-1, de-2) are rules-review decks from
lorcana/decks.py REVIEW_DECKS (15 cards x4, "not tuned to win"), not tournament lists, so those finishes say little
about the bots. de-5 uses only decks with a recorded finish: STARSCREEN Amber/Steel (Worlds #6), MATT Amethyst/Steel
(CCQ Yakima winner), ZACH Princess Aggro (Worlds #3), CODY Emerald/Amethyst RED (DLC London #4), KRISTON
`amethyst-ruby-glasgow` (CCQ Glasgow #2), MOOO Detectives (Worlds #4). Same bots and tiers as de-3 (KRISTON, MOOO,
CODY on tree search). Seed 720000, 10 matches, 6 min. Log `de-5.txt`, games `de-5.jsonl`.

Champion STARSCREEN (undefeated, grand final MATT 2-1). Placings 1 STARSCREEN, 2 MATT, 3 ZACH, 4 KRISTON, 5-6 MOOO
and CODY. KRISTON on a real Amethyst/Ruby list beat CODY 2-0 and MOOO 2-0 and took ZACH to 3 games.

## de5x (2026-12-10, cloud): de-5 setup, 6 tournaments

`entries-de5.json` on seeds 720000 (de-5) and 730000-770000, two brackets at a time. Logs and games in `de5x/`,
totals in `de5x/summary.txt`.

| Bot | Search | Deck | Titles | Avg place | Matches | Games |
|---|---|---|---|---|---|---|
| STARSCREEN | tier 1 flat | Amber/Steel | 4 | 2.08 | 13-4 | 28-13 (68%) |
| ZACH | tier 2 flat | Princess | 2 | 2.42 | 18-8 | 42-21 (67%) |
| MOOO | tier 2 tree | Detectives | 0 | 3.67 | 9-12 | 22-29 (43%) |
| KRISTON | tier 1 tree | Amethyst/Ruby Glasgow | 0 | 3.83 | 11-12 | 27-28 (49%) |
| MATT | tier 3 flat | Amethyst/Steel | 0 | 4.25 | 4-12 | 12-27 (31%) |
| CODY | tier 3 tree | Emerald/Amethyst RED | 0 | 4.75 | 5-12 | 13-26 (33%) |

The two flat-search bots in tiers 1-2 won every title; the tier-3 bots finished last. Within a tier the flat bot
beat the tree bot head to head in tiers 1 and 2 (STARSCREEN 4-1 in matches over KRISTON, ZACH 7-1 over MOOO); in
tier 3 CODY led MATT 2-1. Each bot still has its own deck, so search and deck are not separated.

## de6plan (2026-12-10, cloud): plan-level search on for every bot

`entries-de6plan.json`: de5x entries with `plan=race/stabilize/develop/assemble/combo` added to every bot (bot/plan.rs
defaults: 16 rollouts per goal, weight 1.5). Two tournaments on the de5x seeds 720000 and 730000 (Hayden cut the
planned six to two), 12 and 17 min. Logs and games in `de6plan/`.

| Seed | No plan (de5x) | Plan on |
|---|---|---|
| 720000 | STARSCREEN, MATT, ZACH, KRISTON, MOOO/CODY | STARSCREEN, KRISTON, ZACH, MATT, MOOO/CODY |
| 730000 | ZACH, MOOO, KRISTON, CODY, STARSCREEN/MATT | ZACH, KRISTON, MOOO, CODY, STARSCREEN/MATT |

Games won over the two seeds, no plan -> plan: STARSCREEN 7-5 -> 7-6, ZACH 15-6 -> 17-8, MOOO 7-10 -> 5-9,
KRISTON 10-8 -> 15-10, MATT 6-9 -> 4-8, CODY 2-9 -> 2-9. KRISTON (tree search, Amethyst/Ruby) is the only bot that
moved: runner-up both times, beating STARSCREEN 2-0 in a winners' semi on seed 730000. Champions unchanged. Every bot
plans, so this is plan-for-all vs plan-for-none; it can't credit the plan to one bot.

## de-7half (2026-12-10, cloud): plans for half the bots

`entries-de7half.json`: de5x entries, plan-level search (all five goals) on for one bot per tier (STARSCREEN, MOOO,
MATT) and off for the others (KRISTON, ZACH, CODY). Seed 780000, 10 matches, 12 min. Log `de-7half.txt`, games
`de-7half.jsonl`.

Champion ZACH (no plan; undefeated, 8-2 in games: MOOO 2-0, MATT 2-1, STARSCREEN 2-0 and 2-1). Placings 1 ZACH,
2 STARSCREEN (plan), 3 KRISTON, 4 MOOO (plan), 5-6 CODY and MATT (plan). Games: planners 10-13, non-planners 15-12.

## de-8swap (2026-12-10, cloud): de-7half with decks swapped inside each tier

`entries-de8swap.json`: same bots, plans (STARSCREEN, MOOO, MATT) and seed (780000) as de-7half, decks swapped
between the two bots of each tier: STARSCREEN <-> KRISTON (Amber/Steel, Amethyst/Ruby Glasgow), MOOO <-> ZACH
(Princess, Detectives), MATT <-> CODY (Amethyst/Steel, RED). 11 matches (grand-final reset), 33 min.

Champion KRISTON (lost round 1 to CODY, won the losers' bracket, then beat MOOO 2-1 twice). Placings 1 KRISTON,
2 MOOO, 3 STARSCREEN, 4 CODY, 5-6 ZACH and MATT. Log `de-8swap.txt`, games `de-8swap.jsonl`.

| Tier | de-7half (games) | de-8swap (games) |
|---|---|---|
| 1 | STARSCREEN plan, Amber/Steel 5-4 (2nd); KRISTON Am/Ruby 4-6 (3rd) | STARSCREEN plan, Am/Ruby 2-5 (3rd); KRISTON Amber/Steel 8-4 (1st) |
| 2 | ZACH Princess 8-2 (1st); MOOO plan, Detectives 3-5 (4th) | MOOO plan, Princess 7-3 (2nd); ZACH Detectives 1-4 (5-6) |
| 3 | MATT plan, Am/Steel 2-4; CODY RED 3-4 | MATT plan, RED 1-4; CODY Am/Steel 6-5 (4th) |

In every tier the better result followed the deck, not the plan: the bot on Amber/Steel, Princess and
Amethyst/Steel did better both times, planner or not, and the tier-1 and tier-2 head-to-heads flipped with the decks
(STARSCREEN 2-0 KRISTON, then KRISTON 2-0 STARSCREEN; ZACH 2-0 MOOO, then MOOO 2-0 ZACH). Planners' games:
10-13 and 10-12; non-planners 15-12 and 15-13. No sign of a plan edge at this sample size.

## ks-1 (2026-12-10, cloud): STARSCREEN v KRISTON on the two newest proven decks

`entries-ks1.json`: one Bo3, de-7half bot settings (STARSCREEN flat tier-1 search with plan, KRISTON tree search
without), STARSCREEN on `amber-amethyst-glasgow` (CCQ Glasgow winner), KRISTON on `emerald-steel-mexico` (CCQ México
5th), seed 790000, 3 min. KRISTON won 2-1: game 1 KRISTON 20-7 (17 turns), game 2 STARSCREEN 21-16 (21 turns),
game 3 KRISTON 20-1 (15 turns).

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

## er-data-2000 (2026-12-10, cloud, 4 threads): non-search Emerald/Ruby dataset

`bo3_league --entries entries-er-data.json --focus ER --rounds 190 --seed 900000 --threads 4`: `mooo-er` (no search)
on emerald-ruby-worlds against five non-search opponents (MOOO on amethyst-steel-ccq, circle-of-life-worlds and
amethyst-ruby, CODY on princess-aggro-worlds, MATT on amber-steel-worlds). 950 Bo3 matches, 2186 games, 0 draws,
22 s. Games (with the per-seat `moves` logs) in `er-data-2000.jsonl`, standings in `er-data-2000.txt`.

| Opponent deck | Games | E/R win | Leviathan landed | Win with it | Win without |
|---|---|---|---|---|---|
| circle-of-life-worlds | 422 | 14% | 37% | 35% | 3% |
| amethyst-steel-ccq | 426 | 14% | 28% | 46% | 1% |
| princess-aggro-worlds | 418 | 11% | 20% | 50% | 1% |
| amethyst-ruby | 439 | 26% | 44% | 48% | 8% |
| amber-steel-worlds | 481 | 54% | 46% | 86% | 27% |
| total | 2186 | 25% | 35% | 56% | 7% |

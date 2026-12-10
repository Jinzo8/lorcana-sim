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

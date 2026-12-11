# SEGHER: a bot for control decks (2026-12-11)

Hayden: "develop a specific bot to just play control ... name it SEGHER". Background: `results/aggro-gap` found the
sim's aggro dominance is a control-piloting gap (control v non-control matchups 16-24 points worse than among
people).

`segher` (rust/src/bot/roster.rs `segher_search`): MOOO's instincts under the roster search (`default_search`: 3
turns deep, value-model leaf) with **turn lines** on and **96 rollouts** a decision instead of 36. Turn lines
(bot/lines.rs, PR 181) add multi-move set-up + payoff lines (Malicious then To Wither a Flower, a ping then a
challenge, ...) as extra search candidates played out whole in their rollouts, and keep the best line's cards out
of the inkwell. Everything else (ink, mulligan, effect choices) is MOOO's, including the learned mulligan.

## Bench

`tools/segher_bench.py HERO mooo 10 SEED`: the hero pilots Circle of Life and Emerald/Amethyst against Amber/Steel,
Princess Aggro, Emerald/Steel and Detectives piloted by plain `mooo`; 10 deals per pairing, both seats, each seat
going first once: 320 games. `tools/segher_paired.py` compares runs game by game (same deals). Games in `games/`.

Sweep (seed 400000, main at c31a1d6), hero win rate and paired difference vs `mooo+search`:

| hero | win % | paired vs mooo+search |
|---|---|---|
| `mooo+search` | 38.4 | |
| `mooo+search:lines=true,sims=96` | **45.6** | +7.2 |
| `mooo+search:lines=true,sims=192` | 44.4 | +6.0 |
| `zach+search:lines=true` (96 rollouts, ZACH's prior) | 43.8 | +5.3 ± 2.8 |
| `mooo+search:lines=true` (36 rollouts) | 41.6 | +3.1 ± 2.6 |
| `mooo+search:lines=true,hold=0` | 40.0 | +1.6 ± 2.1 |
| `mooo+search:sims=192` | 40.0 | +1.6 ± 2.0 |
| `mooo-nodeep+search`, `:prior=0`, `:cands=10`, `mooo-notes+search` | 38.4 | 0.0 |
| `mooo+search:plan=race/stabilize/develop` | 37.5 | -0.9 ± 2.1 |
| `mooo+search:leaf=value_noctl` | 37.5 | -0.9 ± 2.1 |
| `mooo+search:depth=5` | 37.2 | -1.2 ± 2.1 |
| `mooo+search:depth=2` | 35.6 | -2.8 ± 2.2 |
| `zach` (ZACH's settings, no lines) | 34.7 | -3.8 ± 2.1 |
| `mooo+search+cfg:mull_model=0` (old mulligan) | 33.4 | -5.0 ± 3.1 |
| `mooo+search:leaf_deep=1` | 27.2 | -11.2 ± 2.3 |

Lines are what helps; they need the extra rollouts (36 per decision is spread too thin once lines join the
candidates). ZACH, the league's best entry, is worse than `mooo+search` on control decks.

## Confirmation on fresh deals (seed 600000, main at aab87e6 with SEGHER)

| hero | win % | paired vs mooo+search |
|---|---|---|
| `mooo+search` | 39.4 | |
| `segher` | **47.8** | **+8.4 ± 2.7** |
| `segher+cfg:hand_ink=16,hand_mull=0.05` (PR 232's hand-aware ink and mulligan; SEGHER's default since Hayden's call, 2026-12-11) | 50.3 | +10.9 ± 3.2 (+2.5 ± 3.1 over `segher`) |

Per matchup (both runs pooled, ~80 games a cell, ±6): SEGHER's Circle of Life is near 50% against Amber/Steel,
Princess and Detectives (people: 47%, 51%, 50%); Emerald/Amethyst ~48% v Amber/Steel (people 38%) but ~35% v
Detectives (people 43%). The gap to the human matchup table is mostly closed for Circle of Life.

Caveats: the field is piloted by plain `mooo` (searching Amber/Steel takes minutes a game on this box), so the
numbers are against a weaker opponent than `mooo+search`; SEGHER on aggro or midrange decks is untested; the
hand-aware options' +2.5 is within noise. SEGHER costs ~2.7x `mooo+search` per decision (96 vs 36 rollouts plus
the lines).

## Against searching aggro (seed 700000, SEGHER with the hand-aware ink and mulligan)

`tools/segher_bench_aggro.py HERO mooo+search 10 700000`: Circle of Life and Emerald/Amethyst against Amber/Steel,
Princess Aggro and Emerald/Steel piloted by `mooo+search`, 240 games.

| hero on control | win % | paired |
|---|---|---|
| `mooo+search` | 27.5 | |
| `segher` | **37.9** | **+10.4 ± 3.6** |

Per matchup (40 games a cell, ±8; people from duels.ink): Circle v Amber/Steel 25 -> 48 (people 47), Circle v
Princess 28 -> 48 (people 51), Circle v Emerald/Steel 50 -> 55; Emerald/Amethyst v Amber/Steel 30 -> 35 (people 38),
v Princess 28 -> 28 (people 43), v Emerald/Steel 5 -> 15. Circle of Life now plays aggro at the human level;
Emerald/Amethyst is still well short against Princess and Emerald/Steel. On the play 31 -> 42%, on the draw 24 ->
34%.

# 6 league seasons (seeds 1, 2, 3, 4, 5, 6)

## Champions

| season seed | champion | runner-up | final | regular-season #1 |
|---|---|---|---|---|
| 1 | **ZACH** (3) | KRISTON-MCTS (1) | 4-1 | KRISTON-MCTS (24-6-0) |
| 2 | **MATT-CLASSIC** (3) | STARSCREEN (4) | 4-2 | ZACH (24-6-0) |
| 3 | **ZACH** (2) | MOOO-PLAN (8) | 4-2 | MOOO-TURNPLAN (24-6-0) |
| 4 | **STARSCREEN** (6) | MATT (5) | 4-1 | ZACH (21-9-0) |
| 5 | **ZACH** (1) | STARSCREEN (2) | 4-1 | ZACH (23-7-0) |
| 6 | **ZACH** (1) | MATT-CLASSIC (3) | 4-3 | ZACH (24-6-0) |

## Per entry, pooled over seasons

Each entry keeps its deck every season, so a bot's line is also its deck's line.

| entry | bot | deck | titles | finals | semis | playoffs | reg. W-L-D | reg. win % | ranks by season | mean rank | playoff series W-L | playoff games W-L |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| **ZACH** | `zach` | amber-steel-worlds | 4 | 4 | 6 | 6 | 134-46-0 | 74.4 ± 3.3 | 3 1 2 1 1 1 | 1.5 | 14-2 | 61-24 |
| **STARSCREEN** | `starscreen` | detectives-worlds | 1 | 3 | 3 | 5 | 111-69-0 | 61.7 ± 3.6 | 4 4 11 6 2 2 | 4.8 | 7-4 | 37-27 |
| **MATT-CLASSIC** | `matt-classic+search` | princess-aggro-worlds | 1 | 2 | 4 | 5 | 112-68-0 | 62.2 ± 3.6 | 10 3 3 2 4 3 | 4.2 | 7-4 | 37-30 |
| **KRISTON-MCTS** | `kriston+search:algo=mcts,iters=100` | merida-ink-inc-5k | 0 | 1 | 1 | 4 | 99-81-0 | 55.0 ± 3.7 | 1 15 5 3 14 8 | 7.7 | 2-4 | 14-21 |
| **MATT** | `matt` | amber-amethyst-glasgow | 0 | 1 | 3 | 5 | 90-90-0 | 50.0 ± 3.7 | 12 7 6 5 7 7 | 7.3 | 4-5 | 25-30 |
| **MOOO-PLAN** | `mooo+search:plan=race/stabilize/develop` | amethyst-ruby-glasgow | 0 | 1 | 1 | 3 | 85-95-0 | 47.2 ± 3.7 | 6 16 8 11 11 6 | 9.7 | 2-3 | 12-18 |
| **MOOO-TURNPLAN** | `mooo+turnplan+search` | emerald-steel-mexico | 0 | 0 | 3 | 6 | 109-71-0 | 60.6 ± 3.6 | 5 6 1 4 5 5 | 4.3 | 3-6 | 26-31 |
| **MOOO-RACE** | `mooo-race+search` | mickey-minnie-glasgow | 0 | 0 | 3 | 4 | 97-83-0 | 53.9 ± 3.7 | 2 11 4 7 3 13 | 6.7 | 3-4 | 18-22 |
| **MOOO-LINES** | `mooo+search:lines=true` | circle-of-life-worlds | 0 | 0 | 0 | 2 | 88-92-0 | 48.9 ± 3.7 | 8 2 9 14 9 11 | 8.8 | 0-2 | 4-8 |
| **ZACH-MCTS** | `zach+search:algo=mcts,iters=300` | steelsong-barcelona | 0 | 0 | 0 | 1 | 82-98-0 | 45.6 ± 3.7 | 11 8 12 10 12 10 | 10.5 | 0-1 | 0-4 |
| **CODY-CLASSIC** | `cody-classic+search` | amethyst-steel-ccq | 0 | 0 | 0 | 2 | 81-99-0 | 45.0 ± 3.7 | 13 5 10 12 8 12 | 10.0 | 0-2 | 2-8 |
| **MOOO-MCTS** | `mooo+search:algo=mcts,iters=100` | emerald-amethyst-red | 0 | 0 | 0 | 2 | 79-101-0 | 43.9 ± 3.7 | 7 10 14 13 15 4 | 10.5 | 0-2 | 3-8 |
| **CODY** | `cody` | princesses-barcelona | 0 | 0 | 0 | 1 | 75-105-0 | 41.7 ± 3.7 | 15 9 13 9 6 14 | 11.0 | 0-1 | 2-4 |
| **MOOO-GUESS** | `mooo+search:guess=model` | amber-emerald-songs-barcelona | 0 | 0 | 0 | 1 | 70-110-0 | 38.9 ± 3.6 | 14 12 15 8 10 16 | 12.5 | 0-1 | 0-4 |
| **MOOO-MCTS-PUCT** | `mooo+search:algo=mcts,iters=100,root=puct` | shere-khan-top-deck-keep | 0 | 0 | 0 | 1 | 66-114-0 | 36.7 ± 3.6 | 9 14 7 16 16 15 | 12.8 | 0-1 | 2-4 |
| **MOOO** | `mooo+search` | amber-ruby-actions-glasgow | 0 | 0 | 0 | 0 | 62-118-0 | 34.4 ± 3.5 | 16 13 16 15 13 9 | 13.7 | 0-0 | 0-0 |

Going first won 808 of 1440 regular-season games (56.1%) and 143 of 243 playoff games.
Rank agreement between seasons (Spearman, mean of 15 pairs): 0.45 (1 = same order every season, 0 = unrelated).

## Head to head (all games, row's score / games)

| | ZACH | STARSCRE | MATT-CLA | KRISTON- | MATT | MOOO-PLA | MOOO-TUR | MOOO-RAC | MOOO-LIN | ZACH-MCT | CODY-CLA | MOOO-MCT | CODY | MOOO-GUE | MOOO-MCT | MOOO |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| **ZACH** |  | 16/24 | 14/24 | 16/22 | 12/18 | 16/23 | 19/23 | 12/16 | 7/12 | 15/16 | 11/17 | 6/12 | 10/12 | 16/16 | 13/18 | 12/12 |
| **STARSCREEN** | 8/24 |  | 12/24 | 12/18 | 16/28 | 9/12 | 9/19 | 12/18 | 8/12 | 7/12 | 12/17 | 7/12 | 10/12 | 6/12 | 9/12 | 11/12 |
| **MATT-CLASSIC** | 10/24 | 12/24 |  | 9/12 | 18/32 | 9/17 | 12/25 | 11/17 | 7/12 | 10/12 | 7/12 | 10/12 | 9/12 | 7/12 | 8/12 | 10/12 |
| **KRISTON-MCTS** | 6/22 | 6/18 | 3/12 |  | 9/12 | 8/12 | 9/19 | 6/18 | 14/18 | 6/12 | 11/12 | 6/12 | 5/12 | 8/12 | 10/12 | 6/12 |
| **MATT** | 6/18 | 12/28 | 14/32 | 3/12 |  | 5/12 | 10/19 | 3/12 | 12/18 | 8/12 | 8/12 | 4/12 | 10/12 | 8/12 | 6/12 | 6/12 |
| **MOOO-PLAN** | 7/23 | 3/12 | 8/17 | 4/12 | 7/12 |  | 7/19 | 10/19 | 6/12 | 3/12 | 6/12 | 7/12 | 11/12 | 7/12 | 7/12 | 4/12 |
| **MOOO-TURNPLAN** | 4/23 | 10/19 | 13/25 | 10/19 | 9/19 | 12/19 |  | 10/12 | 8/12 | 8/12 | 8/12 | 11/17 | 7/12 | 7/12 | 9/12 | 9/12 |
| **MOOO-RACE** | 4/16 | 6/18 | 6/17 | 12/18 | 9/12 | 9/19 | 2/12 |  | 5/12 | 6/12 | 8/12 | 15/18 | 13/18 | 6/12 | 3/12 | 11/12 |
| **MOOO-LINES** | 5/12 | 4/12 | 5/12 | 4/18 | 6/18 | 6/12 | 4/12 | 7/12 |  | 7/12 | 5/12 | 5/12 | 8/12 | 8/12 | 10/12 | 8/12 |
| **ZACH-MCTS** | 1/16 | 5/12 | 2/12 | 6/12 | 4/12 | 9/12 | 4/12 | 6/12 | 5/12 |  | 6/12 | 8/12 | 2/12 | 10/12 | 7/12 | 7/12 |
| **CODY-CLASSIC** | 6/17 | 5/17 | 5/12 | 1/12 | 4/12 | 6/12 | 4/12 | 4/12 | 7/12 | 6/12 |  | 7/12 | 4/12 | 10/12 | 10/12 | 4/12 |
| **MOOO-MCTS** | 6/12 | 5/12 | 2/12 | 6/12 | 8/12 | 5/12 | 6/17 | 3/18 | 7/12 | 4/12 | 5/12 |  | 4/12 | 5/12 | 6/12 | 10/12 |
| **CODY** | 2/12 | 2/12 | 3/12 | 7/12 | 2/12 | 1/12 | 5/12 | 5/18 | 4/12 | 10/12 | 8/12 | 8/12 |  | 7/12 | 7/12 | 6/12 |
| **MOOO-GUESS** | 0/16 | 6/12 | 5/12 | 4/12 | 4/12 | 5/12 | 5/12 | 6/12 | 4/12 | 2/12 | 2/12 | 7/12 | 5/12 |  | 5/12 | 10/12 |
| **MOOO-MCTS-PUCT** | 5/18 | 3/12 | 4/12 | 2/12 | 6/12 | 5/12 | 3/12 | 9/12 | 2/12 | 5/12 | 2/12 | 6/12 | 5/12 | 7/12 |  | 4/12 |
| **MOOO** | 0/12 | 1/12 | 2/12 | 6/12 | 6/12 | 8/12 | 3/12 | 1/12 | 4/12 | 5/12 | 8/12 | 2/12 | 6/12 | 2/12 | 8/12 |  |

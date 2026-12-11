# 5 league seasons (seeds 2, 3, 4, 5, 6)

## Champions

| season seed | champion | runner-up | final | regular-season #1 |
|---|---|---|---|---|
| 2 | **MATT-CLASSIC** (3) | STARSCREEN (4) | 4-2 | ZACH (24-6-0) |
| 3 | **ZACH** (2) | MOOO-PLAN (8) | 4-2 | MOOO-TURNPLAN (24-6-0) |
| 4 | **STARSCREEN** (6) | MATT (5) | 4-1 | ZACH (21-9-0) |
| 5 | **ZACH** (1) | STARSCREEN (2) | 4-1 | ZACH (23-7-0) |
| 6 | **ZACH** (1) | MATT-CLASSIC (3) | 4-3 | ZACH (24-6-0) |

## Per entry, pooled over seasons

Each entry keeps its deck every season, so a bot's line is also its deck's line.

| entry | bot | deck | titles | finals | semis | playoffs | reg. W-L-D | reg. win % | ranks by season | mean rank | playoff series W-L | playoff games W-L |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| **ZACH** | `zach` | amber-steel-worlds | 3 | 3 | 5 | 5 | 114-36-0 | 76.0 ± 3.5 | 1 2 1 1 1 | 1.2 | 11-2 | 49-22 |
| **STARSCREEN** | `starscreen` | detectives-worlds | 1 | 3 | 3 | 4 | 91-59-0 | 60.7 ± 4.0 | 4 11 6 2 2 | 5.0 | 7-3 | 34-23 |
| **MATT-CLASSIC** | `matt-classic+search` | princess-aggro-worlds | 1 | 2 | 4 | 5 | 98-52-0 | 65.3 ± 3.9 | 3 3 2 4 3 | 3.0 | 7-4 | 37-30 |
| **MATT** | `matt` | amber-amethyst-glasgow | 0 | 1 | 3 | 5 | 78-72-0 | 52.0 ± 4.1 | 7 6 5 7 7 | 6.4 | 4-5 | 25-30 |
| **MOOO-PLAN** | `mooo+search:plan=race/stabilize/develop` | amethyst-ruby-glasgow | 0 | 1 | 1 | 2 | 67-83-0 | 44.7 ± 4.1 | 16 8 11 11 6 | 10.4 | 2-2 | 11-14 |
| **MOOO-TURNPLAN** | `mooo+turnplan+search` | emerald-steel-mexico | 0 | 0 | 2 | 5 | 90-60-0 | 60.0 ± 4.0 | 6 1 4 5 5 | 4.2 | 2-5 | 19-24 |
| **MOOO-RACE** | `mooo-race+search` | mickey-minnie-glasgow | 0 | 0 | 2 | 3 | 77-73-0 | 51.3 ± 4.1 | 11 4 7 3 13 | 7.6 | 2-3 | 14-16 |
| **KRISTON-MCTS** | `kriston+search:algo=mcts,iters=100` | merida-ink-inc-5k | 0 | 0 | 0 | 3 | 75-75-0 | 50.0 ± 4.1 | 15 5 3 14 8 | 9.0 | 0-3 | 5-12 |
| **MOOO-LINES** | `mooo+search:lines=true` | circle-of-life-worlds | 0 | 0 | 0 | 1 | 73-77-0 | 48.7 ± 4.1 | 2 9 14 9 11 | 9.0 | 0-1 | 2-4 |
| **CODY-CLASSIC** | `cody-classic+search` | amethyst-steel-ccq | 0 | 0 | 0 | 2 | 70-80-0 | 46.7 ± 4.1 | 5 10 12 8 12 | 9.4 | 0-2 | 2-8 |
| **ZACH-MCTS** | `zach+search:algo=mcts,iters=300` | steelsong-barcelona | 0 | 0 | 0 | 1 | 69-81-0 | 46.0 ± 4.1 | 8 12 10 12 10 | 10.4 | 0-1 | 0-4 |
| **CODY** | `cody` | princesses-barcelona | 0 | 0 | 0 | 1 | 66-84-0 | 44.0 ± 4.1 | 9 13 9 6 14 | 10.2 | 0-1 | 2-4 |
| **MOOO-MCTS** | `mooo+search:algo=mcts,iters=100` | emerald-amethyst-red | 0 | 0 | 0 | 1 | 64-86-0 | 42.7 ± 4.0 | 10 14 13 15 4 | 11.2 | 0-1 | 1-4 |
| **MOOO-GUESS** | `mooo+search:guess=model` | amber-emerald-songs-barcelona | 0 | 0 | 0 | 1 | 60-90-0 | 40.0 ± 4.0 | 12 15 8 10 16 | 12.2 | 0-1 | 0-4 |
| **MOOO** | `mooo+search` | amber-ruby-actions-glasgow | 0 | 0 | 0 | 0 | 57-93-0 | 38.0 ± 4.0 | 13 16 15 13 9 | 13.2 | 0-0 | 0-0 |
| **MOOO-MCTS-PUCT** | `mooo+search:algo=mcts,iters=100,root=puct` | shere-khan-top-deck-keep | 0 | 0 | 0 | 1 | 51-99-0 | 34.0 ± 3.9 | 14 7 16 16 15 | 13.6 | 0-1 | 2-4 |

Going first won 672 of 1200 regular-season games (56.0%) and 125 of 203 playoff games.
Rank agreement between seasons (Spearman, mean of 10 pairs): 0.49 (1 = same order every season, 0 = unrelated).

## Head to head (all games, row's score / games)

| | ZACH | STARSCRE | MATT-CLA | MATT | MOOO-PLA | MOOO-TUR | MOOO-RAC | KRISTON- | MOOO-LIN | CODY-CLA | ZACH-MCT | CODY | MOOO-MCT | MOOO-GUE | MOOO | MOOO-MCT |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| **ZACH** |  | 14/22 | 12/22 | 10/16 | 11/16 | 17/21 | 8/10 | 11/15 | 7/10 | 11/15 | 13/14 | 8/10 | 5/10 | 14/14 | 10/10 | 12/16 |
| **STARSCREEN** | 8/22 |  | 10/22 | 15/26 | 7/10 | 5/10 | 11/16 | 10/16 | 7/10 | 11/15 | 5/10 | 8/10 | 6/10 | 6/10 | 9/10 | 7/10 |
| **MATT-CLASSIC** | 10/22 | 12/22 |  | 18/30 | 8/15 | 12/23 | 11/15 | 9/10 | 7/10 | 5/10 | 8/10 | 7/10 | 8/10 | 5/10 | 8/10 | 7/10 |
| **MATT** | 6/16 | 11/26 | 12/30 |  | 5/10 | 9/17 | 3/10 | 3/10 | 11/16 | 7/10 | 7/10 | 8/10 | 4/10 | 6/10 | 5/10 | 6/10 |
| **MOOO-PLAN** | 5/16 | 3/10 | 7/15 | 5/10 |  | 6/17 | 8/17 | 4/10 | 5/10 | 4/10 | 2/10 | 9/10 | 5/10 | 7/10 | 2/10 | 6/10 |
| **MOOO-TURNPLAN** | 4/21 | 5/10 | 11/23 | 8/17 | 11/17 |  | 10/10 | 6/10 | 6/10 | 6/10 | 7/10 | 6/10 | 9/15 | 5/10 | 7/10 | 8/10 |
| **MOOO-RACE** | 2/10 | 5/16 | 4/15 | 7/10 | 9/17 | 0/10 |  | 12/16 | 3/10 | 6/10 | 4/10 | 13/16 | 9/10 | 6/10 | 9/10 | 2/10 |
| **KRISTON-MCTS** | 4/15 | 6/16 | 1/10 | 7/10 | 6/10 | 4/10 | 4/16 |  | 8/10 | 9/10 | 5/10 | 3/10 | 5/10 | 6/10 | 4/10 | 8/10 |
| **MOOO-LINES** | 3/10 | 3/10 | 3/10 | 5/16 | 5/10 | 4/10 | 7/10 | 2/10 |  | 4/10 | 5/10 | 7/10 | 5/10 | 7/10 | 7/10 | 8/10 |
| **CODY-CLASSIC** | 4/15 | 4/15 | 5/10 | 3/10 | 6/10 | 4/10 | 4/10 | 1/10 | 6/10 |  | 6/10 | 3/10 | 7/10 | 8/10 | 3/10 | 8/10 |
| **ZACH-MCTS** | 1/14 | 5/10 | 2/10 | 3/10 | 8/10 | 3/10 | 6/10 | 5/10 | 5/10 | 4/10 |  | 2/10 | 6/10 | 8/10 | 5/10 | 6/10 |
| **CODY** | 2/10 | 2/10 | 3/10 | 2/10 | 1/10 | 4/10 | 3/16 | 7/10 | 3/10 | 7/10 | 8/10 |  | 8/10 | 6/10 | 5/10 | 7/10 |
| **MOOO-MCTS** | 5/10 | 4/10 | 2/10 | 6/10 | 5/10 | 6/15 | 1/10 | 5/10 | 5/10 | 3/10 | 4/10 | 2/10 |  | 4/10 | 8/10 | 5/10 |
| **MOOO-GUESS** | 0/14 | 4/10 | 5/10 | 4/10 | 3/10 | 5/10 | 4/10 | 4/10 | 3/10 | 2/10 | 2/10 | 4/10 | 6/10 |  | 9/10 | 5/10 |
| **MOOO** | 0/10 | 1/10 | 2/10 | 5/10 | 8/10 | 3/10 | 1/10 | 6/10 | 3/10 | 7/10 | 5/10 | 5/10 | 2/10 | 1/10 |  | 8/10 |
| **MOOO-MCTS-PUCT** | 4/16 | 3/10 | 3/10 | 4/10 | 4/10 | 2/10 | 8/10 | 2/10 | 2/10 | 2/10 | 4/10 | 3/10 | 5/10 | 5/10 | 2/10 |  |

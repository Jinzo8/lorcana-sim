Overlay = `overlay:mooo+search` (rust/src/overlay/bench.rs). 288 games per opponent, seed 9100, bot_league duplicate deals. Ladder #1 when run: search-main-1211 (`mooo+search`, 1803).

| Opponent | Overlay win rate (95%) | Going first | Going second | Plain search bot | Overlay - plain (paired) |
| --- | --- | --- | --- | --- | --- |
| mooo+search | **46.5% ± 5.8** | 75/144 | 59/144 | 50.0% ± 5.8 | -3.5 ± 5.5 |
| cody | **46.5% ± 5.8** | 77/144 | 57/144 | 47.2% ± 5.8 | -0.7 ± 5.5 |
| mooo-v4 | **69.4% ± 5.3** | 110/144 | 90/144 | 71.9% ± 5.2 | -2.4 ± 4.8 |

Info-first changed the overlay's move in 573 of 10433 decisions vs mooo+search, 566 of 10233 decisions vs cody, 615 of 10392 decisions vs mooo-v4.

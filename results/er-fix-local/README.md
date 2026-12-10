# Emerald/Ruby pilot tests on fixed deals (run on Hayden's PC, 2026-12-10)

Same 180 deals for every pilot: E/R (`emerald-ruby-worlds`, list unchanged) in seat 0 against CODY on
`princess-aggro-worlds`, KRISTON (`kriston+search:leaf=value`) on `circle-of-life-worlds` and MOOO
(`mooo+search:leaf=value`) on `amethyst-ruby`, 60 deals each (seeds 7000000+, first player alternates).
Jobs and results are `rust/target/release/games` input / output (`games_lev` for the 9b8 files, which adds
`lev_turn`). `bash summarize.sh <results>` prints wins per pilot and opponent. The games are deterministic: the
9b8f2f9 re-run of the baseline reproduced `results.jsonl` game for game.

| file | build | pilots |
|---|---|---|
| results.jsonl | 63da520 | baseline: starscreen, mooo+search:leaf=value, cody |
| results-nosearch.jsonl | local plan (not on the branch) | mooo, mooo-er (no search) |
| results-er.jsonl | local plan (not on the branch) | starscreen-er, mooo-er+search |
| results-er-pushed.jsonl | 8c2606e | starscreen-er, mooo-er+search |
| results-8c-nosearch.jsonl | 8c2606e | mooo-er (no search) |
| results-fd3.jsonl | fd3eec9 | starscreen-er, mooo-er+search, mooo-er |
| results-9b8.jsonl, results-9b8-lev.jsonl | 9b8f2f9 | starscreen-er (leaf_combo 0.1 / 0.3 / 0.03), mooo-er+search, baseline re-run |

## E/R wins out of 180

| pilot | baseline | local plan | 8c2606e | fd3eec9 | 9b8f2f9 |
|---|---|---|---|---|---|
| STARSCREEN (search) | 36 | 30 | 32 | 27 | 31 (lc 0.1), 26 (0.3), 26 (0.03) |
| MOOO + search | 34 | 29 | 30 | 31 | 33 |
| MOOO, no search | 16 | 25 | 21 | 21 | - |

Same-deal flips against the baseline: every search version loses more deals than it gains (STARSCREEN -> 9b8f2f9
starscreen-er: +17 / -22); MOOO without search -> mooo-er gains (+13..16 / -7..9).

## The Leviathan (9b8f2f9 run, `lev_turn`)

| pilot | lands | wins when it lands | wins when it doesn't |
|---|---|---|---|
| STARSCREEN baseline | 49 / 180 | 29 / 49 | 7 / 131 |
| starscreen-er lc 0.1 | 56 / 180 | 29 / 56 | 2 / 124 |
| starscreen-er lc 0.3 | 60 / 180 | 24 / 60 | 2 / 120 |
| MOOO+search baseline | 48 / 180 | 28 / 48 | 6 / 132 |
| mooo-er+search lc 0.1 | 63 / 180 | 30 / 63 | 3 / 117 |

E/R wins about half its games when The Leviathan lands and 2-5% when it doesn't. The plan lands it more often but
converts fewer of those games, and it almost never lands by game turn 9 (2-4 games in 180). Conclusion: the -er plan
helps the bots without search; for the search bots (STARSCREEN) no version beat plain search on these deals.

Tools: `rust/src/bin/erlog.rs` (readable decision log for any roster bot), `rust/src/bin/games_lev.rs`.

Also from this session, in `results/bo3-league/`: `run-10.*` (10-round league, seed 600000, ZACH on 96
playouts, 150 matches) and `run-10-fastzach.*` (same seed, ZACH on the default 36-playout search via
`entries-fastzach.json`; ZACH 43-7 in matches vs 40-10, games about 2.7x faster).

# Overlay vs the ladder's best bots (2026-12-11)

Re-run: `python tools/overlay_bench.py --opp mooo+search --opp cody --opp mooo-v4 --games 288 --tag 2026-12-11`
(about 2 hours on 4 cores; with no `--opp` it plays the ladder's #1 from results/ladder/LADDER.md). The script writes
the raw table to `table.md`.

**The overlay** is the move the overlay suggests, from main's Rust overlay code (`rust/src/overlay/line.rs`
`search_line_ex`, which also serves `rust/src/bin/advise.rs`, after PRs 173, 184 and 250). That is MOOO + search
with ink search, then the turn planned in information-first order, and the plan's first move played. Each move is
a fresh overlay call on a redealt copy of the game (`rust/src/overlay/bench.rs`), so it never sees hidden cards and
keeps nothing between calls, as in live play. Mulligans and effect choices come from MOOO + search; in live play
the person makes those, with the overlay's mulligan advice. The Day Camp Judy fix only changes the Python fallback,
and PR 184 only changes what the overlay shows, so neither changes these moves.

**Opponents**: the ladder's #1 and #2 (search-main-1211 = `mooo+search`, 1803 when run; cody-6 = `cody`; built at
today's main), and MOOO v4 for the earlier numbers. There are 288 games for each, on bot_league's duplicate deals
(seed 9100, the 8-deck pool's pairings and mirrors, each side in both seats and going first and second). The plain
`mooo+search` bot played the same 288 deals against each opponent, so "Overlay - plain" is paired game for game.

| Opponent | Overlay win rate (95%) | Going first | Going second | Plain MOOO + search | Overlay - plain (paired) |
| --- | --- | --- | --- | --- | --- |
| MOOO + search (ladder #1) | **46.5% ± 5.8** | 75/144 | 59/144 | 50.0% ± 5.8 | -3.5 ± 5.5 |
| CODY (ladder #2) | **46.5% ± 5.8** | 77/144 | 57/144 | 47.2% ± 5.8 | -0.7 ± 5.5 |
| MOOO v4 | **69.4% ± 5.3** | 110/144 | 90/144 | 71.9% ± 5.2 | -2.4 ± 4.8 |

- Against MOOO v4 the overlay matches the earlier test (results/advisor-rust, 96 deals: MOOO + search 69.8%). On
  those same first 96 deals today it won 70/96, and the plain bot won 65/96.
- Against the ladder's best it is close to an even match: 46.5% against MOOO + search, its own engine, and 46.5%
  against CODY.
- The overlay's extras (information first, ink search) change the move in about 5.5% of decisions (573 of 10,433
  vs MOOO + search). Over all 864 paired games they cost **-2.2 ± 3.0** points, which is not significant but leans
  negative. That matches results/info-first, where the same idea cost the search bot about 3 points. They are there
  for people, who see the whole plan and play the turn themselves, so a bot-only test can't show their value.
- A first run earlier today, on PR 173's version of the code before PR 250, gave 49.3% / 46.9% / 69.8% (paired
  -0.7 / -0.3 / -2.1). So today's main plays at the same strength.
- Python Optimus (the fallback) was not re-run: it can only play the Python bots, so it can't face the Rust ladder.
  Its earlier number vs MOOO v4 was 60.4% on 96 deals.

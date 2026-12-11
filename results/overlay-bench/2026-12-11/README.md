# Overlay vs the ladder's best bots (2026-12-11)

Re-run: `python tools/overlay_bench.py --opp mooo+search --opp cody --opp mooo-v4 --games 288 --tag 2026-12-11`
(about 2 hours on 4 cores; with no `--opp` it plays the ladder's #1 from results/ladder/LADDER.md).

**The overlay** is the move choice the overlay suggests (`rust/src/overlay.rs`, the same code as
`rust/src/bin/advise.rs`): MOOO + search with ink search, then the turn planned and put in information-first order,
and its first move played. Each move is a fresh overlay call on a redealt copy of the game, so it never sees hidden
cards and keeps nothing between calls, like the real overlay. Mulligans and effect choices come from MOOO + search
(in live play the person makes those, with the Python mulligan model's advice). Includes the overlay part of PR 173
(info-first order, ink search). The Day Camp Judy fix is Python-only (the Rust search already ordered it right) and
PR 184 only changes what the overlay shows, so neither changes these moves.

**Opponents**: the ladder's #1 and #2 (search-main-1211 = `mooo+search`, 1810; cody-6 = `cody`, 1799; built at
today's main), and MOOO v4 for the earlier numbers. 288 games each on bot_league's duplicate deals (seed 9100, the
8-deck pool's pairings and mirrors, each side in both seats and going first and second). The plain `mooo+search` bot
played the same 288 deals against each opponent, so "Overlay - plain" is paired game for game.

| Opponent | Overlay win rate (95%) | Going first | Going second | Plain MOOO + search | Overlay - plain (paired) |
| --- | --- | --- | --- | --- | --- |
| MOOO + search (ladder #1) | **49.3% ± 5.8** | 78/144 | 64/144 | 50.0% ± 5.8 | -0.7 ± 5.4 |
| CODY (ladder #2) | **46.9% ± 5.8** | 72/144 | 63/144 | 47.2% ± 5.8 | -0.3 ± 5.7 |
| MOOO v4 | **69.8% ± 5.3** | 108/144 | 93/144 | 71.9% ± 5.2 | -2.1 ± 4.1 |

- Against MOOO v4 the overlay matches the earlier test (results/advisor-rust, 96 deals: MOOO + search 69.8%). On
  those same first 96 deals today it won 68/96 (70.8%), the plain bot 65/96 (67.7%).
- Against the ladder's best it is an even match: about 50% against MOOO + search, its own engine, and 47% against
  CODY. That CODY edge (about 20 Elo) is within the noise, as on the ladder (1799 vs 1810).
- The overlay's extras (info-first order, ink search) change the move in about 6% of decisions (599 of 10,318 vs
  MOOO + search) and make no measurable difference in win rate: -0.3 to -2.1 points, all within the noise. That
  matches results/info-first, where the same idea gave the bots no gain. It is kept for people, who see the plan
  and play the turn themselves.
- Python Optimus (the fallback) was not re-run: it can only play the Python bots, so it can't face the Rust ladder.
  Its earlier number vs MOOO v4 was 60.4% on 96 deals.

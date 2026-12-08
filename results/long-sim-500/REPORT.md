# Current AI vs the AI before PR #40 (2026-12-08)

"Old" = the AI modules at 8b63501, the code PR #40's run used (`lorcana_old/`). "New" = main at 560e0ff with the
merge repairs in this branch. Both AIs play under the current rules engine with their default settings.
Deck pairings are random (seed 1208000); each block of 4 games shares one shuffle and each AI plays each deck
on the play and on the draw. Intervals are 95%, paired by block. Harness: `tools/long_sim.py`, summary:
`tools/long_sim_report.py`.

| AI | Games | New AI score | 95% | Wins-losses | Blocks won new / old / split |
|---|---|---|---|---|---|
| Optimus | 500 | 50.8% | ±2.9 | 254-246 | 26 / 21 / 78 |
| Megatron | 321 (stopped early) | **65.3%** | ±4.6 | 210-111 | 43 / 6 / 31 |

- **Megatron is much stronger than before PR 40**: about 15 points, clearly beyond noise even at 321 games.
  The earlier flag-based test of PRs 38/42/39 alone showed 54-56%, so the later work (hard rules, end_guard,
  hand read, value net, TCG dynamics) added roughly another 10 points.
- **Optimus is unchanged** in results: 50.8% over 500 games. Its new rules remove bad moves but rarely flip a game.
- Megatron's run was stopped at 321 of 500 games on request.

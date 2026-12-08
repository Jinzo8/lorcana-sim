# Optimus (Detectives) vs Megatron (Amber/Steel), Optimus on the play, 200 games (2026-12-07)

`python tools/det_vs_as.py --games 200 --out results/detectives-vs-amber-steel/optimus-det-first-vs-megatron-as-200.jsonl`
Default settings for both AIs (Optimus = LookaheadPolicy, Megatron = MCTSPolicy, both `mull: "duels-hand"`), seeds 20261207..20261406.
Game logs: `logs/gameNNN.log.gz`.

## Result
- Optimus (Detectives) won **87 / 200 = 43.5%** (95% Wilson interval 36.8% to 50.4%). Megatron (Amber/Steel) 56.5%.
- All 200 games ended by someone reaching 20 lore; no draws, no deck-outs, no turn-cap games. Winners always ended on
  their own turn (Optimus odd turns, Megatron even), as expected.
- Game length: median 14 total turns (about 7 each). Megatron's wins are faster (mean 14.1) than Optimus's (15.9).

## Patterns
- Megatron led on lore after turn 8 in 176 of 200 games; Optimus still won 73 of those (41%). Detectives win by
  catching up late, not by racing.
- Optimus challenged more (1,017 challenges vs 787); Megatron quested more (2,395 vs 2,269).
- Optimus's win rate falls with how many cards it bottomed: 1 to 2 cards 31/54 (57%), 3 to 4 cards 50/119 (42%),
  5 to 6 cards 6/26 (23%). This is mostly "bad hand" selection, not proof the mulligan is wrong.
- Card-played-at-least-once win rates (Optimus, n >= 30) range from 58% (Judy Hopps - Uncovering Clues) to 39%
  (Elisa Maza, Mickey - Expedition Leader). With n of 30 to 150 each, the error bars are ±8 to ±18 points, so none of these are reliable.

## Caveats
- One-sided test: Optimus is always on the play and always pilots Detectives. 43.5% is "this AI with this deck on
  the play vs that AI with that deck", not a deck matchup number. The AI and the deck effects are confounded; earlier runs
  found Megatron does best with Amber/Steel.
- Mulligans look heavy: on average Optimus bottoms 3.2 cards and Megatron 3.7; Megatron bottomed 6 or 7 in 19 games.
  Real players rarely do that, so both AIs may be throwing away playable hands.
- First half of the seeds 48/100, second half 39/100: within noise (z about 1.3).

# Run 2 (same setup, fresh seeds 20261407..20261606)

`python tools/det_vs_as.py --games 200 --seed 20261407 --out results/detectives-vs-amber-steel/run2/optimus-det-first-vs-megatron-as-200-run2.jsonl`
Compare: `python tools/det_vs_as_report.py <run1.jsonl> <run2.jsonl>`

| | Run 1 | Run 2 |
| --- | --- | --- |
| Optimus wins | 87/200 = 43.5% (36.8 to 50.4) | 79/200 = 39.5% (33.0 to 46.4) |
| Ended by 20 lore / correct turn parity | 200 / yes | 200 / yes |
| Avg turns, Optimus wins / Megatron wins | 15.9 / 14.1 | 16.3 / 13.6 |
| Megatron ahead after turn 8; Optimus comebacks | 176; 73 | 167; 60 |
| Challenges (Opt / Meg) | 1,017 / 787 | 971 / 817 |
| Avg cards bottomed (Opt / Meg); Megatron 6+ | 3.19 / 3.73; 19 | 3.21 / 3.44; 12 |
| Optimus win rate when it bottomed 1-2 / 3-4 / 5+ | 56% / 42% / 23% | 40% / 38% / 48% |

- The 4-point drop is noise: z = -0.81 (p about 0.42). Pooled over 400 games: **166/400 = 41.5% (95% 36.8 to 46.4)**,
  which now excludes 50%, so Amber/Steel-Megatron is favoured in this setup.
- The run 1 link between mulligan size and win rate did not replicate (5+ bottomed went from 23% to 48%, n about 25 each).
  It was noise and should not be used to judge the mulligan.
- Stable across both runs: Megatron leads early and wins faster; Optimus challenges more and wins by coming back;
  both AIs bottom more than 3 cards on average.

# Run 3 (2026-12-08, current main at 8b63501, seeds 20261607..20261806)

Not the same AI as runs 1 and 2. Since then main made the self-improve loop's Optimus changes default
(`endgame_turns: 1`, `adaptive: 2`, `learned_blend: 0.5`; reported 57.0% ± 3.1 vs the old Optimus), fixed card bugs
(e.g. CALMING WORDS, Luisa Madrigal) and changed Megatron's code (a `deny` option, default 1.0 = old behaviour).
Run 3 took about 1.9x as long per game (Optimus searches more).

| | Run 1 | Run 2 | Run 3 (new main) |
| --- | --- | --- | --- |
| Optimus wins | 87/200 = 43.5% | 79/200 = 39.5% | **98/200 = 49.0% (42.2 to 55.9)** |
| Ended by 20 lore / correct turn parity | 200 / yes | 200 / yes | 200 / yes |
| Avg turns, Optimus wins / Megatron wins | 15.9 / 14.1 | 16.3 / 13.6 | 16.8 / 14.3 |
| Megatron ahead after turn 8; Optimus comebacks | 176; 73 (41%) | 167; 60 (36%) | 175; 80 (46%) |
| Challenges (Opt / Meg) | 1,017 / 787 | 971 / 817 | **1,249** / 784 |
| Avg cards bottomed (Opt / Meg); Megatron 6+ | 3.19 / 3.73; 19 | 3.21 / 3.44; 12 | 3.31 / 3.58; 14 |

- Run 3 vs runs 1+2 pooled (166/400 = 41.5%): +7.5 points, z = 1.74, p about 0.08. Suggestive, not established.
  About 600 more games on the new main would settle a 7-point change.
- Clear behaviour change: Optimus challenges about 25% more (1,249 vs about 1,000 per 200 games) and comes back more
  often. Megatron still leads early in most games.
- Runs 1 and 2 can no longer be pooled with run 3 as one number, because the AI changed in between.
- Mulligans unchanged: both AIs still bottom over 3 cards on average.

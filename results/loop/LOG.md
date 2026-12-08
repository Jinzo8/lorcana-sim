# Sim-and-improve loop, 10 rounds (2026-12-07)

Each round: sim 50 games of the current champion against itself across every deck pairing
(`tools/loop_sim.py`: misplay audit, unspent ink, end-of-turn positions for training), read the misplays and a
deeper-search "teacher" check (`analysis/teacher.py`), pick a change, then play it against the champion in
200 paired games (`h2h_all.py NEW CHAMPION --games 200`, duplicate format, 50 blocks of 4). A change is adopted
at 51% or better; the final AI is then checked against round 0 on fresh seeds.

## Rounds

| Round | Change tested | vs champion (200 paired games) | Result |
| --- | --- | --- | --- |
| 0 | baseline (main as of a3d9e74, after fixing its broken `ai.py` merge) | | |
| 1 | learned win-chance model replaces the formula (`w: {learned: 1}`) | 48.5% ± 4.1 | rejected |
| 1 | always look ahead on shifts and songs (`all_kinds`) | 50.0% ± 0.0 (identical games) | rejected, no effect |
| 1 | **near the end, play out one more turn** (`endgame_turns: 1`) | **51.5% ± 1.7** | **adopted** |
| 1 | same with 2 more turns | 51.0% ± 1.4 | not needed |
| 2 | **2 extra samples when the top two moves are within 3 points** (`adaptive: 2`) | **51.5% ± 3.8** | **adopted** |
| 2 | 3 samples per move instead of 2 | 50.0% ± 2.8 | rejected |
| 3 | **add the learned model to the formula at half weight** (`learned_blend: 0.5`) | **55.0% ± 4.2** | **adopted** |
| 4 | learned blend 1.0 | 48.0% ± 4.4 | rejected |
| 5 | learned model retrained on 16.8k positions from the AI's own games (`tools/refit_learned.py`) | 48.0% ± 3.4 | rejected |
| 6 | pick the ink card by simulation (`ink_search`) | 49.5% ± 4.7 | rejected |
| 7 | learned blend 0.3 | 48.0% ± 2.7 | rejected |
| 8 | 10 endgame samples instead of 6 | 49.5% ± 1.0 | rejected |
| 9 | endgame mode from 12 lore instead of 14 | 49.5% ± 1.7 | rejected |
| 10 | adopted changes made the default; final check below | | |

Round 5's refit predicted held-out games better (log loss 0.461 → 0.450) but played worse: a better
predictor of who wins is not automatically a better guide for choosing moves. The refit file is kept in
`results/loop/learned_weights_refit_r05.json`; it is not used.

## Final check: final AI vs round 0, 400 fresh games (seed 555000, not used by any gate)

**Final AI scores 57.0% ± 3.1** (paired, 100 blocks of 4) against the round 0 AI, on deals no gate had seen.
Gains are clear on every deck except the two that the AI already struggles with. Full output:
`final-h2h-vs-round0-400.txt`.

## Misplay audit, same 50 deals (round 0 vs final), per 100 player turns

| Metric | Round 0 | Final |
| --- | --- | --- |
| suicide challenges (attacker dies, target lives) | 1.39 | 1.28 |
| bad trades (attacker costs 2+ more than what it kills) | 0.63 | 0.23 |
| ended turn with ink for a character still in hand | 0.38 | 0.00 |
| no ink played though an inkable card was in hand (turns 1-14) | 4.31 | 4.29 |
| avg unspent ink per turn | 0.95 | 0.93 |
| avg game length (turns) | 16.8 | 18.2 |

The audit found no case where the AI could have stopped an opponent's on-board lethal with challenges and
didn't (one borderline case per 50 games, where the check ignores shields like Lilo - Bundled Up).

## Cost

The final AI is about 1.5x to 2x slower per game (the learned model's features are computed in every
evaluation): 50 games take ~3.5 min on 4 cores instead of ~1.5.

## Files

`champion-rNN.json` (AI config after each round), `rNN-sim.json` (metrics and misplay examples),
`rNN-logs.txt`, `rNN-positions.jsonl`, `rNN-h2h-*.txt/.jsonl` (gate results), `train-c3-300-*` (training data),
`round0-config.json` (how to play the round 0 AI now that the defaults changed).

## Post-merge check (2026-12-08): 50 new games on main (seed 610000)

`results/loop/post-merge-sim.json`. Same misplay rates as before the merge (suicide challenges 1.2, bad trades
0.5, ink left with a castable character 0.35 per 100 turns). New finding: 3 games where the opponent had lethal
on board, a set of our challenges could have banished enough of their lore to stop it, and the AI developed and
quested instead (e.g. game 37: Porfiry at 5 lore played three characters; Amber/Steel then quested from 15 to 21).
After one challenge every sampled future is still a loss, so the look-ahead sees all moves as equally lost.

Fix: `lethal_defense` (LookaheadPolicy option, off by default). When the opponent can quest to 20 next turn and
we can't win first, it plays the challenge plan that removes the most of their lore, if that plan brings them
below 20 (skips targets with a damage shield). In the same 50 deals it removes 2 of the 3 cases (the third was an
audit false positive: shielded Lilo - Bundled Up). Head-to-head vs main: **50.0% ± 1.4** over 200 paired games
(`post-merge-h2h-lethal-defense.txt`): no measurable gain, because the spot is rare and the opponent often has
more lore in hand anyway. Turned on by default on 2026-12-08 (Hayden's call): it costs nothing measurable and fixes a blunder a human
would notice in the live advisor. `{"kw": {"lethal_defense": false}}` turns it off.

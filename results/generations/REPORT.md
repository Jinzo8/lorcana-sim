# Latest AI vs checkpoints from before human-play training (2026-12-09)

`python tools/gen_sim.py --games 40` (seed 1209000): 4 AIs, every pairing, 40 games each (240 total),
random deck pairings, duplicate format (blocks of 4 on one shuffle). 95% intervals paired by block.

- opt-latest: Optimus at main 14cd2b4, human policy prior on (human_prior 2, PR #76)
- opt-prehuman: Optimus at PR #69 (403e018), the last main before human-game training (= current code, human_prior 0)
- opt-pr40: Optimus at 8b63501, before PR #40 (lorcana_old/)
- meg-latest: Megatron at main (no human training)

| A | B | Games | A win rate | 95% (paired) |
|---|---|---|---|---|
| opt-latest | meg-latest | 40 | 40.0% | ± 15.0 |
| opt-latest | opt-pr40 | 40 | 62.5% | ± 11.0 |
| opt-latest | opt-prehuman | 40 | 45.0% | ± 9.8 |
| opt-pr40 | meg-latest | 40 | 37.5% | ± 8.2 |
| opt-prehuman | meg-latest | 40 | 50.0% | ± 16.3 |
| opt-prehuman | opt-pr40 | 40 | 60.0% | ± 10.8 |

| AI | Games | Overall score |
|---|---|---|
| meg-latest | 120 | 57.5% |
| opt-prehuman | 120 | 55.0% |
| opt-latest | 120 | 49.2% |
| opt-pr40 | 120 | 38.3% |

Reading: both current Optimus versions beat the pre-PR 40 AI (60 to 62%, just outside noise). The human prior
did not add strength: 45% ± 9.8 vs the same AI without it, inside noise, and PR #76 reported 53% ± 7 the other way.
The human prior was aimed at playing like people, not at winning; 40 games per pairing can't separate effects under ~10 points.

## Re-run after PRs 82-84 rules fixes (main 56f44d7, seed 1209500, `rr2.jsonl`)

| A | B | Games | A win rate | 95% (paired) |
|---|---|---|---|---|
| opt-latest | opt-pr40 | 40 | 47.5% | ± 8.8 |
| opt-latest | opt-prehuman | 40 | 55.0% | ± 9.8 |
| opt-pr40 | opt-prehuman | 40 | 50.0% | ± 7.3 |

Both runs together (80 games each): latest vs pre-PR 40 55.0%, pre-human vs pre-PR 40 55.0%, latest vs pre-human 50.0%.
The first run's ~60% edge over the pre-PR 40 AI did not repeat; at this size every gap is inside noise.

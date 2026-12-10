# STARSCREEN v2 results (2026-12-10)

STARSCREEN = ZACH with a wider search (4 candidate moves, human prior 2) plus evaluation terms for the project's
approved principles 1-9 (see `lorcana/bots.py`). All games on the Python engine (the Rust engine has no look-ahead).

Amethyst/Steel vs Princess Aggro (ZACH on Princess), the study 1 baseline's 200 seeds, paired by seed:

| Am/St pilot | Win rate | First | Second | vs ZACH (paired) |
| --- | --- | --- | --- | --- |
| ZACH (baseline) | 48.0% | 67% | 29% | |
| Wider-search ZACH, no principles (control) | 57.0% | 77% | 37% | +9.0 ± 7.0 |
| STARSCREEN | 59.0% | 73% | 45% | +11.0 ± 6.6 (vs control +2.0 ± 6.0) |

Head to head, `python h2h_all.py starscreen zach --games 200 --decks amethyst-steel-ccq,princess-aggro-worlds --seed 1210`
(both seats, both play orders, mirrors included): STARSCREEN 63.5% ± 5.8. By pairing: Am/St mirror 66.2% ± 11.8,
Am/St vs Princess 64.7% ± 10.3, Princess mirror 59.4% ± 7.6.

Reading: STARSCREEN clearly beats ZACH, but most of the gain is the wider search. The principle terms on top add
+2.0 ± 6.0 over the control, which is within noise; going second (45% vs 37%) is where they may help.

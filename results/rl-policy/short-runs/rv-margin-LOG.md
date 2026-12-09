# RL self-play run `rv-margin`

Start: `lorcana/data/human_policy4.json`. Args: `{"out": "rv-margin", "start": "/home/user/lorcana-sim/lorcana/data/human_policy4.json", "iters": 10, "games": 128, "temp": 1.0, "lr": 0.001, "epochs": 1, "clip": 0.2, "margin": 0.5, "l2": 0.0, "bots": "cody,mooo,matt,zach", "bot_frac": 0.5, "zach_frac": 0.25, "snap_every": 2, "pool_max": 20, "eval_every": 5, "eval_games": 400, "eval_vs": "mooo", "decks": null, "workers": 4, "seed": 1}`

| Iter | Games | Win vs pool | Win vs bots | Decisions | Min | Eval |
|---|---|---|---|---|---|---|
| 1 | 128 | 41.8% (67) | 39.3% (61) | 4020 | 0.5 |  |
| 2 | 128 | 54.1% (61) | 34.3% (67) | 4128 | 0.4 |  |
| 3 | 128 | 58.3% (72) | 55.4% (56) | 4178 | 0.3 |  |
| 4 | 128 | 68.4% (57) | 56.3% (71) | 4341 | 0.3 |  |
| 5 | 128 | 51.6% (64) | 60.9% (64) | 4025 | 1.3 | vs MOOO 57.8% ± 3.7 |
| 6 | 128 | 49.2% (59) | 47.8% (69) | 4044 | 0.2 |  |
| 7 | 128 | 47.5% (59) | 47.8% (69) | 3930 | 0.2 |  |
| 8 | 128 | 67.7% (62) | 54.5% (66) | 4123 | 0.4 |  |
| 9 | 128 | 56.2% (64) | 51.6% (64) | 3910 | 0.5 |  |
| 10 | 128 | 50.8% (65) | 49.2% (63) | 4018 | 0.8 | vs MOOO 56.8% ± 3.1 |

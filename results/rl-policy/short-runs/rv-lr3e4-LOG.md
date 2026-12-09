# RL self-play run `rv-lr3e4`

Start: `lorcana/data/human_policy4.json`. Args: `{"out": "rv-lr3e4", "start": "/home/user/lorcana-sim/lorcana/data/human_policy4.json", "iters": 10, "games": 128, "temp": 1.0, "lr": 0.0003, "epochs": 1, "clip": 0.2, "margin": 0.0, "l2": 0.0, "bots": "cody,mooo,matt,zach", "bot_frac": 0.5, "zach_frac": 0.25, "snap_every": 2, "pool_max": 20, "eval_every": 5, "eval_games": 400, "eval_vs": "mooo", "decks": null, "workers": 4, "seed": 1}`

| Iter | Games | Win vs pool | Win vs bots | Decisions | Min | Eval |
|---|---|---|---|---|---|---|
| 1 | 128 | 41.8% (67) | 39.3% (61) | 4020 | 0.5 |  |
| 2 | 128 | 45.9% (61) | 38.8% (67) | 4142 | 0.3 |  |
| 3 | 128 | 58.3% (72) | 50.0% (56) | 4217 | 0.4 |  |
| 4 | 128 | 68.4% (57) | 50.7% (71) | 4596 | 0.3 |  |
| 5 | 128 | 53.1% (64) | 56.2% (64) | 4304 | 1.1 | vs MOOO 54.5% ± 3.1 |
| 6 | 128 | 52.5% (59) | 42.0% (69) | 4121 | 0.2 |  |
| 7 | 128 | 44.1% (59) | 49.3% (69) | 4121 | 0.3 |  |
| 8 | 128 | 61.3% (62) | 45.5% (66) | 4301 | 1.7 |  |
| 9 | 128 | 54.7% (64) | 37.5% (64) | 3782 | 0.7 |  |
| 10 | 128 | 44.6% (65) | 52.4% (63) | 4244 | 1.4 | vs MOOO 54.2% ± 2.6 |

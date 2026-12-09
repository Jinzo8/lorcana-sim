# RL self-play run `rl-cloud`

Start: `lorcana/data/human_policy4.json`. Args: `{"out": "rl-cloud", "start": "/home/user/lorcana-sim/lorcana/data/human_policy4.json", "iters": 10, "games": 128, "temp": 1.0, "lr": 0.001, "l2": 0.0, "bots": "cody,mooo,matt,zach", "bot_frac": 0.5, "zach_frac": 0.25, "snap_every": 2, "pool_max": 20, "eval_every": 5, "eval_games": 400, "eval_vs": "mooo", "decks": null, "workers": 4, "seed": 1}`

| Iter | Games | Win vs pool | Win vs bots | Decisions | Min | Eval |
|---|---|---|---|---|---|---|
| 1 | 128 | 41.8% (67) | 39.3% (61) | 4019 | 0.6 |  |
| 2 | 128 | 55.7% (61) | 37.3% (67) | 4158 | 0.3 |  |
| 3 | 128 | 56.9% (72) | 53.6% (56) | 4389 | 6.3 |  |
| 4 | 128 | 63.2% (57) | 54.9% (71) | 4474 | 0.2 |  |
| 5 | 128 | 45.3% (64) | 56.2% (64) | 4078 | 1.2 | vs MOOO 57.5% ± 3.2 |
| 6 | 128 | 50.8% (59) | 50.7% (69) | 4279 | 0.6 |  |
| 7 | 128 | 44.1% (59) | 49.3% (69) | 4089 | 0.3 |  |
| 8 | 128 | 69.4% (62) | 48.5% (66) | 4276 | 0.6 |  |
| 9 | 128 | 51.6% (64) | 45.3% (64) | 4145 | 0.9 |  |
| 10 | 128 | 55.4% (65) | 50.8% (63) | 4249 | 0.8 | vs MOOO 55.0% ± 3.0 |

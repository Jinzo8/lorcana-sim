# RL self-play run `rv-ppo`

Start: `lorcana/data/human_policy4.json`. Args: `{"out": "rv-ppo", "start": "/home/user/lorcana-sim/lorcana/data/human_policy4.json", "iters": 10, "games": 128, "temp": 1.0, "lr": 0.0003, "epochs": 4, "clip": 0.2, "margin": 0.0, "l2": 0.0, "bots": "cody,mooo,matt,zach", "bot_frac": 0.5, "zach_frac": 0.25, "snap_every": 2, "pool_max": 20, "eval_every": 5, "eval_games": 400, "eval_vs": "mooo", "decks": null, "workers": 4, "seed": 1}`

| Iter | Games | Win vs pool | Win vs bots | Decisions | Min | Eval |
|---|---|---|---|---|---|---|
| 1 | 128 | 41.8% (67) | 39.3% (61) | 4020 | 0.6 |  |
| 2 | 128 | 49.2% (61) | 35.8% (67) | 4111 | 0.3 |  |
| 3 | 128 | 59.7% (72) | 48.2% (56) | 4110 | 0.3 |  |
| 4 | 128 | 71.9% (57) | 50.7% (71) | 4476 | 0.3 |  |
| 5 | 128 | 51.6% (64) | 54.7% (64) | 4114 | 1.0 | vs MOOO 53.2% ± 3.0 |
| 6 | 128 | 50.8% (59) | 46.4% (69) | 4078 | 0.3 |  |
| 7 | 128 | 40.7% (59) | 49.3% (69) | 4109 | 0.4 |  |
| 8 | 128 | 62.9% (62) | 43.9% (66) | 4435 | 4.1 |  |
| 9 | 128 | 53.1% (64) | 37.5% (64) | 4188 | 0.8 |  |
| 10 | 128 | 52.3% (65) | 46.0% (63) | 4035 | 1.3 | vs MOOO 53.8% ± 2.7 |

# RL self-play run `rw-big`

Start: `lorcana/data/human_policy4.json`. Args: `{"out": "rw-big", "start": "/home/user/lorcana-sim/lorcana/data/human_policy4.json", "iters": 10, "games": 256, "temp": 1.0, "lr": 0.001, "epochs": 1, "clip": 0.2, "margin": 0.0, "l2": 0.0, "bots": "cody,mooo,matt,zach", "bot_frac": 0.5, "zach_frac": 0.25, "snap_every": 2, "pool_max": 20, "eval_every": 5, "eval_games": 400, "eval_vs": "mooo", "decks": null, "workers": 4, "seed": 1}`

| Iter | Games | Win vs pool | Win vs bots | Decisions | Min | Eval |
|---|---|---|---|---|---|---|
| 1 | 256 | 48.1% (131) | 41.6% (125) | 8331 | 0.8 |  |
| 2 | 256 | 55.6% (124) | 41.7% (132) | 8174 | 0.8 |  |
| 3 | 256 | 53.2% (141) | 49.6% (115) | 8382 | 0.6 |  |
| 4 | 256 | 55.9% (118) | 56.5% (138) | 8422 | 0.6 |  |
| 5 | 256 | 55.3% (123) | 48.1% (133) | 8193 | 0.9 | vs MOOO 58.8% ± 3.7 |
| 6 | 256 | 49.6% (131) | 52.0% (125) | 7945 | 1.3 |  |
| 7 | 256 | 46.3% (123) | 57.1% (133) | 7797 | 0.5 |  |
| 8 | 256 | 59.0% (122) | 56.7% (134) | 8048 | 0.6 |  |
| 9 | 256 | 54.1% (135) | 46.3% (121) | 7842 | 0.7 |  |
| 10 | 256 | 53.5% (127) | 45.0% (129) | 7811 | 1.0 | vs MOOO 56.8% ± 3.4 |

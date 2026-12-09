# Imitating strong players (2026-12-09): no gain, option kept off

Question: does the human move model get closer to strong play if it learns from high-rated games only, or knows the
mover's rating? Data: the 5,990 replays (`data/human-all`), 3,325 of them ranked with the replay owner's rating.
The moves all come from 3 accounts (the replay owners), rated 1,011 to 2,104, median 1,621.

All runs: v3 setup (`tools/human_policy2.py --queue '' --hidden 64`, real sets 1-8 cards), scored on held-out
positions from games where the mover was rated 1,800+ (`--eval-queue '' --eval-min-rating 1800`, 1,567 positions,
about ±1.2 points).

| Training | Train positions | Top-1 | Top-3 | Log loss |
| --- | --- | --- | --- | --- |
| Every game (= v3) | 122,477 | 61.3% | 91.8% | 0.978 |
| Only games rated 1,700+ (`--min-rating 1700`) | 24,798 | 60.8% | 91.4% | 1.028 |
| Every game, rating as an input (`--rating-input`) | 122,477 | 61.8% | 91.4% | 0.987 |

All three are within noise. The v3 model already predicts the 1,800+ games as well as any other band (top-1 by
mover rating on all held-out positions: 1,200s 62.1%, 1,400s 61.1%, 1,600s 60.2%, 1,800s 61.8%). The rating-input
net does change its top move in 13% of positions between a 2,000 and a 1,300 setting, but that doesn't make it more
accurate on strong games.

Why: these are the same few players at different points of their ladder climb, so their style barely depends on
the rating. Learning "strong play" from ratings needs games from many different strong players (spectated top-ladder
games, or replays of other players). The options stay in the code, off by default:
`--rating-input` (HumanNet.rating, default 2000, is the rating it imitates at play time) and `--min-rating`.

## How the v3 model's "misses" break down (`tools/human_miss_report.py`, `miss-report.txt`)

2,466 held-out Set 14 positions (non-ink moves), checked in this order:

| Outcome | Share |
| --- | --- |
| Model's top move = the human's move | 61.1% |
| Model's top move is one the human made later the same turn (order only) | 15.4% |
| Human's move is in the model's top 3 | 18.7% |
| Real miss (neither) | 4.8% |

Of the 4.8%: 1.7 points are the right kind of move with a different card (which character to play), the rest a
different kind (mostly play vs quest or challenge). So the model has the human's plan for the turn about 76% of the
time and has the human's move among its 3 picks 95% of the time.

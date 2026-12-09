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

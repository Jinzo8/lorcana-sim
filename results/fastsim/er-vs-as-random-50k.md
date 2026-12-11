# Emerald/Ruby vs Amber/Steel, 50,000 random-move games (2026-12-11)

Decks: `emerald-ruby-portugal` (Portugal Open #3, the set 14 Emerald/Ruby Leviathan core list) vs `amber-steel-worlds`
(Worlds 2026 #6 PandemoniumHeart, Amber/Steel aggro). Both seats play uniformly random legal moves. No mirrors.

    fastsim --bots random --decks emerald-ruby-portugal,amber-steel-worlds --matchup --games 50000 --seed 1 --threads 4 \
            --out games.jsonl --cards cards-er-vs-as-random-50k.csv
    valuedata selfplay --games 50000 --seed 1 --threads 4 --out data/value/er-vs-as-random \
            --entries entries.json   # [{"bot":"random","deck":"emerald-ruby-portugal"},{"bot":"random","deck":"amber-steel-worlds"}]

| | fastsim run | valuedata run |
|---|---|---|
| games | 50,000 | 50,000 |
| Amber/Steel win rate | 93.4% ± 0.2 | 93.4% |
| Emerald/Ruby win rate | 6.6% (6.1% on the play, 7.0% on the draw) | 6.6% |
| turns, mean (p10 / median / p90) | 19.8 (12 / 18 / 30), range 9-58 | 19.8 |
| turn cap / crashes | 0 / 0 | - |
| time (4 threads) | 14 s | 119 s, 2,371,066 positions (every 3rd decision, both views) |

Emerald/Ruby wins take 32.7 turns on average, Amber/Steel wins 18.9: under random play the cheap Amber/Steel bodies
quest out before Emerald/Ruby's removal and Leviathan lines matter. This is a random-play baseline, not a read on the
real matchup.

12 Amber/Steel cards ran their ability hooks 6,000-138,000 times without the counters ever seeing a game change
(list in the fastsim summary, per-card numbers in the CSV): Lilo - Bundled Up, Mickey Mouse - Best in Town,
Stitch - Protector of Frogs, Lilo - Snow Artist, Thomas - Wide-Eyed Recruit, Pudge, Lilo & Stitch - Fun-Loving
Friends, Mickey - Expedition Leader, Dale - Ready for His Shot, Mickey - Amber Champion, Chief Powhatan, Clawhauser.
Not yet checked whether these are engine gaps or effects the counters don't credit (static buffs, conditions random
play rarely meets).

The full game log and the training positions are too big for git (data/ is ignored); they are in the project files
under training-data/er-vs-as-random-50k/.

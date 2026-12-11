# fastsim: first ability-coverage run (2026-12-11)

`rust/target/release/fastsim --games 50000 --seed 1 --cards results/fastsim/cards-random-50k.csv --min-plays 50`
(random bots, random 15x4 decks from every non-legacy card; 9.4 s on 4 threads, 0 crashes). Full output:
[coverage-random-50k.txt](coverage-random-50k.txt), per-card counts: [cards-random-50k.csv](cards-random-50k.csv).

856 cards with a triggered or activated ability were played 50+ times; 819 changed the game at least once and 37
never did. Spot checks of the 37 (card text vs `rust/data/abilities.json`), not fixed here:

| Card | What's wrong |
| --- | --- |
| 9-24 Stitch - Carefree Surfer | "2 or more other characters" parsed as a class named "other" (`["cls","other",2,false]`), so OHANA never draws |
| 12-44 Sleepy - Deep Sleeper | "a Seven Dwarfs or Princess character" parsed as one class named "Seven Dwarfs or Princess" |
| 12-65 Don't Be Nervous | the Princess search is missing; only the Seven Dwarfs draw-and-lore part is there (changed the game 1 time in 4,896) |
| 11-130 The Cold Never Bothered Me | only the location discount is there; look at 4, take a location, discard the rest is missing |
| 11-66 Mystical Inkcaster | SPECIAL SUMMONS (play a cost 5 or less character free) is missing; only the end-of-turn banish is there |

Expected quiet ones: conditions random play rarely meets (Merlin 10-58 needs a card under him when banished in a
challenge; Huey 9-138 needs Dewey and Louie in play). Copper 11-85 (reveal a hand) is a false positive: a revealed
hand is not in the fingerprint.

Rule changes must land in the Python and Rust engines together (README), so these are left for a follow-up.

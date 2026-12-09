# AI vs human moves

656 positions judged (megatron AI, {"human_prior": 4}) out of 3569 usable ones in S14 games; sample of 800.
Not judged: 115 only one choice, 29 human move not legal in the sim.

**Same move as the human: 324/656 (49%).** Same kind of move: 79%. Average choices per position: 5.0.

## By the human's move

| Human did | Positions | AI agreed | AI did instead (most often) |
| --- | --- | --- | --- |
| play | 264 | 53% | play 79, challenge 19, quest 11 |
| ink | 143 | 40% | ink 86 |
| quest | 110 | 57% | quest 17, play 17, end 7 |
| challenge | 59 | 44% | play 12, challenge 8, quest 7 |
| end | 52 | 52% | quest 13, play 6, challenge 5 |
| ability | 28 | 43% | end 5, play 3, challenge 3 |

## By turn

| Turns | Positions | AI agreed |
| --- | --- | --- |
| 1-4 | 94 | 54% |
| 5-8 | 142 | 52% |
| 9-12 | 131 | 47% |
| 13-+ | 284 | 48% |

## Most common disagreements

| Human | AI | Times |
| --- | --- | --- |
| ability The Torn Corner | end turn | 3 |
| end turn | play Akood et Emuti | 3 |
| ink Ursula - Vanessa | ink Circle of Life | 3 |
| end turn | quest Rafiki - Mystical Fighter | 2 |
| end turn | quest Grandmother Willow - Ancient Advisor | 2 |
| play Lenny - Toy Binoculars | play 14-229 | 2 |
| ability Rivera Family Photo | end turn | 2 |
| play 14-238 | play Demona - Scourge of the Wyvern Clan | 2 |
| ink Luisa Madrigal - Confident Climber | ink Strength of a Raging Fire | 2 |
| ink Angel - Siren Singer | ink Tod - Clever Fox | 2 |
| end turn | challenge Demona - Imperious Spellcaster -> Launchpad - Trusty Sidekick | 2 |
| ink Lenny - Toy Binoculars | ink Malicious, Mean, and Scary | 2 |
| ink Max Goof - Chart Topper | ink Circle of Life | 2 |
| ink Casa Madrigal - Courtyard | ink Ohana Means Family | 2 |
| ink Milo Thatch - Getting His Hands Dirty | ink Circle of Life | 2 |

Agreement in positions of the eventual winner: 51% (n=354); of the loser: 47% (n=302).

AI time per position: median 293 ms.

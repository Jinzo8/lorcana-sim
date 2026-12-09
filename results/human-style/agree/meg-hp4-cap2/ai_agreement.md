# AI vs human moves

656 positions judged (megatron AI, {"human_prior": 4, "human_cap": 2}) out of 3569 usable ones in S14 games; sample of 800.
Not judged: 115 only one choice, 29 human move not legal in the sim.

**Same move as the human: 339/656 (52%).** Same kind of move: 82%. Average choices per position: 5.0.

## By the human's move

| Human did | Positions | AI agreed | AI did instead (most often) |
| --- | --- | --- | --- |
| play | 264 | 55% | play 79, challenge 17, end 9 |
| ink | 143 | 40% | ink 86 |
| quest | 110 | 56% | quest 17, play 17, end 8 |
| challenge | 59 | 49% | play 10, challenge 9, quest 5 |
| end | 52 | 60% | quest 10, play 6, challenge 5 |
| ability | 28 | 50% | ability 5, end 4, play 2 |

## By turn

| Turns | Positions | AI agreed |
| --- | --- | --- |
| 1-4 | 94 | 56% |
| 5-8 | 142 | 52% |
| 9-12 | 131 | 51% |
| 13-+ | 284 | 50% |

## Most common disagreements

| Human | AI | Times |
| --- | --- | --- |
| ability The Torn Corner | end turn | 3 |
| ink Ursula - Vanessa | ink Circle of Life | 3 |
| end turn | quest Luisa Madrigal - Pushing Through | 2 |
| play Malicious, Mean, and Scary | end turn | 2 |
| play Tod - Clever Fox | play Ursula - Vanessa | 2 |
| play Akood et Emuti | play Malicious, Mean, and Scary | 2 |
| play Lenny - Toy Binoculars | play 14-229 | 2 |
| end turn | play Akood et Emuti | 2 |
| play 14-238 | play Demona - Scourge of the Wyvern Clan | 2 |
| end turn | play Strike a Good Match | 2 |
| ink Luisa Madrigal - Confident Climber | ink Strength of a Raging Fire | 2 |
| play Olaf - Snowman of Action | ability Rivera Family Photo | 2 |
| ink Angel - Siren Singer | ink Tod - Clever Fox | 2 |
| end turn | challenge Demona - Imperious Spellcaster -> Launchpad - Trusty Sidekick | 2 |
| ink Lenny - Toy Binoculars | ink Malicious, Mean, and Scary | 2 |

Agreement in positions of the eventual winner: 52% (n=354); of the loser: 51% (n=302).

AI time per position: median 314 ms.

# AI vs human moves

656 positions judged (megatron AI, {"human_prior": 4, "human_cap": 4}) out of 3569 usable ones in S14 games; sample of 800.
Not judged: 115 only one choice, 29 human move not legal in the sim.

**Same move as the human: 350/656 (53%).** Same kind of move: 84%. Average choices per position: 5.0.

## By the human's move

| Human did | Positions | AI agreed | AI did instead (most often) |
| --- | --- | --- | --- |
| play | 264 | 58% | play 80, challenge 12, end 8 |
| ink | 143 | 40% | ink 86 |
| quest | 110 | 58% | quest 16, play 16, end 9 |
| challenge | 59 | 49% | play 12, challenge 10, end 5 |
| end | 52 | 63% | play 7, quest 6, challenge 6 |
| ability | 28 | 54% | ability 6, end 2, play 2 |

## By turn

| Turns | Positions | AI agreed |
| --- | --- | --- |
| 1-4 | 94 | 56% |
| 5-8 | 142 | 54% |
| 9-12 | 131 | 52% |
| 13-+ | 284 | 52% |

## Most common disagreements

| Human | AI | Times |
| --- | --- | --- |
| ability Rivera Family Photo | ability The Torn Corner | 3 |
| ink Ursula - Vanessa | ink Circle of Life | 3 |
| play Malicious, Mean, and Scary | end turn | 2 |
| ability The Torn Corner | end turn | 2 |
| play Akood et Emuti | end turn | 2 |
| play Lenny - Toy Binoculars | play 14-229 | 2 |
| end turn | play Akood et Emuti | 2 |
| play 14-238 | play Demona - Scourge of the Wyvern Clan | 2 |
| end turn | play Strike a Good Match | 2 |
| quest Luisa Madrigal - Pushing Through | end turn | 2 |
| ink Luisa Madrigal - Confident Climber | ink Strength of a Raging Fire | 2 |
| play Olaf - Snowman of Action | ability Rivera Family Photo | 2 |
| ink Angel - Siren Singer | ink Tod - Clever Fox | 2 |
| end turn | challenge Demona - Imperious Spellcaster -> Launchpad - Trusty Sidekick | 2 |
| ink Lenny - Toy Binoculars | ink Malicious, Mean, and Scary | 2 |

Agreement in positions of the eventual winner: 55% (n=354); of the loser: 52% (n=302).

AI time per position: median 250 ms.

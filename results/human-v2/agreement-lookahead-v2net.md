# AI vs human moves

658 positions judged (lookahead AI, {"human_policy": "data/human_policy2.json"}) out of 3569 usable ones in S14 games; sample of 800.
Not judged: 114 only one choice, 28 human move not legal in the sim.

**Same move as the human: 372/658 (57%).** Same kind of move: 82%. Average choices per position: 5.0.

## By the human's move

| Human did | Positions | AI agreed | AI did instead (most often) |
| --- | --- | --- | --- |
| play | 264 | 59% | play 72, challenge 18, quest 9 |
| ink | 143 | 60% | ink 57 |
| quest | 110 | 55% | quest 19, play 18, end 7 |
| challenge | 60 | 48% | challenge 15, play 10, end 5 |
| end | 53 | 58% | play 10, quest 6, challenge 4 |
| ability | 28 | 29% | play 8, ability 5, challenge 4 |

## By turn

| Turns | Positions | AI agreed |
| --- | --- | --- |
| 1-4 | 92 | 67% |
| 5-8 | 141 | 57% |
| 9-12 | 131 | 55% |
| 13-+ | 289 | 53% |

## Most common disagreements

| Human | AI | Times |
| --- | --- | --- |
| ability The Torn Corner | ability Rivera Family Photo | 4 |
| quest Grandmother Willow - Ancient Advisor | end turn | 3 |
| end turn | play Akood et Emuti | 3 |
| play Tod - Clever Fox | play Max Goof - Chart Topper | 2 |
| end turn | quest Luisa Madrigal - Pushing Through | 2 |
| play Merlin - Profoundly Curious | play Shere Khan - Khan Industries CEO | 2 |
| ability Luisa Madrigal - Confident Climber | challenge Luisa Madrigal - Confident Climber -> Mickey Mouse - Best in Town | 2 |
| end turn | play Strength of a Raging Fire | 2 |
| play Akood et Emuti | play Malicious, Mean, and Scary | 2 |
| play 14-238 | play Demona - Scourge of the Wyvern Clan | 2 |
| play Shere Khan - Khan Industries CEO | play Merlin - Profoundly Curious | 2 |
| end turn | ability Ancestral Guitar | 2 |
| play Olaf - Snowman of Action | ability Rivera Family Photo | 2 |
| play Cheshire Cat - Inexplicable | play Demona - Scourge of the Wyvern Clan | 2 |
| ink Goliath - Clan Leader | ink 14-221 | 2 |

Agreement in positions of the eventual winner: 55% (n=352); of the loser: 58% (n=306).

AI time per position: median 121 ms.

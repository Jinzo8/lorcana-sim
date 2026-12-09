# AI vs human moves

2488 positions judged (greedy AI, w={"human_ink": 1.0}) out of 40326 usable ones in S14 games; sample of 3000.
Not judged: 465 only one choice, 47 human move not legal in the sim.

**Same move as the human: 1155/2488 (46%).** Same kind of move: 72%. Average choices per position: 5.2.

## By the human's move

| Human did | Positions | AI agreed | AI did instead (most often) |
| --- | --- | --- | --- |
| play | 932 | 56% | play 259, quest 104, challenge 21 |
| ink | 469 | 44% | ink 263 |
| quest | 445 | 56% | play 86, quest 68, end 16 |
| end | 259 | 29% | quest 96, play 59, move 11 |
| challenge | 242 | 33% | play 64, quest 54, challenge 29 |
| ability | 113 | 18% | play 62, quest 10, challenge 9 |
| move | 28 | 25% | play 16, quest 3, move 2 |

## By turn

| Turns | Positions | AI agreed |
| --- | --- | --- |
| 1-4 | 313 | 49% |
| 5-8 | 494 | 47% |
| 9-12 | 547 | 52% |
| 13-+ | 1134 | 43% |

## Most common disagreements

| Human | AI | Times |
| --- | --- | --- |
| ability The Torn Corner | play Olaf - Snowman of Action | 10 |
| end turn | quest Luisa Madrigal - Pushing Through | 10 |
| end turn | quest Milo Thatch - Getting His Hands Dirty | 7 |
| end turn | play Strength of a Raging Fire | 6 |
| end turn | quest Ursula - Vanessa | 6 |
| play Tod - Clever Fox | play Meilin Lee - Losing Control | 6 |
| end turn | play Malicious, Mean, and Scary | 6 |
| ability The Torn Corner | ability Rivera Family Photo | 6 |
| ability Rivera Family Photo | play Olaf - Snowman of Action | 5 |
| end turn | play Unknown card (4-87) | 5 |
| ability Rivera Family Photo | end turn | 5 |
| ink Unknown card (3-96) | ink Malicious, Mean, and Scary | 4 |
| play Akood et Emuti | quest Milo Thatch - Getting His Hands Dirty | 4 |
| end turn | quest Grandmother Willow - Ancient Advisor | 4 |
| play Strike a Good Match | end turn | 4 |

Agreement in positions of the eventual winner: 44% (n=1479); of the loser: 49% (n=1009).

AI time per position: median 0 ms.

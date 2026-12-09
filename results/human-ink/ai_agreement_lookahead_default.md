# AI vs human moves

817 positions judged (lookahead AI) out of 40326 usable ones in S14 games; sample of 1000.
Not judged: 171 only one choice, 12 human move not legal in the sim.

**Same move as the human: 407/817 (50%).** Same kind of move: 77%. Average choices per position: 5.2.

## By the human's move

| Human did | Positions | AI agreed | AI did instead (most often) |
| --- | --- | --- | --- |
| play | 314 | 63% | play 79, quest 17, challenge 12 |
| ink | 158 | 33% | ink 106 |
| quest | 135 | 50% | play 28, quest 19, end 11 |
| end | 92 | 37% | play 28, quest 19, challenge 6 |
| challenge | 75 | 53% | challenge 15, play 12, quest 3 |
| ability | 37 | 41% | play 13, ability 4, challenge 3 |
| move | 6 | 17% | play 2, quest 2, challenge 1 |

## By turn

| Turns | Positions | AI agreed |
| --- | --- | --- |
| 1-4 | 112 | 50% |
| 5-8 | 164 | 49% |
| 9-12 | 174 | 52% |
| 13-+ | 367 | 49% |

## Most common disagreements

| Human | AI | Times |
| --- | --- | --- |
| ability The Torn Corner | ability Rivera Family Photo | 3 |
| end turn | quest Milo Thatch - Getting His Hands Dirty | 3 |
| end turn | ability The Torn Corner | 3 |
| end turn | play Strength of a Raging Fire | 3 |
| ink Don Karnage - Khan's Courier | ink Malicious, Mean, and Scary | 3 |
| end turn | play Olaf - Snowman of Action | 2 |
| ink Unknown card (3-96) | ink Malicious, Mean, and Scary | 2 |
| ink Angel - Siren Singer | ink Malicious, Mean, and Scary | 2 |
| ink Max Goof - Chart Topper | ink Circle of Life | 2 |
| ink Mushu - Stealthy Dragon | ink Strength of a Raging Fire | 2 |
| quest Rapunzel - Outgoing Artist | end turn | 2 |
| ink Milo Thatch - Getting His Hands Dirty | ink Malicious, Mean, and Scary | 2 |
| ink Meilin Lee - Losing Control | ink Malicious, Mean, and Scary | 2 |
| end turn | quest Goliath - Clan Leader | 2 |
| end turn | play Luisa Madrigal - Pushing Through | 2 |

Agreement in positions of the eventual winner: 48% (n=458); of the loser: 52% (n=359).

AI time per position: median 109 ms.

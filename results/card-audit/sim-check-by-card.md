# Replay sim check by card

1513 games, 96533 checked moves: 93621 ok (97.0%, 4426 of them only with an answer the AI wouldn't pick), 2536 diverged, 232 illegal, 144 unmatched/unknown.

## By move kind

| Move | Checked | ok % | diverged | illegal |
| --- | --- | --- | --- | --- |
| play | 40616 | 95.8 | 1432 | 144 |
| ink | 20228 | 99.7 | 52 | 0 |
| quest | 18477 | 98.5 | 264 | 5 |
| challenge | 9015 | 95.5 | 370 | 32 |
| ability | 5819 | 93.0 | 360 | 50 |
| move | 1334 | 99.5 | 6 | 1 |
| boost | 1044 | 94.3 | 52 | 0 |

## Cards whose own moves go wrong most often (actor)

| Card | Moves | Wrong | Wrong % | Wrong % own seat (hand known) | Wrong % other seat (hand hidden) | Most common difference |
| --- | --- | --- | --- | --- | --- | --- |
| Retro Evolution Device | 896 | 229 | 26 | 15 (562) | 44 (334) | illegal: ability ['N-N'] not legal (sim allows nothing with this card) |
| Aurora - Delightful Musician | 384 | 159 | 41 | 43 (240) | 39 (144) | diverged: seatN.discard sim nothing, duels -N-N |
| Roller Bob - Sid's Toy | 387 | 118 | 30 | 33 (256) | 26 (131) | diverged: seatN.discard sim -N-N -N-N, duels -N-N -N-N |
| Max Goof - Karaoke Star | 1405 | 111 | 8 | 1 (931) | 22 (474) | diverged: seatN.discard sim nothing, duels +N-N |
| Rivera Family Photo | 1927 | 73 | 4 | 0 (1220) | 10 (707) | diverged: seatN.play sim +N-N(ex) -N-N, duels +N-N(ex) +N-N -N-N; seatN.discard sim +? +?, duels +N-N |
| Circle of Life | 542 | 73 | 13 | 11 (333) | 18 (209) | illegal: play ['N-N', 'N-N', 'N-N'] not legal (sim allows ['ink'] with this card) |
| Cheshire Cat - Inexplicable | 2011 | 70 | 3 | 3 (1208) | 3 (803) | diverged: seatN.discard sim +N-N, duels +N-N +N-N |
| Lenny - Toy Binoculars | 701 | 70 | 10 | 16 (431) | 0 (270) | diverged: seatN.discard sim nothing, duels +N-N |
| Dangerous Plan | 203 | 61 | 30 | 39 (146) | 7 (57) | diverged: seatN.discard sim +N-N +N-N, duels +N-N +N-N |
| Raging Storm | 515 | 56 | 11 | 11 (314) | 11 (201) | diverged: seatN.discard sim +N-N +N-N +N-N +N-N, duels +N-N +N-N +N-N +N-N +N-N |
| Scrooge McDuck - Ghostly Ebenezer | 500 | 48 | 10 | 10 (204) | 9 (296) | diverged: seatN.play sim -N-N, duels +N-N(ex)/N -N-N; seatN.discard sim +N-N, duels nothing |
| Pocahontas - Guiding the Tribe | 148 | 47 | 32 | 0 (1) | 32 (147) | diverged: seatN.play sim +N-N +N-N, duels +N-N +N-N |
| Héctor Rivera - Street Musician | 97 | 42 | 43 | 0 (7) | 47 (90) | diverged: seatN.discard sim +N-N, duels +N-N |
| Ursula - Deceiver | 906 | 40 | 4 | 11 (321) | 1 (585) | diverged: seatN.discard sim nothing, duels +N-N |
| Milo Thatch - Getting His Hands Dirty | 1325 | 39 | 3 | 3 (800) | 3 (525) | diverged: seatN.lore sim +N, duels +N |
| Malicious, Mean, and Scary | 1242 | 37 | 3 | 3 (809) | 3 (433) | diverged: seatN.play sim nothing, duels +N-N(ex) -N-N |
| Mowgli - Man Cub | 584 | 37 | 6 | 13 (241) | 1 (343) | diverged: seatN.discard sim nothing, duels +N-N |
| Ursula - Whisper of Vanessa | 164 | 33 | 20 | 29 (45) | 17 (119) | diverged: seatN.lore sim +N, duels +N |
| Merida - Wisp Conjurer | 204 | 32 | 16 | 10 (150) | 31 (54) | diverged: seatN.play sim +N-N, duels +N-N(ex) |
| Strength of a Raging Fire | 931 | 31 | 3 | 2 (421) | 4 (510) | diverged: seatN.discard sim +N-N, duels +N-N +N-N |
| Minnie Mouse - Practical Traveler | 91 | 30 | 33 | - | 33 (91) | diverged: seatN.lore sim +N, duels +N |
| Strike a Good Match | 944 | 28 | 3 | 2 (490) | 4 (454) | diverged: seatN.discard sim +N-N +?, duels +N-N +N-N |
| To Wither a Flower | 481 | 26 | 5 | 5 (366) | 7 (115) | diverged: seatN.discard sim +N-N +N-N, duels +N-N +N-N +N-N |
| Enigmatic Inkcaster | 29 | 24 | 83 | - | 83 (29) | illegal: ability ['N-N'] not legal (sim allows nothing with this card) |
| Chernabog - Unnatural Force | 375 | 24 | 6 | 6 (141) | 7 (234) | diverged: seatN.discard sim -N-N, duels nothing |
| Ernesto de la Cruz - Ruthless Musician | 83 | 24 | 29 | 33 (73) | 0 (10) | diverged: seatN.play sim nothing, duels -N-N; seatN.discard sim nothing, duels +N-N |
| Olaf - Snowman of Action | 760 | 22 | 3 | 1 (486) | 5 (274) | diverged: seatN.play sim +N-N, duels +N-N(ex); seatN.discard sim nothing, duels -N-N |
| Elinor - Renowned Diplomat | 794 | 21 | 3 | 4 (301) | 2 (493) | illegal: play ['N-N'] not legal (sim allows nothing with this card) |
| Mickey Mouse - Best in Town | 1941 | 20 | 1 | 1 (1141) | 1 (800) | diverged: seatN.lore sim +N, duels +N |
| Flynn Rider - Spectral Scoundrel | 106 | 20 | 19 | 13 (47) | 24 (59) | diverged: seatN.lore sim +N, duels +N |
| Hades - Infernal Schemer | 429 | 19 | 4 | 5 (164) | 4 (265) | diverged: seatN.inkwell sim +N, duels +N |
| Isis Vanderchill - Ice Queen of St. Canard | 722 | 18 | 2 | 3 (343) | 2 (379) | diverged: seatN.discard sim +N-N, duels +N-N +N-N |
| Luisa Madrigal - Confident Climber | 904 | 18 | 2 | 2 (655) | 3 (249) | diverged: seatN.discard sim +N-N, duels +N-N +N-N |
| Judy Hopps - Always Vigilant | 371 | 18 | 5 | 0 (31) | 5 (340) | diverged: seatN.discard sim +N-N, duels +N-N +N-N |
| Taran - Magically Armed | 153 | 18 | 12 | 5 (55) | 15 (98) | diverged: seatN.discard sim -N-N -N-N, duels nothing |
| Akood et Emuti | 1083 | 17 | 2 | 2 (678) | 1 (405) | diverged: seatN.play sim nothing, duels +N-N(ex) -N-N |
| Dash Parr - Super Fast | 43 | 17 | 40 | 0 (8) | 49 (35) | diverged: seatN.discard sim +?, duels nothing |
| Shed Your Weary Load | 27 | 17 | 63 | 70 (23) | 25 (4) | illegal: play ['N-N'] not legal (sim allows nothing with this card) |
| Cinderella - Unintentional Icon | 541 | 16 | 3 | 2 (249) | 3 (292) | diverged: seatN.discard sim +N-N, duels +N-N +N-N |
| Gaston - Superior Archer | 595 | 16 | 3 | 1 (160) | 3 (435) | diverged: seatN.discard sim +N-N, duels +N-N +N-N |
| Max Goof - Chart Topper | 1016 | 15 | 1 | 1 (703) | 2 (313) | diverged: seatN.discard sim -N-N, duels nothing |
| Never Too Far Apart | 59 | 15 | 25 | 29 (48) | 9 (11) | diverged: seatN.play sim +N-N(ex) +N-N(ex) -N-N -N-N, duels +N-N(ex) -N-N |
| Three Arrows | 101 | 15 | 15 | 17 (12) | 15 (89) | diverged: seatN.play sim +N-N/N -N-N -N-N(ex), duels -N-N -N-N(ex); seatN.discard sim +N-N, duels +N-N +N-N |
| He Hurled His Thunderbolt | 186 | 14 | 8 | 3 (92) | 12 (94) | diverged: seatN.discard sim +N-N, duels +N-N +N-N |
| Demona - Imperious Spellcaster | 1744 | 14 | 1 | 1 (1329) | 1 (415) | diverged: seatN.discard sim +N-N, duels +N-N +N-N |
| Red Moon Ritual | 56 | 14 | 25 | 26 (31) | 24 (25) | diverged: seatN.discard sim +N-N, duels +N-N +N-N |
| Tiana - Party Hostess | 60 | 14 | 23 | 0 (2) | 24 (58) | diverged: seatN.play sim +N-N, duels +N-N +N-N; seatN.discard sim +?, duels nothing |
| Demona - Scourge of the Wyvern Clan | 1728 | 13 | 1 | 1 (1097) | 1 (631) | diverged: seatN.discard sim +N-N, duels +N-N +N-N |
| Wasabi - Called into Battle | 282 | 13 | 5 | 2 (164) | 8 (118) | diverged: seatN.discard sim +N-N +N-N, duels +N-N +N-N +N-N |
| Red Alert | 251 | 12 | 5 | 6 (146) | 3 (105) | diverged: seatN.play sim -N-N(ex), duels -N-N |
| Hades - Looking for a Deal | 1473 | 12 | 1 | 0 (800) | 1 (673) | diverged: seatN.discard sim +N-N, duels +N-N +N-N |
| Mother Knows Best | 110 | 12 | 11 | 8 (64) | 15 (46) | diverged: seatN.play sim -N-N(ex), duels -N-N |
| Timon - Snowball Swiper | 53 | 12 | 23 | 29 (42) | 0 (11) | diverged: seatN.discard sim nothing, duels +N-N |
| Cinderella - Dream Come True | 604 | 11 | 2 | 0 (304) | 3 (300) | illegal: play ['N-N'] not legal (sim allows nothing with this card) |
| Elisa Maza - Hardworking Detective | 405 | 11 | 3 | 9 (53) | 2 (352) | diverged: seatN.discard sim nothing, duels +N-N |
| Rafiki - Mystical Fighter | 1137 | 11 | 1 | 1 (592) | 1 (545) | diverged: seatN.lore sim +N, duels +N |
| Develop Your Brain | 132 | 11 | 8 | 0 (33) | 11 (99) | diverged: seatN.discard sim nothing, duels -N-N |
| Tod - Clever Fox | 1745 | 11 | 1 | 0 (1063) | 1 (682) | diverged: seatN.discard sim +N-N, duels +N-N |
| Hercules - Young Rescuer | 142 | 11 | 8 | 8 (107) | 6 (35) | diverged: seatN.discard sim nothing, duels +N-N +N-N -N-N |
| The Black Cauldron | 51 | 11 | 22 | 21 (24) | 22 (27) | diverged: seatN.discard sim -N-N, duels nothing |
| Belle's City Guide | 17 | 11 | 65 | - | 65 (17) | diverged: seatN.lore sim nothing, duels +N |
| Woody - Jungle Guide | 28 | 11 | 39 | 0 (2) | 42 (26) | diverged: seatN.play sim +N-N +N-N(ex) -N-N, duels +N-N +N-N(ex) -N-N |
| Prince Phillip - Vanquisher of Foes | 914 | 10 | 1 | 1 (549) | 1 (365) | diverged: seatN.discard sim +N-N, duels +N-N +N-N |
| Inner Strength | 334 | 10 | 3 | 5 (188) | 1 (146) | diverged: seatN.discard sim +N-N, duels +N-N +N-N |
| Judy Hopps - Helpful Officer | 258 | 10 | 4 | 0 (28) | 4 (230) | diverged: seatN.play sim +N-N(ex) -N-N(ex)/N, duels nothing |
| That's Not Like Max, Is It? | 22 | 10 | 45 | 50 (18) | 25 (4) | diverged: seatN.discard sim +?, duels +N-N +N-N |
| Pepita - Watchful Alebrije | 1739 | 10 | 1 | 1 (1247) | 1 (492) | diverged: seatN.discard sim +N-N, duels +N-N +N-N |
| Peter Pan's Shadow - Elusive Prankster | 767 | 10 | 1 | 2 (367) | 0 (400) | diverged: seatN.discard sim +N-N, duels +N-N +N-N |
| Grab Your Bow | 54 | 10 | 19 | 26 (38) | 0 (16) | illegal: play ['N-N', 'N-N'] not legal (sim allows nothing with this card) |
| Angel - Experiment 624 | 963 | 9 | 1 | 1 (496) | 1 (467) | diverged: seatN.discard sim +N-N, duels +N-N +N-N |
| Aurora - Holding Court | 957 | 9 | 1 | 1 (572) | 2 (385) | illegal: play ['N-N'] not legal (sim allows nothing with this card) |
| Aladdin - Barreling Through | 49 | 9 | 18 | 25 (4) | 18 (45) | diverged: seatN.discard sim +N-N, duels +N-N +N-N +N-N |
| Firefly Swarm | 158 | 8 | 5 | 4 (106) | 8 (52) | diverged: seatN.discard sim +N-N, duels +N-N +N-N |
| Luisa Madrigal - Pushing Through | 1865 | 8 | 0 | 0 (1357) | 1 (508) | diverged: seatN.discard sim +N-N, duels +N-N +N-N |
| Shere Khan - Khan Industries CEO | 939 | 8 | 1 | 1 (658) | 1 (281) | diverged: seatN.discard sim +N-N, duels +N-N +N-N |
| Hamm - Piggy Bank | 521 | 8 | 2 | 0 (91) | 2 (430) | diverged: seatN.lore sim +N, duels +N |
| The Horseman Strikes! | 707 | 8 | 1 | 1 (375) | 1 (332) | diverged: seatN.discard sim nothing, duels -N-N |
| Ariel - Ethereal Voice | 817 | 8 | 1 | 1 (599) | 1 (218) | diverged: seatN.discard sim +N-N, duels +N-N +N-N |
| Don Karnage - Debonair Pirate | 692 | 8 | 1 | 1 (432) | 2 (260) | diverged: seatN.discard sim +N-N, duels +N-N +N-N |
| Quackerjack - Loony Toymaker | 20 | 8 | 40 | 0 (3) | 47 (17) | diverged: seatN.play sim +N-N/N -N-N, duels +N-N/N -N-N; seatN.discard sim +N-N +N-N +N-N +N-N, duels +N-N +N-N +N-N +N-N |

## Cards most often involved in a wrong move as target/defender

| Card | Moves | Wrong | Wrong % |
| --- | --- | --- | --- |
| Cheshire Cat - Inexplicable | 242 | 102 | 42 |
| Ariel - Ethereal Voice | 127 | 78 | 61 |
| Scrooge McDuck - Ghostly Ebenezer | 44 | 32 | 73 |
| Lenny - Toy Binoculars | 133 | 24 | 18 |
| Ursula - Vanessa | 470 | 23 | 5 |
| Tod - Clever Fox | 303 | 23 | 8 |
| Merlin's Shop and Smithy - Magical Market | 1996 | 23 | 1 |
| Meilin Lee - Losing Control | 283 | 22 | 8 |
| Powerline - World's Greatest Rock Star | 48 | 19 | 40 |
| Lilo - Bundled Up | 28 | 15 | 54 |
| Milo Thatch - Getting His Hands Dirty | 294 | 13 | 4 |
| Don Karnage - Debonair Pirate | 148 | 11 | 7 |
| Angel - Siren Singer | 366 | 10 | 3 |
| Bambi - Ethereal Fawn | 18 | 10 | 56 |
| Scrooge's Counting House - Ebenezer's Office | 19 | 10 | 53 |
| Gazelle - Ballad Singer | 48 | 9 | 19 |
| Flynn Rider - Spectral Scoundrel | 13 | 8 | 62 |
| Olaf - Snowman of Action | 62 | 7 | 11 |
| Chernabog - Unnatural Force | 113 | 7 | 6 |
| Will o' the Wisp - Forest Spirit | 10 | 7 | 70 |
| Shere Khan - Khan Industries CEO | 128 | 6 | 5 |
| Max Goof - Karaoke Star | 267 | 6 | 2 |
| Angela - Night Warrior | 134 | 6 | 4 |
| Max Goof - Chart Topper | 146 | 6 | 4 |
| Prince Phillip - Vanquisher of Foes | 50 | 6 | 12 |
| Ursula - Whisper of Vanessa | 11 | 5 | 45 |
| Miguel Rivera - Street Musician | 83 | 5 | 6 |
| Diablo - Stone Servant | 14 | 5 | 36 |
| Wasabi - Called into Battle | 52 | 5 | 10 |
| Lilo & Stitch - Fun-Loving Friends | 54 | 5 | 9 |
| Ernesto de la Cruz - Ruthless Musician | 16 | 5 | 31 |
| Hades - Looking for a Deal | 150 | 4 | 3 |
| Max Goof - Rebellious Teen | 69 | 4 | 6 |
| Demona - Scourge of the Wyvern Clan | 171 | 4 | 2 |
| Meilin Lee - Ecstatic Fan | 58 | 4 | 7 |
| Elinor - Renowned Diplomat | 165 | 3 | 2 |
| Aurora - Delightful Musician | 82 | 3 | 4 |
| Vixey - Forest Friend | 110 | 3 | 3 |
| Stitch - Carefree Snowboarder | 33 | 3 | 9 |
| Aladdin & Genie - Mischievous Pals | 44 | 3 | 7 |

## Top differences for the 15 worst cards

**Retro Evolution Device**
- 18x illegal: ability ['N-N'] not legal (sim allows nothing with this card)
- 17x diverged: seatN.discard sim +N-N +N-N, duels +N-N +N-N
- 17x diverged: seatN.play sim -N-N, duels nothing
- 6x diverged: seatN.play sim +N-N(ex) +N-N -N-N -N-N(ex), duels +N-N +N-N(ex) -N-N -N-N(ex)

**Aurora - Delightful Musician**
- 153x diverged: seatN.discard sim nothing, duels -N-N
- 2x illegal: play ['N-N'] not legal (sim allows ['ink'] with this card)
- 2x diverged: seatN.discard sim nothing, duels -N-PN-N
- 1x illegal: play ['N-N'] not legal (sim allows nothing with this card)

**Roller Bob - Sid's Toy**
- 96x diverged: seatN.discard sim -N-N -N-N, duels -N-N -N-N
- 13x diverged: seatN.discard sim nothing, duels -N-N -N-N
- 3x diverged: seatN.discard sim -N-N -N-N, duels nothing
- 2x diverged: seatN.discard sim +N-N, duels +N-N +N-N

**Max Goof - Karaoke Star**
- 86x diverged: seatN.discard sim nothing, duels +N-N
- 12x diverged: seatN.discard sim +?, duels nothing
- 7x diverged: seatN.discard sim +N-N, duels nothing
- 2x diverged: seatN.lore sim +N, duels +N

**Rivera Family Photo**
- 46x diverged: seatN.play sim +N-N(ex) -N-N, duels +N-N(ex) +N-N -N-N; seatN.discard sim +? +?, duels +N-N
- 12x diverged: seatN.lore sim +N, duels nothing; seatN.discard sim nothing, duels +N-N +N-N
- 11x diverged: seatN.discard sim nothing, duels +N-N +N-N
- 1x diverged: seatN.lore sim +N, duels nothing; seatN.play sim +N-N(ex) -N-N, duels +N-N(ex) +N-N +N-N -N-N

**Circle of Life**
- 6x illegal: play ['N-N', 'N-N', 'N-N'] not legal (sim allows ['ink'] with this card)
- 6x diverged: seatN.discard sim +N-N +N-N -N-N, duels +N-N +N-N -N-N
- 4x illegal: play ['N-N', 'N-N'] not legal (sim allows ['ink'] with this card)
- 3x illegal: play ['N-N'] not legal (sim allows nothing with this card)

**Cheshire Cat - Inexplicable**
- 17x diverged: seatN.discard sim +N-N, duels +N-N +N-N
- 6x diverged: seatN.play sim nothing, duels +N-N(ex)/N +N-N/N -N-N(ex)/N -N-N
- 5x diverged: seatN.discard sim +N-N, duels +N-N +N-N +N-N
- 3x diverged: seatN.play sim nothing, duels +N-N(ex) -N-N(ex)/N -N-N; seatN.discard sim nothing, duels +N-N

**Lenny - Toy Binoculars**
- 51x diverged: seatN.discard sim nothing, duels +N-N
- 14x diverged: seatN.discard sim +?, duels nothing
- 4x diverged: seatN.discard sim nothing, duels +N-PN-N
- 1x illegal: play ['N-N'] not legal (sim allows nothing with this card)

**Dangerous Plan**
- 56x diverged: seatN.discard sim +N-N +N-N, duels +N-N +N-N
- 3x diverged: seatN.discard sim +N-N +?, duels +N-N +N-N
- 1x diverged: seatN.discard sim +N-N +N-N, duels +N-N +N-N; seatN.inkwell sim +N, duels nothing
- 1x diverged: seatN.discard sim +? +?, duels +N-N +N-N +N-N +N-N

**Raging Storm**
- 12x diverged: seatN.discard sim +N-N +N-N +N-N +N-N, duels +N-N +N-N +N-N +N-N +N-N
- 8x illegal: play ['N-N'] not legal (sim allows nothing with this card)
- 7x diverged: seatN.discard sim +N-N +N-N +N-N, duels +N-N +N-N +N-N +N-N
- 6x diverged: seatN.discard sim +N-N +N-N +N-N +N-N +N-N, duels +N-N +N-N +N-N +N-N +N-N +N-N

**Scrooge McDuck - Ghostly Ebenezer**
- 18x diverged: seatN.play sim -N-N, duels +N-N(ex)/N -N-N; seatN.discard sim +N-N, duels nothing
- 8x diverged: seatN.discard sim +N-N, duels +N-N +N-N
- 5x illegal: challenge ['N-N', 'N-N'] not legal (sim allows nothing with this card)
- 4x diverged: seatN.play sim -N-N/N, duels +N-N(ex)/N -N-N/N; seatN.discard sim +N-N, duels nothing

**Pocahontas - Guiding the Tribe**
- 25x diverged: seatN.play sim +N-N +N-N, duels +N-N +N-N
- 6x diverged: seatN.play sim +N-N, duels +N-N +N-N
- 5x diverged: seatN.play sim +N-N +N-N, duels +N-N
- 4x diverged: seatN.play sim +N-N +N-N, duels +N-N +N-N; seatN.discard sim nothing, duels +N-N

**Héctor Rivera - Street Musician**
- 19x diverged: seatN.discard sim +N-N, duels +N-N
- 13x diverged: seatN.discard sim +advisor-unknown, duels +N-N
- 4x diverged: seatN.play sim +N-N, duels +N-N(ex); seatN.discard sim +N-N, duels +N-N -N-N
- 2x diverged: seatN.play sim +N-N, duels +N-N(ex); seatN.discard sim +N-N, duels -N-N

**Ursula - Deceiver**
- 25x diverged: seatN.discard sim nothing, duels +N-N
- 8x diverged: seatN.discard sim +?, duels nothing
- 2x diverged: seatN.discard sim +N-N, duels nothing
- 2x diverged: seatN.discard sim nothing, duels +N-PN-N

**Milo Thatch - Getting His Hands Dirty**
- 7x diverged: seatN.lore sim +N, duels +N
- 6x diverged: seatN.play sim -N-N, duels nothing; seatN.discard sim +N-N, duels nothing
- 4x diverged: seatN.play sim -N-N, duels nothing; seatN.discard sim +?, duels nothing
- 3x diverged: seatN.discard sim +N-N, duels nothing; seatN.play sim -N-N, duels nothing


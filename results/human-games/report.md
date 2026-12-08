# Human game data report

24 games (11 self, 12 spectate, 1 unknown), 12 complete (from turn 1 or 2 to a result), 457 moves.
281 moves are exact (duels.ink logged them); 176 were worked out from snapshot diffs.

## Games

| Game | Seen as | Files | Turns | Moves | Winner | End | Decks seen | Sim check |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `01a250e7` | self | 1 | 1-3 | 15 | seat 0 | - | porfiry vs ? | skipped 15 |
| `01a250e8` | self | 1 | 3-3 | 0 | - | - | ? vs ? | - |
| `01a250ef` | self | 1 | 1-10 | 25 | seat 1 | lore | porfiry vs ? | diverged 1, illegal 1, ok 19, skipped 4 |
| `01a250fd` | self | 1 | 1-18 | 46 | seat 1 | concede | porfiry? vs ? | diverged 5, ok 33, skipped 8 |
| `01a25127` | self | 1 | 1-14 | 26 | seat 0 | lore | ? vs ? | diverged 4, illegal 1, ok 15, skipped 5, unknown_card 1 |
| `01a2512c` | self | 1 | 1-1 | 0 | seat 0 | - | ? vs ? | - |
| `01a2512d` | self | 1 | 1-22 | 57 | seat 0 | lore | porfiry vs ? | diverged 5, ok 41, skipped 10, unknown_card 1 |
| `01a25138` | self | 1 | 1-20 | 46 | seat 1 | lore | porfiry vs ? | diverged 8, ok 28, skipped 9, unknown_card 1 |
| `01a2513e` | self | 1 | 1-22 | 56 | seat 0 | lore | porfiry vs ? | diverged 7, ok 37, skipped 10, unknown_card 2 |
| `01a2514a` | self | 1 | 1-6 | 8 | seat 0 | concede | ? vs porfiry | illegal 1, ok 5, skipped 2 |
| `01a2514d` | self | 1 | 1-8 | 17 | seat 1 | concede | ? vs ? | diverged 3, illegal 2, ok 9, skipped 3 |
| `01a25150` | spectate | 4 | 7-13 | 22 | seat 1 | - | ? vs ? | skipped 22 |
| `01a25159` | spectate | 1 | 1-8 | 13 | seat 1 | - | circle-of-life-worlds? vs amber-steel-worlds? | skipped 13 |
| `01a2515c` | spectate | 1 | 10-13 | 8 | seat 1 | - | circle-of-life-worlds vs ? | skipped 8 |
| `01a2515d` | spectate | 1 | 6-6 | 1 | seat 0 | - | ? vs ? | skipped 1 |
| `01a25164` | spectate | 2 | 4-9 | 33 | seat 1 | lore | ? vs ? | skipped 33 |
| `01a25168` | spectate | 1 | 3-3 | 1 | - | - | ? vs ? | skipped 1 |
| `01a25169` | spectate | 1 | 5-12 | 13 | seat 1 (conflict) | lore | ? vs ? | skipped 13 |
| `01a2516a` | spectate | 1 | 1-5 | 12 | seat 1 | - | ? vs circle-of-life-worlds? | skipped 12 |
| `01a25170` | spectate | 2 | 9-13 | 9 | - | - | porfiry-v1? vs circle-of-life-worlds? | skipped 9 |
| `01a25178` | spectate | 3 | 1-9 | 22 | - | - | circle-of-life-worlds? vs detectives-worlds | skipped 22 |
| `01a25180` | spectate | 4 | 3-10 | 17 | seat 0 | - | circle-of-life-worlds? vs ? | skipped 17 |
| `01a25181` | spectate | 1 | 8-10 | 4 | - | - | circle-of-life-worlds? vs ? | skipped 4 |
| `file:gam` | unknown | 1 | 7-7 | 6 | - | - | porfiry vs amber-steel-worlds | skipped 6 |

## Sim check

| Move | Checked | ok | diverged | illegal | unknown card | unmatched |
| --- | --- | --- | --- | --- | --- | --- |
| ability | 3 | 1 | 2 | 0 | 0 | 0 |
| challenge | 42 | 26 | 14 | 1 | 1 | 0 |
| ink | 37 | 37 | 0 | 0 | 0 | 0 |
| move | 3 | 3 | 0 | 0 | 0 | 0 |
| play | 67 | 46 | 14 | 4 | 3 | 0 |
| quest | 78 | 74 | 3 | 0 | 1 | 0 |
| **all** | 230 | 187 | 33 | 5 | 5 | 0 |

### Moves where the sim and duels.ink disagree

Compared as the change each move makes (lore, boards as card/exerted/damage, inkwell size, discards), so a position problem is listed once below instead of on every move.

| Game | Move | Turn | Status | Cards | What differed |
| --- | --- | --- | --- | --- | --- |
| `01a250ef` | 12 | 6 | illegal | Bullseye - Loyal Horse | play ['12-17'] not legal (sim allows nothing with this card) |
| `01a250ef` | 18 | 8 | diverged | Woody - Jungle Guide | seat1.play sim +12-128 +12-15(ex) -12-15, duels +12-15(ex) -12-15 |
| `01a250fd` | 16 | 10 | diverged | Nick Wilde - Providing Backup, Flash - Efficient Clerk | seat1.play sim +14-171(ex)/1 -14-171(ex), duels -14-171(ex); seat1.discard sim nothing, duels +14-171 |
| `01a250fd` | 18 | 10 | diverged | Higgins - Undercover Officer, Francine - Eyeing the Evidence | seat1.play sim +10-176(ex)/1 -10-176(ex), duels -10-176(ex); seat1.discard sim nothing, duels +10-176 |
| `01a250fd` | 31 | 14 | diverged | Nick Wilde - Toy Drive Officer, Elinor - Renowned Diplomat | seat1.play sim +12-86(ex)/2 -12-86(ex), duels -12-86(ex); seat1.discard sim nothing, duels +12-86 |
| `01a250fd` | 34 | 13 | diverged | Angel - Experiment 624 | seat0.play sim -14-PD1-13(ex), duels nothing; seat0.discard sim +14-PD1-13, duels nothing; seat1.discard sim +11-86, duels nothing |
| `01a250fd` | 42 | 15 | diverged | Angel - Experiment 624 | seat0.play sim -14-PD1-13(ex), duels nothing; seat0.discard sim +14-PD1-13, duels nothing; seat1.discard sim +11-86, duels nothing |
| `01a25127` | 11 | 8 | diverged | Pepita - Watchful Alebrije, Woolter & Jesse - Bellwether's Henchmen | seat0.play sim -14-40, duels +14-40(ex)/2 -14-40; seat0.discard sim +14-40, duels nothing |
| `01a25127` | 16 | 10 | diverged | Tinker Bell - Giant Fairy | seat0.play sim +1-216, duels +1-216 -14-45; seat1.play sim nothing, duels +12-175(ex)/1 +14-182/1 -12-175(ex) -12-178(ex) -14-182; seat1.discard sim nothing, duels +12-178 |
| `01a25127` | 17 | 10 | diverged | Tinker Bell - Giant Fairy, Fergus - King of DunBroch | seat0.play sim -1-216, duels +1-216(ex)/3 -1-216; seat0.discard sim +1-216 +14-45, duels nothing |
| `01a25127` | 21 | 12 | illegal | Angela - Night Warrior, Toulouse - Rough and Tumble | challenge ['11-187', '14-182'] not legal (sim allows ['quest'] with this card) |
| `01a25127` | 22 | 12 | unknown card | Tinker Bell - Giant Fairy | quest ['1-216'] not legal; the sim has no stats for ['1-216'] |
| `01a25127` | 25 | 14 | diverged | Hades - Looking for a Deal | seat1.play sim -12-194, duels nothing |
| `01a2512d` | 1 | 1 | unknown card | Rafiki - Mystical Fighter | play ['3-54'] not legal; the sim has no stats for ['3-54'] |
| `01a2512d` | 11 | 8 | diverged | Higgins - Undercover Officer, Rafiki - Mystical Fighter | seat0.play sim -10-5, duels +10-5(ex) -10-5; seat0.discard sim +10-5, duels nothing; seat1.play sim +3-54(ex)/2 -3-54(ex), duels -3-54(ex); seat1.discard sim nothing, duels +3-54 |
| `01a2512d` | 19 | 10 | diverged | Higgins - Undercover Officer, Merlin's Shop and Smithy - Magical Market | seat1.play sim +14-68/2 -14-68, duels -14-68; seat1.discard sim nothing, duels +14-68 |
| `01a2512d` | 22 | 9 | diverged | Benja - Guardian of the Dragon Gem, Judy Hopps - Day Camp Instructor | seat1.play sim +2-174(ex)/2 -2-174, duels +2-174(ex) -2-174 |
| `01a2512d` | 29 | 11 | diverged | Hades - Looking for a Deal | seat0.play sim -10-D23-14, duels nothing |
| `01a2512d` | 48 | 17 | diverged | Strength of a Raging Fire | seat0.play sim -10-137(ex), duels nothing; seat0.discard sim +10-137, duels nothing; seat1.discard sim +2-201, duels nothing |
| `01a25138` | 1 | 1 | unknown card | Rafiki - Mystical Fighter | play ['3-54'] not legal; the sim has no stats for ['3-54'] |
| `01a25138` | 12 | 7 | diverged | Peter Pan's Shadow - Elusive Prankster | seat0.play sim +10-137(ex) -10-137, duels nothing |
| `01a25138` | 13 | 7 | diverged | Strength of a Raging Fire | seat0.play sim -10-137, duels nothing; seat0.discard sim +10-137, duels nothing; seat1.discard sim +2-201, duels nothing |
| `01a25138` | 14 | 7 | diverged | Rafiki - Mystical Fighter, Eilonwy - Princess of Llyr | seat1.play sim +3-54(ex)/2 -3-54, duels -3-54; seat1.discard sim nothing, duels +3-54 |
| `01a25138` | 21 | 11 | diverged | Hades - Looking for a Deal | seat0.play sim -10-D23-14, duels nothing |
| `01a25138` | 22 | 11 | diverged | Benja - Guardian of the Dragon Gem | seat1.lore sim +1, duels +2 |
| `01a25138` | 26 | 13 | diverged | Benja - Guardian of the Dragon Gem | seat1.lore sim +1, duels +2 |
| `01a25138` | 33 | 15 | diverged | One and Only | seat0.play sim -10-235(ex) -10-D23-14, duels nothing; seat0.discard sim +10-235 +10-D23-14 +14-9, duels nothing; seat1.discard sim +13-67, duels nothing |
| `01a25138` | 45 | 20 | diverged | Judy Hopps - Always Vigilant, Cheshire Cat - Inexplicable | seat1.discard sim +10-60, duels +10-60 +2-201 |
| `01a2513e` | 2 | 2 | unknown card | Rafiki - Mystical Fighter | play ['3-54'] not legal; the sim has no stats for ['3-54'] |
| `01a2513e` | 12 | 8 | diverged | Strength of a Raging Fire | seat0.play sim -10-D23-14, duels nothing; seat0.discard sim +10-D23-14, duels nothing; seat1.discard sim +2-201, duels nothing |
| `01a2513e` | 18 | 10 | diverged | Peter Pan's Shadow - Elusive Prankster | seat0.play sim +10-D23-14(ex) -10-D23-14, duels nothing |
| `01a2513e` | 19 | 10 | diverged | Rafiki - Mystical Fighter, Judy Hopps - Uncovering Clues | seat0.play sim +10-D23-14(ex)/2 -10-D23-14(ex), duels -10-D23-14(ex); seat0.discard sim nothing, duels +10-D23-14 |
| `01a2513e` | 28 | 14 | diverged | Tinker Bell - Giant Fairy | seat0.play sim nothing, duels +10-5(ex)/1 +10-D23-14/1 +11-10(ex)/1 +11-10/1 +14-PD1-13(ex)/1 +9-21(ex)/1 -10-5(ex) -10-D23-14 -11-10 -11-10(ex) -14-9(ex) -14-PD1-13(ex) -9-21(ex); seat0.discard sim nothing, duels +14-9; seat1.play sim +1-216, duels +1-216 -14-45 |
| `01a2513e` | 30 | 14 | diverged | Tinker Bell - Giant Fairy, Fangmeyer - Icy Officer | seat0.play sim +11-10(ex)/3 -11-10(ex)/1, duels -11-10(ex)/1; seat0.discard sim nothing, duels +11-10; seat1.play sim -1-216, duels +1-216(ex)/4 -1-216; seat1.discard sim +1-216 +14-45, duels nothing |
| `01a2513e` | 34 | 15 | unknown card | Fangmeyer - Icy Officer, Tinker Bell - Giant Fairy | challenge ['11-10', '1-216'] not legal; the sim has no stats for ['1-216'] |
| `01a2513e` | 40 | 18 | diverged | Tinker Bell - Giant Fairy | seat0.play sim nothing, duels +10-217/1 +10-D23-14(ex)/1 +14-14/1 +14-PD1-13/1 -10-217 -10-7 -10-D23-14(ex) -14-14 -14-PD1-13 -9-21(ex)/1; seat0.discard sim nothing, duels +10-7 +9-21 |
| `01a2513e` | 50 | 21 | diverged | Judy Hopps - Always Vigilant, Merlin's Shop and Smithy - Magical Market | seat1.play sim +14-68/4 -14-68, duels -14-68; seat1.discard sim nothing, duels +14-68 |
| `01a2514a` | 6 | 6 | illegal | Grandmother Willow - Ancient Advisor | play ['11-206'] not legal (sim allows nothing with this card) |
| `01a2514d` | 6 | 4 | illegal | Meilin Lee - Ecstatic Fan | play ['14-123'] not legal (sim allows nothing with this card) |
| `01a2514d` | 9 | 6 | diverged | Della's Moon Lullaby | seat1.discard sim +10-28, duels nothing |
| `01a2514d` | 11 | 6 | illegal | Powerline - Taking the Stage | play ['9-109'] not legal (sim allows nothing with this card) |
| `01a2514d` | 12 | 6 | diverged | Grab Your Bow | seat1.discard sim +11-131, duels nothing |
| `01a2514d` | 14 | 7 | diverged | Max Goof - Rockin' Teen, Meilin Lee - Ecstatic Fan | seat0.play sim -9-112, duels +9-112(ex) -9-112; seat0.discard sim +9-112, duels nothing; seat1.play sim -14-123(ex), duels nothing; seat1.discard sim +14-123, duels nothing |

### Positions the sim rebuilds differently

The position before a move, rebuilt in the sim, already differs from duels.ink (before the sim settles it). Usually a card whose stats or effects the sim reads differently.

| Game | First turn | Moves affected | Difference |
| --- | --- | --- | --- |
| `01a25127` | 10 | 1 | seat0.play only in sim [], only in duels ['1-216(ex)/3'] |
| `01a25127` | 10 | 6 | seat0.discard only in sim ['1-216', '14-45'], only in duels [] |
| `01a25127` | 12 | 5 | seat0.play only in sim [], only in duels ['1-216/3'] |
| `01a2513e` | 14 | 3 | seat1.play only in sim [], only in duels ['1-216(ex)/4'] |
| `01a2513e` | 14 | 3 | seat1.discard only in sim ['1-216', '14-45'], only in duels [] |


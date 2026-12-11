# Spectated human games, 11 Dec 2026, second batch (52 games, 01a26567 to 01a265c3), deeper pass

New since `results/spectate-2026-12-11` (which ended at 01a26561). Imported with `tools/human_games.py` into a scratch
folder, then every turn replayed through rust `advise` (`mooo+search`, build of PR 265) with
`tools/spectate_vs_bot.py --free-plays --scores` (`--scores` is new: it keeps the search's win chance for every
candidate; records now also carry the full game id, since 8 of these games share an 8-character prefix).
`deep.py games.jsonl turns.jsonl decisions.jsonl` produced `deep-output.txt`.

52 games, S14 BO1, average rating 1,840 to 2,389; 49 with a result, 11 seen from turn 1-2. 516 turns replayed (4 timed
out at 40 s, all in 01a265a0 turns 10-13), 292 where the bot planned to the end of the turn (plans stop at draws).
Human sung songs are read from the importer's `singers` field (102 songs sung, 21 paid on the 292 turns).

## Decks

| Deck | Seats | W-L |
| --- | --- | --- |
| Circle of Life (Meilin Lee, Akood et Emuti, Chernabog) | 26 | 15-10 |
| Emerald/Ruby Leviathan (Olaf, Retro Evolution Device, Torn Corner) | 17 | 9-8 |
| Amethyst/Steel Demona + Merlin's Shop | 16 | 6-7 |
| Detectives / Porfiry | 12 | 5-7 |
| Princess / Amber-Steel aggro | 10 | 5-5 |
| Ruby aggro | 8 | 4-4 |
| Aladdin & Genie three-colour | 2 | 1-1 |
| other | 13 | 4-7 |

Matchups with 3+ results: Circle of Life 4-1 Detectives, Leviathan 4-2 Demona/Shop, Circle of Life 2-1 over each of
Princess, Ruby aggro and Leviathan. First player won 23 of 49; the higher-rated player won 27 of 46.

## Human vs bot, 292 fully planned turns (human / bot)

| | all | player turns 1-3 | 4-6 | 7-9 | 10+ |
| --- | --- | --- | --- | --- | --- |
| turns | 292 | 55 | 108 | 87 | 42 |
| identical lines | 19% | 31% | 13% | 15% | 29% |
| plays (incl. songs) | 455 / 418 | 62 / 51 | 170 / 153 | 148 / 136 | 75 / 78 |
| songs sung | 38 / 21 | | | | |
| inks | 174 / 205 | 49 / 50 | 70 / 85 | 41 / 51 | 14 / 19 |
| quests | 299 / 357 | 38 / 45 | 135 / 157 | 90 / 106 | 36 / 49 |
| challenges | 108 / 116 | 14 / 13 | 44 / 53 | 38 / 31 | 12 / 19 |
| gang-up turns | 7 / 10 | | | | |
| passes | 9 / 11 | 3 / 8 | 2 / 2 | 3 / 1 | 1 / 0 |

Over all 512 answered turns (plans that stop at a draw included): moves to a location 22 / 16, Angel ability 5 / 7.

By deck (quests, challenges): Circle of Life 93/121, 12/20. Demona/Shop 72/93, 42/28. Detectives 19/27, 21/21.
Princess aggro 45/46, 9/18. Ruby aggro 46/41, 5/11. Leviathan 14/14, 14/11 (only 31 full turns, 10% identical).

## Findings

1. **The four fixes from PR 265 show up.** Location moves 16 to the humans' 22 (3 to 10 before the fix), gang-up
   turns 10 to 7 (5 to 8 before), Angel's ability 7 to 5 (1 to 12 before). No low-deck pass like 01a2644c-d5a8 in
   this batch.
2. **New: the bot sings about half as often as humans, and inks the song instead.** On the 292 turns humans sang 38
   songs; the bot sang 15 of those, inked 12, left 10 in hand and paid ink for 1. Winners sang 31 on their turns to
   the bot's 14. Strike a Good Match is the clearest: over all turns where the bot got to decide, it inked it 8
   times, paid for it twice and sang it twice. Clean cases, where the human inked another card and sang:
   01a2656c (Circle of Life v Ruby aggro) turn 5, 01a2659f turn 9 (card 2-201), 01a265b9 turn 17. Part of the count is the
   replay hand (8 of 15 "bot inked the sung song" turns had no other card to ink), so 7 are real choices.
3. **Quests: still +19% (357 to 299), in every phase and every deck but Ruby aggro.** Chernabog 14 to 8, Pepita 13
   to 7, Milo Thatch 13 to 9. Humans use those bodies to challenge (Pepita 7 to 5, Isis Vanderchill 5 to 2) or to
   sing. Of 197 characters the bot quested with, humans quested 69%, challenged 9%, sang 5%, kept 8% home
   (`tools/spectate_holdback.py`).
4. **Challenge balance is off in both directions, by archetype.** Demona/Shop players challenge 42 times to the
   bot's 28 and quest less; Princess and Ruby aggro players challenge half as often as the bot (14 to 29; Elinor
   alone 1 to 7) and quest about the same. The bot trades too much with aggro and races too much with midrange.
5. **Ink: the bot inks on turns humans don't.** 49 turns where only the bot inked to 17 where only the human did;
   when both inked they chose the same card 86 of 156 times (55%). The replay hand holds only cards the human used
   that turn, so the bot's extra inks are cards the human played; the real signal is that humans skip the ink drop
   from about player turn 7 on.
6. **The search's win chance is too extreme (or the replay hand makes it so).** Best candidate under 20%: the mover
   went on to win 32% of 154 turns. Over 80%: 71% of 112. And its disagreement doesn't predict the result: the
   human's choice scored 0.10+ below the bot's best on 8% of winners' turns and 6% of losers' turns.
7. **One bad pass.** 01a265aa turn 9: the human played Meilin Lee and sang Malicious, Mean, and Scary and To Wither a
   Flower; the bot inked Meilin Lee and ended the turn.
8. **Leviathan turns can't be compared yet.** Torn Corner 50 to 11, Rivera Family Photo 32 to 11, Retro Evolution
   Device 34 to 4, because the plan stops at the first draw or mill. The replay tool needs to continue past a draw
   with the cards the human actually drew (they are in the next snapshot's plays).
9. **Timeouts.** 01a265a0 (Detectives v Princess) turns 10-13 all ran past 40 s; every other turn answered.
10. **Sim check:** 1,776 of 2,163 checked moves ok, 368 diverged, 19 illegal. 14-226 and 1-C1-2 aren't implemented.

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

## Follow-up, same day: which of these are real? (Hayden: "work on all 4")

Findings 2, 3, 4 and 6 were each checked before changing the bot. Three were the replay, one did not survive the
ladder. No bot change came out of it; the replay tool did change.

**The replay was handing the bot an ink the human never had.** The partial hand holds only the cards the human
used that turn, so whenever the bot inked, it spent a card the human played (often the song). New option
`tools/spectate_vs_bot.py --human-ink` (advise request field `ink_allow`): the bot may ink only the card the human
inked, nothing when they inked nothing. Rerun on the same 516 turns (`turns-human-ink.jsonl`,
`deep-output-human-ink.txt`), 285 fully planned turns, human / bot:

| | default replay | `--human-ink` |
| --- | --- | --- |
| identical lines | 19% | 33% (winners 39%, losers 34%) |
| songs sung | 38 / 21 | 33 / 27 |
| human-sung songs the bot inked or left unused | 22 of 38 | 9 of 33 |
| quests | 299 / 357 | 293 / 349 |
| challenges | 108 / 116 | 107 / 118 |
| passes | 9 / 11 | 9 / 4 |
| human choice 0.10+ below the bot's best | 8% | 5% |

- **Singing (finding 2): mostly the replay.** 27 to 33 with the ink matched. What is left: Akood et Emuti unused
  twice, Malicious, Mean, and Scary unused twice. The bad pass in finding 7 was the same thing (the bot had inked
  the Meilin Lee the human played).
- **Quests and challenges (findings 3 and 4): the bot uses more of its board.** On 247 complete turns that are not
  the game's last, quests are 285 to 248 (+15%). `idle.py`: of 490 characters ready at the start of a turn, humans
  left 102 unused (21%) and the bot 71 (14%). Attackers the bot challenged with: the human made the same challenge
  49 times, another 15, quested 19, did nothing 20. Characters the bot quested with: the human challenged 19, kept
  16 ready. So it is one gap, not two: humans hold more characters back, most of all when ahead on lore against 3+
  opposing characters (24% unused to the bot's 2%, 54 characters). But winners left 12% unused and losers 26%
  (the bot: 8% and 17% on the same turns), so holding back is not what wins these games.
- **Ladder test of more hold-back** (`expose`, the search's free-kill quest penalty, 0.01 by default), paired,
  cody/matt/mooo, 324 shared games each (`ladder-expose-*.txt`): 0.06 scores 70.7% to the default's 71.9%
  (-1.2 ± 4.2), 0.10 scores 68.2% (-3.7 ± 4.1). On aggro decks it loses 10 to 13 points (outside the noise); on
  midrange and control it is +0.6 to +3.3, inside the noise. A first run of 120 games had it at +3.3 and +5.0,
  also inside the noise. Left at 0.01.
- **Win chance (finding 6): accurate with real hands.** 150 of the friend's replays (their seat, full hand,
  1,298 turns, `calib-turns.jsonl`, `calib.py`): the bot's 0-10% bucket won 7%, 40-50% won 57%, 90-100% won 97%.
  Fit p' = sigmoid(0.91 logit(p) + 0.30); log loss 0.518 raw, 0.509 fitted, and on held-out games 0.534 to 0.531.
  The steady +3 to +8 points is this player winning 52% of the turns sampled. The flat curve in finding 6 came from
  the spectator's hidden hands, so the overlay's numbers were left alone.

## Singing, looked at again with real hands (Hayden: "look harder into 1")

The spectator replay can't settle it (hidden hands), so: the 150 replays above, mover's real hand, every song in hand
at the start of a turn (`songs_full.py calib-turns.jsonl decisions.jsonl`; the 25 MB decisions file that `tools/human_games.py` writes for those replays is not kept here). Replays rarely name the singers, so
a song that left the ready ink untouched counts as sung. 1,379 turns; the bot's plan stops at a draw on 442.

| Song in hand, a singer ready (190) | human | bot | bot, sing_keep + sing_draw |
| --- | --- | --- | --- |
| sang it | 75 | 37 | 70 |
| paid ink for it | 25 | 27 | 24 |
| inked it | 13 | 38 | 7 |
| kept it | 79 | 39 | 36 |
| (plan stopped at a draw before it) | | 51 | 55 |

All songs: sung 145 / 91 / 130, songs inked 58 / 88 / 53. So the gap is real: of the 75 songs the human sang with a
singer ready, the bot sang 22, paid for 14, inked 14 and kept 11. Strike a Good Match: human sang 11 and inked 4,
bot sang 2 and inked 9. Della's Moon Lullaby: 4 sung to 0, 3 inked to 7.

**Cause.** The ink drop is decided before the search runs (`HumanPolicy::ink_step`, "how: ink"), from keep values
that don't know a ready character can sing the song for free. Humans do it the other way round: sing the draw song
first, then choose the ink with the new cards in hand (01a19d45 turn 7, 01a1cc13 turn 4, 01a0175d turn 5).

**Two switches** (`BotConfig`, rust/src/bot/human.rs):
- `sing_draw`: when a free song that draws is singable (card text, `greedy::draw_keep`), sing it before the ink
  step, cheapest singers first. **On by default** for the roster bots except -v4; `-nosingdraw` turns it off, its
  rollouts too. The gauntlet in `results/ladder/ladder.json` is pinned with `-nosingdraw`.
- `sing_keep`: don't ink a song a ready character could sing right now when another card can be inked. Opt-in
  (`+cfg:sing_keep=true`).

**Ladder**, paired, cody/matt/mooo, 324 shared games each (`ladder-sing-*.txt`), against `mooo+search` at 71.9%:

| | score | change |
| --- | --- | --- |
| sing_draw (search bot only) | 73.8% | +1.9 ± 1.8, control decks +10.0 ± 8.1 |
| sing_keep | 71.0% | -0.9 ± 2.4 |
| both | 71.9% | +0.0 ± 2.5 |
| sing_draw as the default (rollouts too) vs the same build with `-nosingdraw` | 72.8% both | +0.0 ± 1.2 |

Read with care: the `-nosingdraw` build should replay the first baseline game for game and scored 72.8% to its
71.9%, so about a point of run-to-run noise sits under all of these. sing_draw is somewhere between no change and
+2 on this ladder, and it is what the human does; sing_keep shows nothing and stays off.
`cargo test --release --tests` passes. The Python-parity (-v4) bots keep both off; the parity diff was not rerun.

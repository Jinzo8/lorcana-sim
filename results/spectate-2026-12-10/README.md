# Spectated human games, 10 Dec 2026: what the humans did that the bots don't

Hayden asked for an analysis of the games the overlay spectated today. The logs are on Hayden's PC
(`data/live-games/`, 27 files written on 2026-12-10). `tools/human_games.py` reads them as 18 spectated games and
9 of Hayden's own. This note covers only the spectated ones.

## The data

- **17 usable spectated games**, all S14 BO1, average MMR 1,890 to 2,270 per game (the top seat was 2,395). One
  file has no moves.
- 784 moves, all logged exactly from the spectator feed (`takenAction`). Only one game was watched from turn 2;
  the rest start between turns 4 and 17. So the data says little about mulligans or the first turns.
- Both hands are hidden when spectating. 156 turns have a logged end of turn.
- Seven Set 14 promo/enchanted ids are unknown to the sim and play as stand-ins (`14-205`, `14-209`, `14-219`,
  `14-222`, `14-229`, `14-RPH-1`, `3-D23-3`).

## Decks and results (by the inks duels.ink lists for each seat)

| Deck | Seats | W-L (games with a result) |
| --- | --- | --- |
| Amber/Sapphire Detectives (Judy Hopps, Nick Wilde, Elisa Maza, Grandmother Willow, Hamm) | 10 | 7-2 |
| Emerald/Ruby Leviathan (Retro Evolution Device, Olaf, cantrips; all four games were the same player) | 5 | 1-4 |
| Amethyst/Steel (Demona, Merlin's Shop and Smithy, Dumbo, Peter Pan's Shadow) | 4 | 2-2 |
| Amber/Emerald | 3 | 1-2 |
| Amethyst/Emerald (Hades, Milo Thatch, Aladdin & Genie, Malicious Mean and Scary + To Wither a Flower) | 2 | 2-0 |
| Sapphire/Steel (Merida - Formidable Archer + Three Arrows, Tinker Bell - Giant Fairy) | 2 | 1-1 |
| other (Steel, Amber, Amethyst/Sapphire, Amethyst/Ruby, Amethyst) | 5 | 1-4 |

Emerald/Ruby resolved The Leviathan in 3 of 4 games and still lost 3. It fell behind on lore while it dug for the
combo (1-6 and 2-9 on board before the wipe in 01a2615d), and the opponent answered the 10/10 the next turn:
Gaston - Superior Archer ("banish a character with 5 {S} or more") in 01a2615d, and Milo Thatch's bounce in 01a26189.
This matches `results/er-line`: landing the combo is not enough against decks that hold an answer.

## Human turns against mooo+search on the same positions

`tools/spectate_vs_bot.py` rebuilds each spectated turn's first position. The mover's hand is the cards they
played, shifted, sang or inked that turn, as in `human_policy2.py --partial-hands`. rust `advise` (`mooo+search`,
with today's defaults) then plans the whole turn. Results are in `turns.jsonl`. **The bot only gets the cards the human used.**
That makes play agreement look better than it is. It also makes the bot's `ink_stop` rule fire more often, because
the hand looks small. Ink findings below therefore come from the human data and the rule's code, not from the bot's lines.

Over the 153 complete turns:

| | human | bot |
| --- | --- | --- |
| quests | 116 | 148 |
| challenges | 95 | 79 |
| activated abilities | 26 | 15 |
| moves to a location | 13 | 7 |
| inks | 83 | 48 (rule-biased, see above) |
| turns with 2+ challenges on one target | 6 | 1 |
| Merlin's Shop played, in the 8 turns a human played it | 8 | 2 |

### 1. Inking with a small hand and past 7 ink

`GreedyPolicy::ink_stop` stops inking at 5+ ink when the hand has 3 or fewer cards and nothing in it costs more
than the inkwell. It also caps inking at 7, or up to 9 with a big card in hand. Humans in that spot (5+ ink, 3 or
fewer cards) still inked in **31 of 82 turns**. **21** of those turns had 2+ plays, usually two characters on
cost reducers. The ink rate by inkwell size was 7 ink: 13/34, 8 ink: 9/20, 9 ink: 3/6.

Example, 01a26154 turn 9 (2,395 MMR, Detectives, 6 ink, 3 cards). The human played Fangmeyer with Grandmother Willow's discount,
exerted Hamm - Piggy Bank for another discount, inked, and played Nick Wilde - Toy Drive Officer. The two
characters trigger Nick's draw. The bot's line played Fangmeyer only.

**Engine piece:** let the search test the ink, which is `SearchConfig.ink_search` from open PR 173. It is on only in the
overlay's `advise` today. Rate it on the ladder for the bots. A cheaper rule version: do not stop inking when the extra
ink makes another play affordable this turn, counting discounts from Willow, Hamm and Pluto.

### 2. Locations as an engine: Merlin's Shop and Smithy

Merlin's Shop and Smithy (2 cost, "once during your turn, whenever a character moves here, draw a card and gain
1 lore") is the Amethyst/Steel engine. Humans played it, moved a character in on the same turn, and played a second
Shop to move twice (01a2617c turn 22, Cheshire Cat into each Shop: 2 cards and 2 lore). They often moved a character in **before**
challenging with it, because moving does not exert. The bot played the Shop in only 2 of the 8 turns where the human did.
Once it inked it (01a2616b turn 8). In the search output, Shop plays get 2 rollouts against 12 for the moves the
prior likes. The prior rates the play so low that the search never looks at it properly.

**Engine piece:** a location value term (draws/lore per turn the location will give, given characters that can
move there) in the move prior and `evaluate`, plus a "move here before challenging" ordering. Check
`role_table.json` covers locations.

### 3. Focus fire, including attacks on locations

Humans used two attackers on one target in 6 turns; the bot's line did so in 1. Half of the human cases were on an
opposing Merlin's Shop (6 willpower, so it takes two attackers). The rest were Demona - Scourge of the Wyvern Clan
(01a2617c turn 15: Gaston and Higgins traded two cheap characters for Demona) and Mulan - Martial Arts Master. One
challenge alone loses material, so each step looks bad on its own. The kill only shows two moves later, and the search
(12 rollouts on the leading move) does not find it. In 01a2617c turn 15 the bot ended the turn instead.

**Engine piece:** a "gang challenge" candidate generator. For each opposing character or location worth removing,
find the cheapest set of ready attackers whose total {S} kills it, and offer it to the search as one line. Turn lines
(`lines=true`, PR 181) is the natural home. Test it there first.

### 4. Spending spare ink on activated abilities instead of questing

Humans used 26 activated abilities against the bot's 15. The common gaps were Dumbo's draw-and-lore ability and the
copy Dumbo grants to other Evasive characters (01a2616b turns 12, 16, 18: they drew and took lore instead of questing).
Others were Medallion Weights before a challenge, to draw on it (01a2618f turns 16, 18, 22), Junior Woodchuck Guidebook,
and Hamm's discount. The sim has these abilities. The search just rates them low.

**Engine piece:** an end-of-turn ink sink. Before ending the turn with ready ink, take the best activated ability whose
value (cards drawn, lore) beats keeping the character back. This is the same kind of guard as the "free quest" rule.

### 5. Control play seen

- **Sapphire/Steel Merida control** replays Three Arrows from the discard with Merida - Formidable Archer, and every
  Three Arrows gets +2 damage per target from Merida's second ability. Tinker Bell - Giant Fairy pings everything.
  It won 1 of 2.
- **Amethyst/Emerald** won 2 of 2. It played Malicious, Mean, and Scary and then To Wither a Flower as a one-turn
  sweep, bounced Leviathan with Milo, and drew cards with Hades and Aladdin & Genie. The bot's line made the same
  two-song sweep in that spot (01a26189 turn 16).
- **Holding the answer to the combo:** Detectives and Amethyst/Emerald both had their Leviathan answer the turn it
  landed. This can't be checked against the bot here because the hands are hidden. The deep `hand` piece (PR 180)
  is where it would live.

## Not usable from these logs

- **Mulligans and turns 1-3:** only one game was watched from turn 2.
- **Retro Evolution Device activations:** the sim calls 4 of them illegal, because the card the human plays from hand
  (The Leviathan) is hidden. This is not a rules gap.

## Files

- `turns.jsonl`: one line per spectated turn: `human` moves, `bot` plan (mooo+search), `hand` given, `complete`.
- `tools/spectate_vs_bot.py`: rebuilds this from `data/human/` (run `tools/human_games.py` on the logs first).
- `rust/src/bin/advise.rs`: answers now include `ids` (card id per uid), so a plan can be read without rebuilding the game.

## Second batch (later on 10 Dec) and the ink-search test

**12 more spectated games** (30 in total). There were 115 more turns, 99 of them complete. The new decks include
Emerald/Steel (4 seats, 2-2) and more Amber/Sapphire (3-1). No Merlin's Shop appeared in this batch, so gap 2 got no new data.
`turns.jsonl` now holds all 281 turns.

| All 252 complete turns | human | bot |
| --- | --- | --- |
| quests | 211 | 259 |
| challenges | 175 | 145 |
| activated abilities | 41 | 25 |
| turns with 2+ challenges on one target | 16 | 4 of those 16 (plus 3 elsewhere) |

- **Focus fire is the clearest gap.** The new batch added 10 human turns of it, and the bot's line matched 3.
  Examples: 01a261bb turn 4 (two attackers kill a 4-25 the bot left alone and quested past), 01a261cc turn 8 (Tod twice
  into a Detective), 01a261c7 turn 15.
- **Inking (whole day):** with 5+ ink and 3 or fewer cards, humans inked in 48 of 129 turns. At 7 to 10 ink they still
  inked in 42 of 100.
- **Ink search, measured:** PR 173's `ink_search` was ported onto main in a scratch build and run as
  `mooo+search:ink_search=true` against `mooo+search` (same build, 12 ladder blocks against cody, matt and mooo, 120
  paired games). The result was 66.7% vs 68.3%, **-1.7 ± 4.1 points**. It changed play in 45 games but flipped only 4
  results. Inking more does not decide bot-vs-bot games. The port was not committed.

## Evening batch (128 games, focus fire on)

**128 more spectated games** from the evening of 10 Dec (Core S14 BO1). Most were joined mid-game: 10 run from turn 1 or 2
to a result, and 27 show how they ended. That leaves 1,090 complete turns to compare. The bot is `mooo+search` built from
PR 198, so focus fire is on. Seats seen (where the importer could name the deck): Circle of Life 22, Amber/Steel 21,
Emerald/Ruby 18, Detectives 18, Porfiry 33, Princess 7. The importer could not name 134 seats. Too few known results to rate decks.

| 1,090 complete turns | human | bot | earlier 252 turns (human / bot) |
| --- | --- | --- | --- |
| quests | 1,040 | 1,226 | 211 / 259 |
| challenges | 510 | 465 | 175 / 145 |
| activated abilities | 330 | 227 | 41 / 25 |
| turns with 2+ challenges on one target | 52 | 39 (28 of them the same turns) | 17 / 7 |

- **Focus fire mostly closed.** The bot now gangs up in 39 turns against the humans' 52, and in 28 of the humans' 52.
  That was 7 against 17 before PR 198. Challenges went from 83% to 91% of the human count.
- **Questing into a free kill is the next gap.** In 184 cases the bot quested with a character the human left ready.
  63% of those characters could have been killed for free on the opponent's next turn: an opposing character hits for
  their remaining willpower and survives. That compares with 47% for characters both sides quested with. Humans keep the
  exposed ones home, and the bot sends them anyway. `tools/spectate_holdback.py` repeats the count. It uses printed
  stats and ignores Evasive, Bodyguard and Resist.
- **Activated abilities still trail (330 vs 227).** Retro Evolution Device accounts for most of the gap (53 vs 17).
  Humans fire it to replay Olaf for a second "lose 2 lore", while the bot pays for both Olafs, so this may not cost
  much. Angel - Experiment 624's discard-for-2-damage was used 12 vs 1, and Junior Woodchuck Guidebook 16 vs 8.
- **Cards the bot held that humans played:** Nick Wilde - Toy Drive Officer 23 of 56, Malicious, Mean, and Scary
  19 of 68, Judy Hopps - Day Camp Instructor 15 of 50, Merlin's Shop 13 of 29 (gap 2 again). Most of these come from
  the known caveat: the bot's hand is only the cards the human used, so it stops inking early and runs out of ink.
- **Fixed in the same PR: 15 alternate printings the sim played as blank stand-ins.** These are set 14 enchanted or
  alt-art ids (Max Goof - Karaoke Star 14-229 in 15 games, Tinker Bell - Curious Fairy 14-209 in 10, Flash 14-222 in 8,
  ...). The catalogue dump lacks them, so the sim gave them 3-cost 2/3/1 stats. `tools/build_card_db.py` now has an
  `EXTRA_ALT` table that maps each to its Core card. Re-importing this batch, moves the sim agrees with went from 3,986
  to 4,124 of 5,014, and illegal moves from 184 to 109. Four ids are still unknown (14-216, 14-225, 14-226, 1-C1-2).
  The report's "cards the sim doesn't implement" now lists only cards the sim really lacks.
- `turns-evening.jsonl` holds the 1,218 turns, in the same format as `turns.jsonl`.

## Night batch (50 games, focus fire and the free-kill penalty on)

**50 more spectated games**, recorded late on 10 Dec. 6 run from the start to a result, which leaves 422 complete
turns. The bot is `mooo+search` from main after #198 and #211: focus fire and `expose=0.01` are on, and this PR's
alt-printing fix is in. Seats the importer could name: Circle of Life 14, Porfiry 18, Detectives 9, Princess 5,
Emerald/Ruby 4, Amber/Steel 2.

| 422 complete turns | human | bot |
| --- | --- | --- |
| quests | 371 | 446 |
| challenges | 208 | 207 |
| activated abilities | 79 | 52 |
| turns with 2+ challenges on one target | 20 | 19 (11 of them the same turns) |

- **Challenges are level.** Focus fire holds up: 19 gang turns against the humans' 20.
- **The bot still quests more (446 vs 371).** Humans kept home 68 characters that the bot quested with, about the
  same rate per turn as the evening batch (0.16 vs 0.17). 66% of those were exposed to a free kill, against 55% for
  characters both quested with. At `expose=0.01` the penalty is too light to change this. It is the weight that cost
  nothing on the ladder, and heavier weights lost a little against the bots.
- **Abilities still trail (79 vs 52).** The usual cards again: Retro Evolution Device 10 vs 3, Pluto - Friendly
  Pooch 10 vs 5, Junior Woodchuck Guidebook 5 vs 1, Demona 8 vs 5.
- Two more alternate printings now map to their Core cards: Stitch - Carefree Surfer 1-206 and Stitch - Rock Star
  9-DIS-3. Two set-14 ids (14-207, 14-221) still have no name in the logs.
- `turns-night.jsonl` holds the 473 turns.

## Deep batch (14 games) and an engine check over all 230 games

**14 more spectated games** (ids 01a263d0 to 01a263ff, S14 BO1, average rating 1,930 to 2,320), 2 of them from
the start to a result. 130 turns were replayed through `mooo+search` (`turns-deep.jsonl`). On top of that, every
move of all 230 logged games (221 spectated) was checked against our rules engine.

**Engine check: the live overlay lost "pay N less for the next character".** Of 172 moves our engine called
illegal, 112 were plays the player "couldn't afford", and in 48 of them Grandmother Willow was on the board (also
Hamm - Piggy Bank, Pluto - Friendly Pooch, Akood et Emuti). duels.ink snapshots don't carry these discounts. Replays
got them from their log lines, but the live path (`advisor/duels.py to_state`, used by the overlay server and by
`tools/human_games.py`) had no logs, so the sim and the live advisor thought the player was short on ink.
`advisor/duels.py LiveDiscounts` now follows them from each snapshot's `lastAction`: Willow (start of turn and when
played, once a turn), Pluto, Lantern, Hamm ({E}), Akood et Emuti, Mr. Manchas (quest) and Duckburg - Funso's
Funzone (quest there). A character play spends them; the turn's end clears them. The overlay server and the
importer both use it. Re-importing the 230 games: illegal moves 172 -> 62, moves the sim agrees with 7,027 ->
7,119. Most of the 62 left come from spectating (the free play from Retro Evolution Device needs the hidden hand)
or from prompts still open in the snapshot. Ancestral Guitar 14-207 now maps to 14-31.

**A bot turn that passed with three free quests.** In 01a263e7 turn 4 the human inked Pocahontas, played Elinor
- Renowned Diplomat and quested with three characters; the bot ended the turn. Its search scored "end" 0.39 and
"quest" 0.35 even at 2,000 rollouts. Played out to the end with MOOO on both sides, "end" won 200 of 200 and
"quest" won 2 of 200. The cause was the rollout bot: after playing Pocahontas its hand was one cheap card and an
uninkable Elinor, and MOOO never inks "the only card it could play", so it sat on 2 ink for the rest of every
rollout. The hand here is the spectator's partial hand (the cards used that turn), so this exact position is
partly the replay's doing, but the trap is real for any small hand.

- New opt-in `+cfg:ink_reach=true` (BotConfig `ink_reach`, `HumanPolicy::ink_step`): ink that card anyway when
  the hand also holds a card above inkwell + 1. With it the rollouts win 200 of 200 after questing, and
  `mooo+search:roll=mooo+cfg:ink_reach=true` plays the human's exact line (ink, Elinor, three quests).
- It changes nothing between bots: 492 paired ladder games of MOOO against cody/matt/mooo, 0 differ. Over 2,005
  spectated turns with it on in the rollouts, 14 plans change and the count gaps to the humans stay the same. So
  it stays opt-in: it fixes rollouts from small hands, not the bots' games.
- The other turns where the bot did nothing (11 of 2,005) are importer artifacts (the state was taken after the
  ink) or positions where every rollout is lost (all candidates 0.0, so "end" wins the tie).

| 2,005 spectated turns, all batches | human | bot |
| --- | --- | --- |
| plays (incl. songs, shifts) | 3,469 | 3,306 |
| quests | 1,943 | 2,355 |
| challenges | 977 | 991 |
| inks | 1,113 | 776 (partial hands, see above) |
| activated abilities | 495 | 381 |
| moves to a location | 111 | 91 |

The standing gaps are unchanged: the bot quests about 20% more than humans and uses fewer activated abilities.
In this batch humans also attacked locations (Land of the Dead) on turns the bot quested instead.


## Newest batch (20 games, 01a26405 to 01a26444)

**20 more spectated games**, imported with the live-discount fix: 145 turns replayed through `mooo+search`
(`turns-newest.jsonl`, which also holds the deep batch's games re-replayed, 01a263ff now longer). Our engine
agrees with 989 of 1,175 checked moves across these 34 games and calls only 9 illegal (0.8%, against 2% before the
fix). Seats the importer could name: Detectives 6, Porfiry 5, Princess 2, Emerald/Ruby 3, Amber/Steel 2,
Circle of Life 1.

| 145 turns | human | bot |
| --- | --- | --- |
| plays | 239 | 224 |
| quests | 154 | 193 |
| challenges | 72 | 79 |
| inks | 76 | 57 (partial hands) |
| activated abilities | 31 | 28 |

- The bot quested 25% more again. This time the characters humans held back were no more exposed than the ones
  they quested with (57% vs 58% open to a free kill), so in this batch it isn't about free kills.
- Abilities are level here (31 vs 28). Retro Evolution Device is still the card humans use most and the bot least
  (4 vs 0), and that's partly the replay: its free play needs the hidden hand.
- Challenges at locations are level over the 34 games (11 vs 10).
- The bot never passed a whole turn in this batch.

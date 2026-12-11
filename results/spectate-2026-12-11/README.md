# Spectated human games, 11 Dec 2026 (29 games, 01a26449 to 01a26561)

New since `results/spectate-2026-12-10` (which ended at 01a26444). Imported with `tools/human_games.py` into a
scratch folder (not `data/human/`, another thread was using it), then every turn replayed through rust `advise`
(`mooo+search`, main 7693b50) with `tools/spectate_vs_bot.py`. 27 spectated games, S14 BO1, average rating
1,965 to 2,318 (top seat 2,419). 9 run from turn 1-2 to a result. 1,392 moves, 1,386 logged exactly.

## Decks (seats, W-L where a result was seen)

| Deck | Seats | W-L |
| --- | --- | --- |
| Ruby aggro (Flash, Vixey, Angel, Broadway, White Rabbit, Woolter & Jesse, Strength of a Raging Fire) | 10 | 7-3 |
| Detectives / Porfiry (Judy, Nick, Elisa Maza, Fangmeyer, Besties Assemble) | 10 | 3-5 |
| Circle of Life (Chernabog, Meilin Lee, Akood et Emuti, Malicious Mean and Scary) | 6 | 3-2 |
| Emerald/Ruby Leviathan | 5 | 2-3 |
| Amethyst/Steel Demona + Merlin's Shop | 5 | 3-2 |
| Princess (Aurora, Pocahontas, Dale, David, Mike Wazowski) | 4 | 2-2 |
| Darkwing Duck Steel/Sapphire (Darkwing & Launchpad, The Terror That Flaps, Three Arrows, Merida) | 4 | 1-3 |
| Rivera Family Photo self-mill (Liquidator, Vincenzo, Torn Corner) | 1 | 1-0 |
| other | 9 | 1-3 |

The importer's deck labels named only ~13 of 54 seats; Ruby aggro, Darkwing and the Photo deck have no label yet.

## Human turns vs mooo+search

190 complete turns where the bot planned to the end of the turn (plans stop early at draws; 81 turns did):

| | human | bot |
| --- | --- | --- |
| plays (incl. songs) | 266 | 228 |
| quests | 179 | 210 |
| challenges | 91 | 83 |
| inks | 102 | 101 |
| activated abilities | 20 | 6 |
| moves to a location | 4 | 0 |
| turns with 2+ challenges on one target | 8 | 5 (3 the same) |

Identical lines: 38 of 190. Over all 271 turns: Merlin's Shop moves 10 vs 3, attacks on an opposing Shop 4 vs 1.
Hold-back check: of 152 characters the bot quested with, humans kept 16 home (11%), no more exposed than the rest.

## Findings

1. **New: the search passes a won turn when its deck is small (deck-out in rollouts).** 01a2644c-d5a8 turn 28,
   Emerald/Ruby with Rivera Family Photo, 2 Torn Corners, 10 cards left in deck, 10 ink. The human used Photo,
   challenged with Tod, played Olaf and fired Retro Evolution Device, and won on lore at turn 35. The bot ended the
   turn: every action scored 0.0-0.08, "end" 0.24-0.82, and the scores swing between seeds. With deck_count set to
   20 or 40 in the same position, every action scores 0.93-0.99 and the bot plays Olaf and activates the items. So
   MOOO rollouts keep drawing (Torn Corner, cantrips) and mill themselves out. Fix idea: in the rollout policy,
   skip optional draws / self-mill when deck_count is below about 2x the turns left to the lore goal, and pick
   Photo's lore mode over its mill mode then.
2. **Locations, again.** Humans moved into Merlin's Shop 10 times to the bot's 3 and attacked opposing Shops 4 times
   to 1 (01a26463 turns 6 and 10: Judy / Nick into the Shop while the bot quested or passed). Same gap as the
   10 Dec report's item 2.
3. **The bot still quests ~17% more and challenges a little less.** Many differences are humans removing the
   Detectives' engine pieces (Judy, Nick) with 2-3 attackers (01a26464 turns 10, 16, 20).
4. **Abilities gap is partly the replay tool.** Angel - Experiment 624's discard-for-2-damage: 12 vs 1. The partial
   hand holds only cards the human played or inked, never the card discarded to Angel, so the bot often has nothing
   to discard. Tool fix: add cards that went from hand to discard through an ability to the partial hand.
5. **Sim check:** 919 of 1,103 checked moves ok, 8 illegal. Rivera Family Photo "diverged" 14 times only because the
   lore shows up one snapshot later in the spectator feed (checked in 01a26480-544e), not a rules bug.

## Fixes (branch claude/spectate-gaps-fix)

Hayden asked to fix all four findings. What changed and what it did:

1. **Deck-out guard** (`eval::deck_short`, BotConfig `deck_out`, default 5 for roster bots, `-nodeckout` off). `evaluate`
   subtracts 5 per card the deck is short of one draw per turn left (the faster race clock, capped at 12) plus 3.
   Optional draws and self-mill now score as a loss when the deck runs low. In 01a2644c-d5a8 turn 28 the bot
   passed in 8 of 12 seeds before and in 0 of 12 after; it plays Olaf and uses the items like the human. (Weight 2
   still passed 3 of 12.)
2. **Move first** (`sanity::move_first`, BotConfig `move_first`, `-nomovefirst` off). Before a quest or challenge with a
   character, or before ending the turn, the bot moves into one of its own locations whose "moves here" trigger
   pays now (Merlin's Shop: a card and a lore), if the move keeps ink for the plays still available or pays 2+.
   It applies to the bot's own moves, not inside rollouts. Bot moves on the 271 spectated turns went from 3 to 5
   (humans 10); most of the rest are turns where the bot spent the ink on a character instead.
3. **Three on one** (`focus::triples`): the search also offers a line of three challenges on a target no pair can
   banish. On the spectated turns the bot's gang-up turns stayed at 6 (humans 9): the line is offered, but the
   rollouts in those (mostly lost) positions don't rate it higher. The quest-rate gap is unchanged (238 vs 256 over
   all turns, 211 vs 179 on fully planned turns).
4. **Replay tool** (`tools/spectate_vs_bot.py`): cards discarded from hand to pay an ability ("discard a card to",
   e.g. Angel - Experiment 624) now go in the partial hand, read from the next logged turn's discard
   (`--no-ability-discards` for the old behaviour). Found in 7 of 12 Angel turns. Bot Angel uses went 1 to 3 (humans 9).

The ladder gauntlet is pinned with `-nodeckout-nomovefirst` (results/ladder/ladder.json). Paired ladder check,
`mooo+search` before and after, 12 blocks against cody, matt and mooo (120 games, same seeds): 72.5% before,
74.2% after, **+1.7 ± 1.1 points**, only 2 games changed. The deck-out guard alone changed 0 games. These spots are
rare in bot games, so the gain is small and mostly within noise. `cargo test --release --tests` passes, and the
Python vs Rust bot parity trace (cody vs mooo -v4) is identical.

`turns-after.jsonl` is the spectated replay with the fixes, in the same format as `turns.jsonl`.

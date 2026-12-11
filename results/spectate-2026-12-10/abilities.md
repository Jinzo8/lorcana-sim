# Activated abilities: humans 495, bot 381 (spectated turns)

The gap from the spectated batches, card by card on the turns where the human used an ability (323 turns):

| card | human | bot | bot, with free plays in hand |
| --- | --- | --- | --- |
| The Torn Corner (draw) | 144 | 115 | 112 |
| Rivera Family Photo | 91 | 91 | 93 |
| Retro Evolution Device (free play) | 75 | 18 | 38 |
| Junior Woodchuck Guidebook (draw 2) | 33 | 15 | 12 |
| Dumbo - Ninth Wonder, and its ability on other Evasive characters (draw + lore) | 37 | 22 | 17 |
| Pluto - Friendly Pooch (next character costs 1 less) | 23 | 12 | 12 |
| Demona - Imperious Spellcaster (discard cost) | 20 | 9 | 10 |
| Angel - Experiment 624 (discard cost) | 14 | 1 | 3 |

**Most of this gap comes from the replay itself, not from the bot.** `tools/spectate_vs_bot.py` gives the bot only the cards
the human used that turn:

- **Draws are worth nothing in the replay.** The cards a human drew with Torn Corner, Guidebook or Dumbo are already in
  the bot's hand. In 01a2619b turn 25 the human played two Guidebooks, drew, and played what they drew; the bot just
  played those cards.
- **Discard costs have nothing to discard.** Angel's GOOD AIM and Demona discard a card the log doesn't name.
- **Free plays need the hidden card.** Retro Evolution Device plays a character from the hand, and the log doesn't
  name it. The new `--free-plays` flag adds the characters that entered play that turn without a logged play, read
  from the next turn's position. Device uses go from 18 to 38 of the humans' 75.

**Direct check in bot games.** `rust/src/bin/abilwaste.rs` (`abilwaste <bot> <games per deck pair> [decks]`) counts,
per card, how often a bot ends its turn with an activated ability it could still use. MOOO, 243 games on the proven
decks plus 96 on Emerald/Ruby and Detectives:

| card | used | turns ended with it still usable |
| --- | --- | --- |
| The Torn Corner | 320 | 5 with 10+ cards in discard (88 more with fewer, where it does nothing) |
| Rivera Family Photo | 377 | 2 |
| Junior Woodchuck Guidebook | 78 | 1 |
| Dumbo - Ninth Wonder | 91 | 0 |
| Retro Evolution Device | 313 | 68 (often held for the Leviathan line) |
| Pluto - Friendly Pooch | 121 | 38 (no character left to play) |
| Demona - Imperious Spellcaster | 42 | 47 (discard cost) |
| Jasmine - Fearless Princess | **0** | 35 (discard for Challenger +3: never used) |

The bot doesn't leave the draw and lore abilities unused when it has spare ink. The one ability it never uses is
Jasmine's discard-for-Challenger, which humans used once in all the spectated games.

**Next step that would measure this properly:** replay Hayden's own games, where the full hand is known (8,400
replays, hands rebuilt by the hand-synergy thread's `tools/hand_ink_data.py`), through the bot, as
`spectate_vs_bot.py` does with partial hands.

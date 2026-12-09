# Rules review of logged sim games (2026-12-09)

The 240-game generations round-robin (`tools/gen_sim.py`) saved results only, no game logs, so 36 logged games
were played: Optimus vs Megatron, one game per pairing of the 8 decks (`python tools/review_games.py`). Every
log prints both boards at the start of each turn. The logs were read turn by turn, then every card with an
ability in the 8 decks (94 cards) was checked against its printed text in small built positions.
`tools/rules_audit.py` found no invariant breaks in 400 greedy and 24 Optimus vs Megatron games, before and after.

## Fixed

| # | Bug | Evidence | Fix |
| --- | --- | --- | --- |
| 1 | Shifted characters that leave play to the hand, deck or inkwell left the cards under them in the discard. CR 5.1.1.7: if the top card in a stack leaves play, all cards in the stack move to the same zone. | Game `g010` (circle-of-life vs emerald-amethyst-red), T10: Chernabog shuffled Luisa - Confident Climber into the deck, the Luisa - Pushing Through under her went to the discard, and DARK DANCE let her owner play it back for free. Milo Thatch, Hades and every parsed bounce, tuck or ink effect did the same. | `generic._leave_play(g, u, zone)` sends the stack where the top card goes; every caller passes its zone. |
| 2 | Judy Hopps - On the Case: HIDDEN CLUES did nothing (stub from before the decks had items). | Probe: with Higgins in play and Rivera Family Photo on their side, the Photo stayed in play. Detectives and Porfiry run her; both emerald decks run Rivera Family Photo, The Torn Corner, Retro Evolution Device or Junior Woodchuck Guidebook. | With another Detective in play, may put chosen item into its player's inkwell, exerted. |
| 3 | Aladdin - Doing His Part: CLEAR IT OUT did nothing (same stub). | Probe: Junior Woodchuck Guidebook survived Aladdin with 3 ink up. Circle of Life, Princess and Emerald-Amethyst-Red run him. | May pay 1 to banish chosen item. |
| 4 | Aladdin & Genie - Mischievous Pals drew 1 card when no cards were put on the bottom. "If you do" needs the first part to happen (CR 6.1.5.1). | Probe: hand of 2 cheap cards, nothing put on the bottom, hand went 2 to 3. | Draws only when at least 1 card goes to the bottom. |
| 5 | Lilo - Bundled Up ignored damage counters put on her (Malicious, Mean, and Scary) and damage moved to her. CR 1.9.1.5: a character takes damage when damage is dealt to, put on, or moved to it. | Probe: Malicious on the opponent's turn put 1 on Lilo. Amber-Steel (Lilo) vs Circle of Life (Malicious) is a common pairing. | `put_damage` checks "would take damage" replacements (`abilities.prevent_take`). Resist and "dealt damage" shields still don't apply. |
| 6 | Max Goof - Chart Topper replaying a song from the discard didn't count as playing it, so "whenever you play an action/song" triggers on other cards (parsed cards, Buzz-style) missed it. | Code read: `replay_song_from_discard` skipped `_count_play` and `after_play_any`. | Counts the play and fires the triggers. |
| 7 | Log label: Pluto's GOOD DOG was logged as Hamm's LOOSE CHANGE. | Every game with Pluto. | Label only. |

Regression tests: `tests/test_sim_review_fixes.py` (6 of 7 fail on main).

## Checked and correct

Shift (keeps damage, exerted and dry state; Luisa's 3-damage I CAN TAKE IT in `g010` T7 adds up), ink drops
(persist across turns, Mickey Best in Town gives both players one, matches the Hyperia City rules), Adventurous,
Dale's Spike Suit (both attacking and defending), Judy Lead Detective (Alert and Resist only on her player's
turn), two Grandmother Willows stacking, Toulouse, Pocahontas Peacekeeper, Strange Things, Mickey Expedition
Leader's -2 strength until the start of the next turn, Lionheart, Gaston and Above the Crowd respecting Ward,
Leviathan's 10-strength total, Retro Evolution Device, Olaf and Stegmutt costs, Max Goof Karaoke Star,
Clawhauser, Pudge with Lilo & Stitch, Angel's Underdog, Lilo Snow Artist, Mickey Amber Champion (+2 willpower,
Singer 8), Don Karnage (ignores Resist, -1 lore while exerted), Belle, Elinor, Nick Wilde (shift counts as
playing), Milo and Lyle's discard count, Mike Wazowski, Mowgli, Elisa Maza, Ursula, Lenny, Chernabog,
Roller Bob, Taran, Buzz, Ariel's once-per-turn draw, Rivera Family Photo and The Torn Corner, Sabotage,
Finnick, Junior Woodchuck Guidebook, Another Tale to Spin, Everyone Knows Juanita, Phillip, To Wither a Flower,
Strength of a Raging Fire, The Horseman Strikes!, deck-out at end of turn (CR 1.8.1.2).

## Choices made by fixed rules, not by the player (changed later the same day)

- Hades - Looking for a Deal (the opponent's tuck-or-let-them-draw answer), Hercules - Young Rescuer's discard,
  Belle - Snowfield Strategist's inking and Aladdin & Genie's bottoming used to be fixed rules. They now go through
  `Game.decide(..., apply=...)`: the deciding player's AI tries each answer on copies of the game (its hidden
  information re-dealt) and keeps the old rule unless another answer is better by `decide_margin` (0.5).
  Aladdin & Genie picks among: nothing, cards it can't cast for 1-4+ turns, every uninkable card.
  `feat: ["fixed_choices"]` restores the old rules. AIs without `decide()` (Megatron) still use the old rules.
- Elinor and Lyle log their trigger at the end of every turn, even when the condition fails and nothing happens.

## Round 2: cards the benchmark decks don't play

The benchmark decks hold 94 cards. 105 more show up in S14 human games (`lorcana/data/human_ink.json`); 24 of
those are not in the sim's card list (old printings). Seven review decks (`REVIEW_DECKS` in `lorcana/decks.py`,
4 copies of 15 cards each, not tuned) put the other 105 in play: `python tools/review_games.py --set review`
writes one logged Optimus vs Megatron game per pairing (28). `tools/rules_audit.py` over 400 greedy games with
them found no invariant breaks or crashes.

| # | Bug | Evidence | Fix |
| --- | --- | --- | --- |
| 1 | Optimus crashed (IndexError in the human policy net) whenever the deck list grows. `_human_logp` and the policy-net player indexed cards with `encode.vocab()`, which is rebuilt from `DECKS`, instead of the net's own training vocabulary. | 6 of the 28 review games crashed on Optimus' first move with a new card. | Card indexes come from the net (`_net_cards`). Same moves as before on the benchmark decks (the two vocabularies are equal there). |
| 2 | Duo Shift worked onto a single character, so Mickey Mouse & Minnie Mouse - Adventuring Duo (Duo Shift 0) went onto any one Mickey or Minnie for free. Attack of the Vine release notes: Duo Shift needs two characters, one with each name; Combo Shift can use one or two. | Probe: the Duo was offered as a free shift onto Mickey Mouse - Expedition Leader alone. | Duo Shift needs one of each name; Combo Shift also offers both. Shifting onto two: exerted if either was, drying if either was, both cards go under. |

Checked and correct (about 70 cards): Stone by Day and Angela, Time to Go!, Might Solve a Mystery, Della's Moon
Lullaby, Cheshire Cat, Flynn Rider, Liquidator, Beast at a location, Elsa - Ice Artisan, Scrooge's Counting House,
Mickey - Bob Cratchit (both abilities), Rex, Wind-Up Frog, Dangerous Plan, Casa Madrigal, Jessie, The Queen, Woody -
Town Sheriff (must quest), Red Alert, We've Got a Lot to Do!, Mulan - Elite Archer's Triple Shot, Mickey & Minnie's
Thinking of You, Peter Pan & Tinker Bell, Madam Mim, Merlin's Shop (once per turn), Dumbo, Demona - Scourge, Goliath
(both), Owen Burnett and Tigger (locations too), Mushu, Sisu, The Terror That Flaps, Maleficent - Monstrous Dragon
(Ward), Mickey - Brave Little Prince, Pepita and Land of the Dead, White Rabbit, Vixey, Miguel, Ohana, Angel -
Experiment 624, Lost in the Woods, Sudden Chill, A Pirate's Life, World's Greatest Criminal Mind, Héctor, Powerline's
Mash-Up, Remember Me, Donald Duck - Fred Honeywell, Cinderella, Everything Else Is Obsolete, Aurora - Delightful
Musician, Ancestral Guitar, Marie, Alice, Tramp, Belle - Reflective Writer, Sulley & Boo, Stitch - Carefree Snowboarder.

Not changed:
- Mulan - Martial Arts Master (and other hand-written "chosen character" buffs) only offer your own characters.
- Abilities triggered by events (Fergus, Bambi, Mulan's Triple Shot, Héctor) log their name every time the event
  happens, even when it isn't their character and nothing resolves, so logs look busier than the game was.

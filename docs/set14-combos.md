# Set 14 (Hyperia City) combos for the AI

Set 14 is **Hyperia City** (Core format = sets 9-14). All 204 of its cards are already in the engine
(`lorcana/data/core_cards.json`), so every combo below can be played; the question is only whether the AI
sees it.

The AI's combo look-ahead (`combo14_payoff` in `lorcana/ai.py`, feature `combo14`) scores a set-up play by
the best position after it **plus one payoff play this turn**, so a play that looks weak on its own (a 1-drop
before Judy) is ranked by what it unlocks. It also feeds the greedy rest-of-turn the look-ahead uses.

## Implemented (feature `combo14`, on by default)

Two-play lines: the set-up play is scored by its best payoff play this turn (`combo14_payoff` in `lorcana/ai.py`).

| # | Set-up | Payoff this turn | Source |
|---|--------|------------------|--------|
| 1 | Any character first | Judy Hopps - Always Vigilant (banish 5+ STR), Judy Hopps - Day Camp Instructor (ramp), Clawhauser - Safety Officer, Nick Wilde - Toy Drive Officer: all need "another character played this turn" | [prerelease guide](https://aftermidnighttavern.com/guides/prerelease/hyperia-city/); Detectives in the [tier list](https://aftermidnighttavern.com/guides/meta/hyperia-city-tier-list/) |
| 2 | Characters first (go wide) | Strength of a Raging Fire (damage = your characters) | Emerald/Steel in the [tier list](https://aftermidnighttavern.com/guides/meta/hyperia-city-tier-list/) |
| 3 | Don Karnage - Debonair Pirate, Berlioz - Tiny Rascal, Pirate Plane, Horace, Malicious, Mean, and Scary | Air Drop, Horace, Mim's Malice, To Wither a Flower, Prince Phillip, Shere Khan - Fearsome Tiger, or a challenge | [prerelease guide](https://aftermidnighttavern.com/guides/prerelease/hyperia-city/); Circle of Life sweep in the [tier list](https://aftermidnighttavern.com/guides/meta/hyperia-city-tier-list/) |
| 4 | A challenge | Finish the survivor: Air Drop, Horace, Berlioz, Pirate Plane, Mim's Malice, Jousting Match, Angel - Experiment 624 | [prerelease guide](https://aftermidnighttavern.com/guides/prerelease/hyperia-city/) ("challenge first, then ...") |
| 5 | Don Karnage - Khan's Courier | Shift Don Karnage - Debonair Pirate onto it for 4 | Retro Device / Circle in the [tier list](https://aftermidnighttavern.com/guides/meta/hyperia-city-tier-list/) |
| 6 | Pluto - Friendly Pooch, Grandmother Willow, Aurora - Holding Court (quest) | A bigger character for less (Elinor - Renowned Diplomat by turn 3) | Princess Aggro in the [tier list](https://aftermidnighttavern.com/guides/meta/hyperia-city-tier-list/) (84% of 2,877 games) |
| 7 | A song (cost 3 or less) | Aurora - Delightful Musician returns it | card text |
| 7b | A song with Miguel Rivera - Street Musician, Héctor Rivera - Gone to Pieces, Powerline - Megastar or Meilin Lee - Ecstatic Fan in play | Quest / sing again / spend Meilin's ink drop | [prerelease guide](https://aftermidnighttavern.com/guides/prerelease/hyperia-city/) (Singers) |
| 8 | Max Goof - Karaoke Star (discard a song, draw 2) | Max Goof - Chart Topper quests and replays it | Circle of Life in the [tier list](https://aftermidnighttavern.com/guides/meta/hyperia-city-tier-list/) |
| 9 | Ink drop makers: Shere Khan - Opportunistic Tycoon, Merlin - Ink Drop Tinkerer, Baymax - Lab Assistant, Fred - Awesome Boss, Meilin Lee - Ecstatic Fan, Mickey Mouse - Best in Town | Jousting Match, Wasabi - Future Thinker, Madam Mim - Resourceful Trickster / Bauble Chaser, Sir Kay, Wasabi - Called into Battle | [prerelease guide](https://aftermidnighttavern.com/guides/prerelease/hyperia-city/) (ink drop combos) |
| 10 | Mill (Rivera Family Photo, Héctor Rivera - Street Musician, Though I Have to Say Goodbye) with 6+ in discard | Dante, Pepita - Imelda's Right Hand, Everyone Knows Juanita, Rivera Family Photo lore (10+ discard) | [prerelease guide](https://aftermidnighttavern.com/guides/prerelease/hyperia-city/) (Coco discard) |
| 11 | Demona - Imperious Spellcaster, Goliath - Transformed Warrior, Demona - Scourge of the Wyvern Clan, Shere Khan - Khan Industries CEO | A challenge or quest | Amethyst/Ruby Demona in the [tier list](https://aftermidnighttavern.com/guides/meta/hyperia-city-tier-list/) |

Evaluation terms (weight `combo14`, default 1.0):
- **Toulouse - Rough and Tumble lock**: while the opponent can't play actions, +0.5 per action in their discard (max 4), i.e. it's worth more against action decks such as Circle of Life.
- **Stone by Day**: exerted Gargoyles count half while their owner holds 3+ cards (they won't ready), unless Angela - Night Warrior is out.

`KEY_CARDS` (kept out of the inkwell when `combo_ink` is on): Don Karnage - Debonair Pirate 2.0, Air Drop 1.0.

Not a two-play line, so left to the normal search: cheap Singers (Gazelle - Pop Diva, Peg, Max Goof - Music Lover, Ernesto) singing big songs, since a Singer can't sing the turn it's played and singing is already a searched action; Hyperia City Express / locations.

## Strength check

See `results/combo14/`. Measured with `h2h_all.py` (paired duplicate format, all pool deck pairings).
Only the pool decks' set 14 cards matter for the number: Judy Always Vigilant / Day Camp Instructor
(Porfiry), Clawhauser (Amber/Steel), Don Karnage (Circle of Life).

**First version (4 combos, off by default), 400 games:** 49.8% ± 1.8 vs Optimus, neutral.

**All combos, on by default, 400 games:** Optimus (with `combo14`) vs Optimus without it (`no_combo14`,
`w: {combo14: 0}`) = **49.8% ± 2.3**, neutral: no measurable gain or loss on the current 5-deck pool, which has
few set 14 combo cards. Kept on (Hayden, 2026-12-07) so the AI uses these lines when it meets them. Turn off
with `{"kw": {"feat": ["no_combo14"]}, "w": {"combo14": 0}}`.

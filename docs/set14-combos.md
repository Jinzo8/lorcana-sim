# Set 14 (Hyperia City) combos for the AI

Set 14 is **Hyperia City** (Core format = sets 9-14). All 204 of its cards are already in the engine
(`lorcana/data/core_cards.json`), so every combo below can be played; the question is only whether the AI
sees it.

The AI's combo look-ahead (`combo14_payoff` in `lorcana/ai.py`, feature `combo14`) scores a set-up play by
the best position after it **plus one payoff play this turn**, so a play that looks weak on its own (a 1-drop
before Judy) is ranked by what it unlocks. It also feeds the greedy rest-of-turn the look-ahead uses.

## Implemented (feature `combo14`)

| # | Set-up | Payoff this turn | Source |
|---|--------|------------------|--------|
| 1 | Any character first | Judy Hopps - Always Vigilant (banish a 5+ STR character), Judy Hopps - Day Camp Instructor (ramp), Clawhauser - Safety Officer (can't be played otherwise): all need "another character played this turn" | [aftermidnighttavern prerelease guide](https://aftermidnighttavern.com/guides/prerelease/hyperia-city/) ("any cheap character works as the setup"); Detectives in the [Hyperia City tier list](https://aftermidnighttavern.com/guides/meta/hyperia-city-tier-list/) |
| 2 | Sing / cast a song costing 3 or less | Aurora - Delightful Musician returns that song to hand | card text; Amber song decks in the [tier list](https://aftermidnighttavern.com/guides/meta/hyperia-city-tier-list/) |
| 3 | Don Karnage - Debonair Pirate (1 damage to every opposing character), Berlioz - Tiny Rascal, Pirate Plane, Malicious, Mean, and Scary | Air Drop (5 damage to a damaged character), Horace - Clumsy Clod, Mim's Malice, To Wither a Flower, Prince Phillip, or a challenge into the softened character | [prerelease guide](https://aftermidnighttavern.com/guides/prerelease/hyperia-city/) ("Don Karnage ... Follow with Air Drop, and Horace adds more damage"; "challenge first, then ... Berlioz or Pirate Plane to finish"); Circle of Life sweep in the [tier list](https://aftermidnighttavern.com/guides/meta/hyperia-city-tier-list/) |
| 4 | Shere Khan - Khan Industries CEO (a character can challenge ready characters) | A challenge this turn (and the CEO's ink drop when it banishes) | card text |

Also added to `KEY_CARDS` (kept out of the inkwell when `combo_ink` is on): Don Karnage - Debonair Pirate 2.0, Air Drop 1.0.

## Found but not implemented

| Combo | Why not |
|-------|---------|
| Don Karnage - Debonair Pirate shifted for 4 onto Don Karnage - Khan's Courier ([tier list](https://aftermidnighttavern.com/guides/meta/hyperia-city-tier-list/), Retro Device) | Shift is already a normal play the AI searches; Courier isn't in any pool deck |
| Toulouse - Rough and Tumble: opponents can't play actions until your next turn; vs Circle of Life (Malicious, Wither, Circle are all actions) | Value is in denying the opponent's hidden hand; the look-ahead's greedy opponent reply already plays (or can't play) actions. Needs an opponent model to value well |
| Princess Aggro: Pluto - Friendly Pooch, Grandmother Willow, Aurora - Holding Court reduce cost, then Elinor - Renowned Diplomat by turn 3 (84% of 2,877 games) | Elinor and the reducers are sets 9-12, not 14; no pool deck. Easy to add as a combo14-style entry later |
| Gargoyles (Demona - Imperious Spellcaster, Goliath - Transformed Warrior, Lexington, Brooklyn): Stone by Day needs fewer than 3 cards in hand | A hand-size plan over several turns, not a two-play line |
| Ink drop payoffs (Madam Mim - Bauble Chaser, Sir Kay, Wasabi, Jousting Match, Merlin - Ink Drop Tinkerer) | Engine/eval already value ink drops (`ink_drop` weight); no pool deck uses them |
| Coco discard (Pepita - Imelda's Right Hand, Dante, Rivera Family Photo: 10+ cards in discard) | Multi-turn; no pool deck |
| Cheap Singers into big songs (Gazelle, Peg, Max Goof - Music Lover, Meilin Lee - Ecstatic Fan) | Singing is already a normal action the search compares |

## Strength check

See `results/combo14/`. Measured with `h2h_all.py` (paired duplicate format, all pool deck pairings).
Only the pool decks' set 14 cards matter for the number: Judy Always Vigilant / Day Camp Instructor
(Porfiry), Clawhauser (Amber/Steel), Don Karnage (Circle of Life).

**Result (2026-12-07, 400 games):** Optimus + `combo14` vs Optimus = **49.8% ± 1.8** (paired). Neutral: in most
pairings both AIs made identical choices (50.0% ± 0.0), because the existing look-ahead already tries the
cheap character before Judy in its rollouts, and the pool decks hold few set 14 combo cards. So `combo14`
stays **off by default**; turn it on with `{"kw": {"feat": ["combo14"]}}`. It should matter more once the
pool has set 14 decks built around these lines (Emerald/Steel, Princess Aggro, Detectives with Air Drop).

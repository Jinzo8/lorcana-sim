# Megatron vs Optimus on the newest decks: 1,000 logged games (2026-12-07)

Pool: Princess Aggro (`princess-aggro-worlds`), Emerald/Ruby Leviathan (`emerald-ruby-worlds`), Emerald/Amethyst
Retro Evolution Device (`emerald-amethyst-red`): every pairing and mirror, blocks of 4 games sharing a seed (each
AI plays each deck, going first and second). `python tools/mvo_sim.py --games 500 --out results/mvo/r1`.

- `r1` (games 0-499): the sim as on main (with ai.py repaired so it loads).
- `r2` (games 500-999): after the fixes below (except the final CALMING WORDS lock, see 4).

## Results

| | Games 1-500 (before) | Games 501-1000 (after) |
| --- | --- | --- |
| Megatron vs Optimus | 55.4% ± 4.4 | 54.4% ± 4.4 |
| Leviathan vs Retro Device | 0 / 84 | 10 / 84 (12%) |
| Leviathan vs Princess Aggro | 0 / 84 | 10 / 84 (12%) |
| Retro Device vs Princess Aggro | 27 / 84 (32%) | 33 / 84 (39%) |
| Olaf plays, average ink paid | 71, 8.0 | 542, 3.8 |
| The Leviathan played | 106 (18 free via Device) | 240 (161 free via Device) |
| Retro Evolution Device uses with nothing played | 44 of 159 | 0 of 317 |
| Cards bottomed per mulligan: Princess / Leviathan / Retro (Optimus) | 4.6 / 1.0 / 3.0 | 2.9 / 3.7 / 2.8 |

## Mistakes found and fixed

1. **Olaf - Snowman of Action and Stegmutt - Clumsy Dinosaur never got cheaper** (`generic.cost_mod`). "For each
   action/item card in your discard" was parsed as a *class* named "action"/"item" on a card, which nothing has,
   so Olaf always cost 9 and Stegmutt 8 (60 of 60 paid plays in r1). This is most of why the Leviathan deck won
   0 of 168 games against the other two decks.
2. **Princess Aggro used Amber/Steel's mulligan data** (`duels_mulligan.deck_key`). It shares 8 of its 17 cards
   with Amber/Steel, which passed the old "8 cards or half the deck" match, so it bottomed 4.6 cards a hand and
   all 7 in 36 of 336 hands (e.g. kept nothing of Pluto, Ursula, Pocahontas, Nani, Elinor, Dale, Elinor). A match
   now needs 75% of the deck's cards.
3. **Retro Evolution Device banished characters for nothing** (`custom._turn_into_dinosaur`). With no character
   in hand costing up to 2 more, both AIs still used it (44 of 159 uses in r1; e.g. game 2 T11, Roller Bob
   banished, nothing played). It is now only offered when there is an upgrade, and it takes the biggest upgrade
   for the least lost (Olaf into The Leviathan, Milo into Phillip) instead of the biggest cost jump.
4. **Pocahontas - Peacekeeper's CALMING WORDS hit one chosen character instead of all.** The same Pocahontas then
   challenged that turn in 10 of 19 cases. First fix: the parser reads a bare plural ("characters can't
   challenge") as every character (changes only this card). r2 still showed 2 of 13 cases where a character
   that entered later (a Rush Taran, a shifted Luisa) challenged, so CALMING WORDS is now a game-wide lock
   (`PlayerState.no_challenges_until`) until the start of the player's next turn.
5. **The three new decks had no duels.ink mulligan data.** Both AIs fell back to the old checklist (Optimus) or
   playouts (Megatron). They now score whole hands with the duels.ink archetype panel's card values
   (`duels_mulligan.panel_values`). The Leviathan deck now bottoms more (3.7 cards) because players keep its
   Leviathan, Phillip, Roller Bob, Torn Corner and Malicious only 5 to 21% of the time.
6. **main did not run**: PR #20's merge left `lorcana/ai.py` with a syntax error and `learned.py` calling an old
   `threatened()` signature.

## AI behaviour worth knowing (not changed)

- Optimus inks or discards Retro Evolution Device often (Leviathan deck: inked 0.9 per game, played 0.6), and
  inks Princess Aggro's 1-drops (Aurora 0.86 per game vs Megatron's 0.31) instead of Lionheart. Two fixes were
  tested head to head, Optimus vs Optimus on this pool (240 games each, `results/mvo/ab/`):
  holding the Device and valuing its upgrades in the evaluation (`w: {retro: 0.5, retro_keep: 2.0}`)
  47.9% ± 2.9, and inking expensive cards before cheap plays (`w: {ink_far: 1.5}`) 48.8% ± 3.2.
  Neither beat the current Optimus, so both stay off.
- Megatron finds the Device lines Optimus misses: it played The Leviathan 0.48 times per game with the
  Leviathan deck vs Optimus's 0.01 (Optimus gets there through the Device inside effects, but rarely sets it up).
- The Leviathan deck is still weak here (12% vs both decks). Its deck list could not be checked against the
  source (lorcanahunter.com page did not load).

## How the decks play (from r2)

- **Princess Aggro** wins fast (average winning turn 12.4, i.e. its 6th turn). Cost reducers (Pluto, Grandmother
  Willow, Aurora for Princess/Queen) let it drop 2 to 3 cheap characters a turn; Elinor (a Queen) pings, gains
  1 lore and draws at the end of every turn with 3+ exerted characters. Mickey Mouse - Best in Town (2 lore for
  1) is its top lore source (5.4 lore a game).
- **Retro Evolution Device** (Emerald/Amethyst) is the control deck: average winning turn 21.9. Milo Thatch (4.1
  lore a game), Luisa Madrigal and Aladdin & Genie quest; Hades, Above the Crowd and Piercing Attack remove; the
  Device turns a 5 into Milo or Milo into Phillip.
- **Leviathan** (Emerald/Ruby) fills the discard with cheap cantrips (Improvise, Inner Strength, Strike a Good
  Match) so Olaf costs 0 to 4 and drains 2 lore, then Device turns Olaf into The Leviathan, which banishes up to
  10 strength of opposing characters. Average winning turn 24.3.

## Follow-up: 100 more games on main after PR 32 (`r3`, games 1000-1099)

Megatron 52.0% ± 9.8. Leviathan 2/16 vs Princess Aggro and 2/16 vs Retro Device; Retro Device 5/16 vs Princess
Aggro. The PR 32 fixes hold: Olaf averaged 3.7 ink over 120 plays, all 50 Retro Evolution Device uses played
a character, and no character challenged under a shifted Pocahontas's CALMING WORDS (the two "CALMING WORDS"
lines followed by a challenge were hard-cast Pocahontas, where it correctly does nothing).

New fix: **Luisa Madrigal - Confident Climber's I CAN TAKE IT** was only offered when another of your characters
was damaged. Moving "up to 1" damage can move none, so with 3+ damage on Luisa herself (say, after she challenges
and survives) you can pay 1 and move all of it to an opposing character. Now offered then too.

Known simplification, not changed: ink-only activated abilities (I CAN TAKE IT among them) are limited to once a
turn in `generic.activated_actions` to keep the AI search finite; the card has no such limit.

## Logic check (2026-12-08)

Scanned games 501-1099 for bad decisions and traced suspects to the code.

- **Hades - Looking for a Deal was backwards** (`custom._hades_deal`). "Draw 2 cards unless that character's player
  puts that card on the bottom of their deck": the opponent bottomed the character when it was worth *more*
  than 2 cards, so in 416 of 453 Hades plays the opponent gave up its character, including Prince Phillip (16),
  Buzz Lightyear (14) and The Leviathan (3). The choice is nuanced (Hayden: players often deny the Retro deck
  the draw, since it runs on cards in hand). `hades_owner_tucks` now follows how strong players decide: can I
  still win without this character, and how likely is it to be removed some other way, against how long I
  need to win. It keeps the character when the lore race is won with it and lost without it; bottoms it when
  the owner wins within 2 turns even without it; otherwise compares the character's board value (halved if
  exerted and banishable anyway, else 8% less per turn the owner still needs) with the 2 cards (1.5x vs a deck
  that has shown it draws a lot, more when that player's hand is nearly empty). In a 48-game check the
  opponent bottomed 27 of 29, mostly Taran, Hades, Aladdin & Genie, Tod.
- **The same keep-or-give-up reasoning now covers other opponent choices** (`custom.keep_worth`, `lore_cost`).
  The race is counted in whole turns, and the active player wins ties, since they quest first.
  - *Do You Want to Build A Snowman?*: the opponent said YES! (3 lore) whenever their board was empty. NO!
    costs them nothing then. They now bottom their least-needed character when it is worth less than the 3
    lore, and they always say NO! when the lore would win the game.
  - *This Is Business*: the opponent let the caster draw whenever they held 0-2 cards. That was the worst
    choice with an empty hand, which reveals for free and gains 2 ink drops. They now weigh their best card
    against the caster's card and ink.
  - "Each opponent chooses and banishes one of their characters" (Be King Undisputed, Sid Phillips, Leviathan's
    Lair): Optimus now gives up the character least needed to win the race.
  - Hades logs now say why: "keeps X (worth 3.8 >= 3.6 cards)". In 96 new games (Retro against Circle of Life,
    Amber/Steel and Princess Aggro), the opponent bottomed 40 of 44 targets and kept Buzz Lightyear twice,
    Ursula and Lilo & Stitch. Phillip was bottomed twice, both times when his owner won the next turn without
    him. The 2 cards are worth 3 to 3.6 here because the Hades deck is the draw-reliant Retro deck.
- Challenges where the attacker dies and the defender lives (59 by Optimus, 81 by Megatron) were mostly games
  already lost (every line scores as a loss, so the choice is arbitrary; e.g. game 516 T12) or set-ups for a
  finisher (game 546: Tod into Lyle, then Malicious, Mean, and Scary banishes Lyle). Not changed.
- Not verified: Aladdin & Genie's SLEIGHT OF HAND draws 1 even when no cards are put on the bottom; whether
  "if you do" is met by putting 0 cards needs a ruling.

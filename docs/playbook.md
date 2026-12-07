# Deck playbook (from the simulator)

Built 2026-12-07 from 500 simulated Bo1 games across all five decks in `lorcana/decks.py` (every pairing
and every mirror, play order alternating), plus about 4,000 head-to-head games used to test AI changes.
Use it as a starting point when piloting these decks on duels.ink.

**How to read the numbers.** "Win when played" is a correlation, not a cause: long games play more cards,
and a card you only cast when you are already winning looks better than it is. Each deck has 200 games,
so a single card figure is good to about ±7 to 10 points, and each matchup (34 games) to about ±17.
The sim AI is decent at tempo play but weak at multi-card combos (see Circle of Life), so a strong human
should beat these numbers with combo decks.

## Matchup table (row deck's win rate, 34 games each, mirrors excluded)

| Deck ↓ vs → | Porfiry | Porfiry v1 | Amber/Steel | Lilo & Stitch | Circle of Life | Overall |
| --- | --- | --- | --- | --- | --- | --- |
| Porfiry | | 38% | 41% | 41% | 59% | 46.5% |
| Porfiry v1 | 62% | | 18% | 15% | 62% | 42.5% |
| Amber/Steel (Worlds #6) | 59% | 82% | | 62% | 91% | 66.0% |
| Lilo & Stitch Songs | 59% | 85% | 38% | | 56% | 56.5% |
| Circle of Life (Worlds #1) | 41% | 38% | 9% | 44% | | 38.5% |

Going first won 52.4% of games overall. It matters most for Amber/Steel (82% first vs 50% second).
Lilo & Stitch is the exception: it did better going second (64%) than first (49%).

## General lessons the sims backed up

- **Stop inking around 5 to 6 when your hand is small and you can already cast everything in it.**
  An AI that kept inking every turn up to 7 lost head-to-head 38.5% to 61.5% over 200 games.
  The cards you keep are worth more than ink you can't use.
- **Ink your removal when it's the weakest card in hand.** Forcing the AI to hold removal and combo
  pieces out of the inkwell lost 45.5% to 54.5% over 200 games. Ink early, and don't save "key" cards
  you can't cast for several turns.
- **Don't end a turn with ink up and a castable character in hand** unless you have a concrete reason.
  This was the clearest misplay in the first 100 games, and fixing it is part of the AI upgrade in
  this PR.
- **Before questing, check who can challenge back.** The old AI often quested its whole board into
  an opponent who could challenge and banish every exerted character for free. If you're not ahead in
  the race, quest only with characters that survive, or that are worth trading.
- **At the start of your turn, count which of their characters are exerted.** Those are free
  challenge targets, and taking them is often worth more than questing.
- **Mulligan harder than feels natural: send back your 4+ drops.** A mulligan learned from 4,496
  simulated keep-7 games (every deck pairing) beat the old "send back only clear excess" checklist
  **56.6% to 43.4% over 800 head-to-head games** (±3.5), and 55.5% (±4.9, 400 games) when it doesn't know
  the opponent's deck, which is the game 1 situation. It usually sends back 2 to 4 cards: it keeps
  1 to 3 cost characters and almost always bottoms 4+ cost cards, removal and combo pieces, hunting for a
  curve. The earlier "mulligan lightly" advice came from comparing hands by how many cards were sent back,
  which likely just showed that bad hands lose (bad hands are the ones that get heavy mulligans). Per-deck lists are below and the full
  tables (play vs draw, by opponent) are in `results/mulligan/keep-values.md`.
- **Reading the per-card keep values.** Each is the change in win chance from keeping that card instead
  of a random replacement, in points. Single-card numbers are roughly ±2 points, so treat the
  ordering of the top and bottom few as reliable and the middle as a coin flip. They describe how the
  sim AI plays, so combo pieces the AI can't use well (Circle of Life) look worse than they are.

## Porfiry (Amber/Sapphire Detectives): 46.5% overall

- **Plan:** a wide board of cheap Detectives that quest for 1 each, with Lead Detective and Fangmeyer as
  the 2-lore payoffs.
- **Best early plays (by your turn 4):** Judy - On the Case (66% win when played early), Nick Wilde -
  Toy Drive Officer, Lead Detective, Elisa Maza.
- **Strongest cards when played:** Daisy Duck (57%), Nick Wilde - Toy Drive Officer (54%), Hamm (53%),
  Gaston (52%), Fangmeyer (52%).
- **Weakest:** Fauna (42%), Pluto (44%), Bagheera (44%), The Horseman Strikes! (46%). Fine to ink.
- **Don't ink:** Lead Detective (31% when inked), Hamm (12% when inked, 17 games), Gaston, Elisa Maza.
- **Matchups:** good against Circle of Life (59%). Even to slightly behind against Amber/Steel and Lilo
  & Stitch (41% each). Against Amber/Steel, challenge Mickey - Expedition Leader and Lilo - Bundled Up
  before they snowball lore.
- **Mulligan (learned):** keep Bagheera, Day Camp Instructor, On the Case, Uncovering Clues, Daisy Duck,
  Hamm and the 1-drops. Send back Gaston, Lead Detective, Always Vigilant, Toy Drive Officer, Fangmeyer and
  The Horseman Strikes!. Against Amber/Steel, go even lower: send back every 4+ and keep Higgins, Pluto
  and Day Camp Instructor (each about +3 to +4 points).

## Porfiry v1: 42.5% overall

- Beats current Porfiry (62%) and Circle of Life (62%), but gets crushed by Amber/Steel (18%) and Lilo &
  Stitch (15%). That's why the current list replaced it.
- **Best cards:** Judy - Uncovering Clues (52%), Day Camp Instructor (50%), Helpful Officer (50%),
  Fangmeyer (49%).
- **Weakest:** The Horseman Strikes! (31%), Besties, Assemble! (37%), Hamm (39%).
- **Mulligan (learned):** On the Case is the best card to keep (+8 points). Then Day Camp Instructor,
  Daisy Duck, Helpful Officer, The Horseman Strikes! and Providing Backup. Always send back Toy Drive Officer
  (-7), Lead Detective, Fangmeyer, Always Vigilant, Gaston and Elisa Maza.

## Amber/Steel (Worlds 2026 #6): 66% overall, the best deck in the sim

- **Plan:** cheap sticky characters (Stitch - Protector of Frogs, Lilo - Snow Artist, Pudge with Lilo
  for free) into Dale - Ready for His Shot and Grandmother Willow discounts, with Strength of a Raging
  Fire as removal.
- **Best early plays:** Nani - Stage Manager (78% when played by turn 4), Dale (75%), Stitch - Protector
  of Frogs (74%), Lilo - Snow Artist.
- **Strongest cards when played:** Nani (73%), Strength of a Raging Fire (72%), Lilo - Snow Artist
  (72%), Dale (71%), Grandmother Willow (70%), Pudge (69%).
- **Don't ink:** Dale (62% when inked vs 71% when played), Mickey - Amber Champion.
- **Fine to ink:** Toulouse, spare Stitch - Protector of Frogs, Mickey - Expedition Leader.
- **Mulligan (learned):** keep Lilo - Bundled Up, Pudge, Stitch - Protector of Frogs, Lilo - Snow Artist,
  Dale and Mike Wazowski. Send back Chief Powhatan (-6 to -8), Mickey - Expedition Leader, Clawhauser,
  and usually Nani, Strength of a Raging Fire and Mickey - Amber Champion: they are good cards, but not in
  your opening 7. Toulouse and Thomas are fine to send back for a better 1 to 2 drop.
- **Play order matters most for this deck:** 82% going first, 50% going second.

## Lilo & Stitch Songs (duels.ink bot list): 56.5% overall

- **Plan:** Lilo & Stitch - Fun-Loving Friends shifted early, with singers powering removal songs.
- **Best early plays:** Pleakley (73% when played by turn 4), Lilo - Snow Artist, Strength of a Raging
  Fire, Lilo & Stitch - Fun-Loving Friends (68%).
- **Strongest cards when played:** Pleakley (68%), Lilo - Bundled Up (64%), Angel - Siren Singer (63%),
  Lilo & Stitch - Fun-Loving Friends (63%).
- **Weakest:** World's Greatest Criminal Mind (33%), Chief Powhatan (43%), Mowgli (47%), Goliath (48%).
- **Matchups:** crushes Porfiry v1 (85%), beats Porfiry (59%), loses to Amber/Steel (38%). Better going
  second (64%) than first (49%) in the sim, likely because Angel - Siren Singer's discount only works
  on the draw.
- **Mulligan (learned):** keep Stitch - Protector of Frogs, Lilo - Patient Weaver, Ursula - Vanessa,
  Grandmother Willow, Meilin Lee and Angel - Siren Singer. Send back Ariel, Strength of a Raging Fire,
  Stitch - Carefree Snowboarder, Goliath, Chief Powhatan and Pleakley. (Look at This Family scores well,
  but it is a single copy, so read that as noise.)

## Circle of Life (Worlds 2026 #1 Emerald/Amber): 38.5% in the sim, so the AI underplays it

This deck went 6-0 at Worlds. Its sim result is low because the AI doesn't set up the combo well.
The data shows what matters:

- **When Circle of Life resolved, the deck won 74%** (23 of 31). **When Prince Phillip was played, 72%**
  (18 of 25). With neither, it's a below-average midrange deck.
- **The combo:** Malicious, Mean, and Scary puts 1 damage on every opposing character, then Prince
  Phillip banishes every damaged opposing character. Reach Phillip by casting him for 9, or by putting
  him in the discard (Tod, Strike a Good Match or Milo discards) and singing Circle of Life (Sing
  Together 8) to play him for free. To Wither a Flower finishes damaged boards.
- **Played without the combo, the pieces are bad:** Malicious alone 34%, To Wither a Flower 39%,
  Strike a Good Match 33%. Hold Malicious until Phillip can follow in the same turn, or the same turn as
  To Wither a Flower.
- **Inking:** the AI inked Malicious in 128 games and won only 36% of them. Keep one Malicious and
  Circle of Life. Ariel, Max Goof - Karaoke Star and extra Phillips cost the least when inked
  (47 to 57% win when inked).
- **Matchups:** hopeless in the sim against Amber/Steel (9%: their cheap characters rebuild after a
  wipe, and they pressure early). Close to even against everything else.
- **Mulligan (learned, sim AI):** keep Meilin Lee, Chernabog, Akood et Emuti, Don Karnage and Lenny.
  Send back Prince Phillip, To Wither a Flower, Malicious, Angel and Strike a Good Match. This is the
  mulligan for an AI that rarely assembles the combo. A human who can set up Malicious into Phillip should
  keep one Malicious alongside the early plays.

## Where the AI still falls short (for future upgrades)

- It doesn't plan multi-card turns (Malicious into Phillip, discard into Circle of Life).
  A two-step search was tried and didn't help on its own, because the deck rarely has the ink or the
  pieces at once. It probably needs combo-aware inking and discarding together.
- Its look-ahead is one turn deep with a simple greedy model of both players, so it misjudges slow
  value cards (card draw, discounts).

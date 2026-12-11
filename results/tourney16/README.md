# 16-bot best-of-three tournament (2026-12-11)

Hayden's spec: the best bots from the Elo ladder, plus SEGHER, DEVEN and HUMAN, all with search; SEGHER three times,
once on each control deck; all proven decks plus Emerald/Ruby, extra slots going to the control decks; one run.

- Entries: `entries.json`. Seeds 1-12 by ladder rating (distinct configs, one entry per bot setting), DEVEN 13
  (Rust DEVEN = MOOO instincts + DEVEN's card-text features, under search), SEGHER 14-16 (not on the ladder).
- Decks: the 9 proven decks + emerald-ruby-portugal (10), plus 6 repeats of the control decks, so Circle of Life,
  Emerald/Amethyst and Emerald/Ruby appear 3 times each. SEGHER's three are fixed; the other 13 decks were shuffled
  onto the other bots with `random.Random(16)`.
- Format: single elimination, best of three, 1v16 bracket, higher seed first in game 1, loser of each game goes first
  next. Runner: `league_season --entries ../results/tourney16/entries.json --legs 0 --playoff 16 --best-of 3 --seed 16
  --out ../results/tourney16/run` (`--legs 0` = no regular season, seeded by entry order).
- Result (`run/standings.md`, 38 games, 4 min on 4 cores): **MOOO-NOEXPOSE (mooo+search expose=0, Amber/Steel,
  6 seed) champion**, beat MATT (Princess) 2-1 in the final. Going first won 25 of 38.
- Same bracket on seed 6 (`../tourney16-seed6/`): MOOO-NOEXPOSE champion again, beat MOOO-SEARCH (Detectives) 2-1.
  Amber/Steel won the title on both seeds, which says more about the deck than the bot.

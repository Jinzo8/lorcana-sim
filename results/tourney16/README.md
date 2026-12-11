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

## Finding answers (Hayden's follow-up, short version)

- `swap.jsonl` (`rust/src/bin/tourney_swap.rs`): every one of the 15 seed-16 matches replayed 10 games on its own
  decks and 10 with the decks swapped (same deals, each bot first in half). `seeds/seed-101..106`: the same bracket
  on 6 more seeds. `answers.md` (`python tools/tourney_report.py results/tourney16`) has both tables.
- Bot or deck: 6 of 15 series went to the better deck, 5 were close, 4 went to the side that lost the 20-game replay
  (2 had the worse deck, 2 the worse bot). A best-of-three tells you very little about which bot is better.
- SEGHER beat CODY 19-1 over the 20 replays on Emerald/Amethyst vs Emerald/Ruby, both ways round; DEVEN beat MATT
  15-5. Both lost their bracket series.
- Over 8 brackets (seeds 16, 6, 101-106): MOOO-NOEXPOSE on Amber/Steel 5 titles, MATT (Princess), DEVEN
  (Emerald/Steel), MOOO-TURNPLAN (Emerald/Amethyst) 1 each. MOOO-SEARCH (1 seed, Detectives) reached 7 semis but
  won no title. 10-game replays are noisy (about +-15 points), so read single matches as leads, not proof.

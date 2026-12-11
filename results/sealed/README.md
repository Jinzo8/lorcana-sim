# Sealed draft bot league

`scripts/sealed.py`. Each event picks one Core set (9 to 14, in rotation). Every bot opens 6 boosters of it (72 cards) and builds a deck from them by playtesting. Then the six bots play a Bo3 round robin (`bo3_league`) with the de5 search settings (`results/bo3-league/entries-de5.json`).

- **Boosters:** 6 commons, 3 uncommons, 2 rare-or-better slots (Rare 74.5%, Super Rare 17%, Legendary 8.5%) and 1 foil of any rarity (C 50 / U 30 / R 12 / SR 5.5 / L 2.5). Ravensburger publishes no pull rates, so these odds are community estimates.
- **Rules** (Tournament Rules 7.14.2026, Sealed): at least 40 cards, any number of inks, any number of copies.
- **Deckbuilding:** each bot makes 8 candidates. Three are "piles" of the best cards of any ink (best, aggro, control). Five are the best 3-ink decks, topped up from a fourth ink when short. The candidates play 840 games in a round robin, piloted by the bot's no-search self (mooo / kriston / cody-search / matt-search). The bot keeps the candidate with the best win rate.

## run1 (seed 1000000, Hayden's PC, 16 threads): 16 events, 240 Bo3 matches, 611 games

Hayden stopped the run at 16 of 24 events. The full numbers are in [run1/REPORT.md](run1/REPORT.md).

| Bot | Search | Matches | Match % | Game % | Event wins | Avg place |
|---|---|---|---|---|---|---|
| KRISTON | MCTS 300, depth 3, principles 2 | 53-27 | 66% | 59% | 5 | 2.44 |
| STARSCREEN | flat 96 sims, depth 3 | 51-29 | 64% | 59% | 4 | 2.50 |
| CODY | MCTS 30, depth 1 | 51-29 | 64% | 57% | 5 | 2.75 |
| ZACH | flat 36 sims, depth 3 | 35-45 | 44% | 45% | 1 | 4.06 |
| MOOO | MCTS 100, depth 3 | 27-53 | 34% | 43% | 1 | 4.44 |
| MATT | flat 12 sims, depth 1 | 23-57 | 29% | 37% | 0 | 4.81 |

Head to head (match wins, row beat column):

```
            STARS  KRIST   CODY   ZACH   MOOO   MATT
STARSCREEN      -     10      6     11     12     12
KRISTON         6      -      7     12     14     14
CODY           10      9      -      8     13     11
ZACH            5      4      8      -      5     13
MOOO            4      2      3     11      -      7
MATT            4      2      5      3      9      -
```

### What we learned

1. **On unfamiliar cards the bots split into two clear tiers.** Each bot played 16 different random decks, so deck luck evens out far more than in the constructed leagues, where deck mattered more than bot. KRISTON, STARSCREEN and CODY beat ZACH, MOOO and MATT in 8 of the 9 cross-tier pairings.
2. **CODY over-performs its search budget.** With only 30 MCTS iterations at depth 1, CODY is level with the two heaviest searchers and beat STARSCREEN 10-6. CODY's own instincts (the cody policy) carry over to new cards better than MOOO's instincts, which STARSCREEN, ZACH and MOOO all use. MOOO has 3x CODY's tree and still went 3-13 against it.
3. **ZACH was the constructed champion but is fourth here.** In past leagues ZACH's edge looks like it came partly from the proven decklists (and the deck notes and the value model, which were trained on them).
4. **KRISTON's principles help with new cards.** KRISTON had the best average place and beat both MOOO-instinct searchers clearly (12-4 and 14-2).
5. **The deckbuilding playtest does not predict league results** (correlation -0.08 between a deck's playtest win rate and its league win rate). The candidates are too close and the no-search pilots too different from the searched bots. Kept decks by style: control 62% of games (6 decks), aggro 55% (26), 3-ink 47% (54), best-of-any-ink 46% (10).
6. **The builder makes nearly all-character decks** (about 39 characters out of 40). Its card rating scores actions and items low, so no candidate tests a removal-heavy build. This is the first thing to fix in the builder.
7. **Inks barely matter.** Ink is colourless, so most decks ran 4 to 6 inks, and every ink sits between 50% and 51.5%. Decks that are mostly one ink show no reliable edge.
8. **Rarity barely matters.** The card-weighted game win rate was Legendary 52.4% and everything else 49.7 to 50.4%. Evasive characters were the clearest deck feature (corr +0.17).
9. **Going first won 57%** (52 to 62% by set), less than in constructed. Every game ended at 20 lore. None ended by decking, even with 40-card decks.

The best and worst cards (at least 4 decks) are in REPORT.md. Top: Shere Khan Menacing Predator, Timothy Q. Mouse Flight Instructor, Dewey Showy Nephew, RC Remote-Controlled Car. Bottom: Eeyore Overstuffed Donkey, Percy Pupsicle, Jingle Joe. Each card has only about 50 to 100 games, so treat single cards as hints.

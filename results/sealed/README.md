# Sealed draft bot league

`scripts/sealed.py`. Each event picks one Core set (9 to 14, in rotation). Every bot opens 6 boosters of it (72 cards) and builds a deck from them by playtesting. Then the six bots play a Bo3 round robin (`bo3_league`) with the de5 search settings (`results/bo3-league/entries-de5.json`).

- **Boosters:** 6 commons, 3 uncommons, 2 rare-or-better slots (Rare 74.5%, Super Rare 17%, Legendary 8.5%) and 1 foil of any rarity (C 50 / U 30 / R 12 / SR 5.5 / L 2.5). Ravensburger publishes no pull rates, so these odds are community estimates.
- **Rules** (Tournament Rules 7.14.2026, Sealed): at least 40 cards, any number of inks, any number of copies.
- **Deckbuilding:** each bot makes 8 candidates. Three are "piles" of the best cards of any ink (best, aggro, control). Five are the best 3-ink decks, topped up from a fourth ink when short. The candidates play 840 games in a round robin, piloted by the bot's no-search self (mooo / kriston / cody-search / matt-search). The bot keeps the candidate with the best win rate.

## run1 (seed 1000000, Hayden's PC, 16 threads, about 3 h): 24 events, 360 Bo3 matches, 912 games

All 24 events finished before the request to stop at 16 reached the PC. The full numbers are in [run1/REPORT.md](run1/REPORT.md). Each bot played 24 different random decks, 4 from each of sets 9 to 14.

| Bot | Search | Matches | Match % | Game % | Event wins | Avg place |
|---|---|---|---|---|---|---|
| KRISTON | MCTS 300, depth 3, principles 2 | 76-44 | 63% | 59% | 7 | 2.67 |
| STARSCREEN | flat 96 sims, depth 3 | 75-45 | 62% | 59% | 5 | 2.58 |
| CODY | MCTS 30, depth 1 | 71-49 | 59% | 54% | 7 | 2.92 |
| ZACH | flat 36 sims, depth 3 | 54-66 | 45% | 46% | 2 | 3.96 |
| MOOO | MCTS 100, depth 3 | 46-74 | 38% | 44% | 2 | 4.21 |
| MATT | flat 12 sims, depth 1 | 38-82 | 32% | 38% | 1 | 4.67 |

Head to head (match wins out of 24, row beat column):

```
            STARS  KRIST   CODY   ZACH   MOOO   MATT
STARSCREEN      -     14     11     15     18     17
KRISTON        10      -     10     16     20     20
CODY           13     14      -     13     15     16
ZACH            9      8     11      -      8     18
MOOO            6      4      9     16      -     11
MATT            7      4      8      6     13      -
```

### What we learned

1. **On unfamiliar cards the bots split into two tiers.** Random decks spread deck luck across every bot, unlike the constructed leagues, where the deck mattered more than the bot. KRISTON, STARSCREEN and CODY won all 9 pairings against ZACH, MOOO and MATT, 13-11 to 20-4.
2. **CODY punches far above its search budget.** With only 30 MCTS iterations at depth 1, CODY won 7 events (tied for most) and has a winning record against both heavy searchers (13-11 against STARSCREEN, 14-10 against KRISTON). Its own instincts (the cody policy) carry over to new cards better than MOOO's instincts, which STARSCREEN, ZACH and MOOO share. MOOO searches with 3x CODY's tree and still went 9-15 against it.
3. **ZACH was the constructed champion but is fourth here.** Part of its constructed edge seems to come from the proven decklists, and from the deck notes and value model that were trained on them.
4. **KRISTON's start-of-turn principles transfer well.** KRISTON went 20-4 against MOOO and MATT and 16-8 against ZACH. It has the best match record, and STARSCREEN has the best average place.
5. **MOOO-on-MCTS at 100 iterations is weak with new cards.** MOOO finished 5th and beat only ZACH (16-8) and MATT.
6. **The deckbuilding playtest does not predict league results** (correlation -0.10 between a kept deck's playtest win rate and its league win rate). The candidates are close in strength, and the no-search pilots play differently from the searched bots. Game win rate by the style of deck kept: control 58% (9 decks), aggro 53% (38), best-of-any-ink 49% (27), 3-ink 48% (70).
7. **The builder makes nearly all-character decks** (about 39 of 40 cards). Its card rating scores actions and items low, so no candidate ever tests a removal-heavy build. This is the first thing to fix if we iterate on the builder.
8. **Inks barely matter.** Sealed allows any number of inks (the 2-ink limit is a constructed rule) and ink is colourless, so decks ran 4 to 6 inks. Every ink lands between 50% and 51.5%.
9. **Rarity barely matters.** The card-weighted game win rate was Legendary 52.6%, with everything else between 49.5% and 50.9%. Evasive characters were the clearest deck feature (corr +0.17).
10. **Going first won 55%** (50 to 61% by set), less than in constructed. Every game ended at 20 lore. None ended by decking, even with 40-card decks.

The best and worst cards (5+ decks) are in REPORT.md. Top: Shere Khan Menacing Predator, Dewey Showy Nephew, Chief Seasoned Tracker, Rapunzel Ethereal Protector, Yax Concert Goer, Ernesto de la Cruz Idol of Millions. Bottom: Percy Pupsicle, Baloo Delivery Pilot, Merlin Bauble Expert, Flintheart Glomgold Scheming Billionaire. Each card has only 60 to 125 games, so read single cards as hints.

On Windows, run the script with `py -X utf8`, or use this version, which opens the card files as UTF-8.

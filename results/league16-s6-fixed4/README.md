# Season 6 (seed 6) again, with four entries replaced by bots on today's code (2026-12-11)

Hayden's ask: rerun season 6 without updating the existing bots, but replace four of them with bots that have the
newer engine fixes, and see what changes.

- Out (bottom four over six seasons): MOOO, MOOO-MCTS-PUCT, MOOO-GUESS, CODY.
- In, on the removed entry's deck and slot: ZACH-DEEP (zach, Amber/Ruby Actions), STARSCREEN-DEEP (starscreen,
  Shere Khan), MATT-CLASSIC-DEEP (matt-classic+search, Amber/Emerald Songs), MOOO-TURNPLAN-DEEP
  (mooo+turnplan+search, Princesses). "DEEP" is a label only: the deep principles were already on for every bot.
- The DEEP bots run on main at fba485e (engine audit PRs 195/199, learned mulligan PR 201, roadmap PRs 202-209,
  Rust card-text port PR 212). The original season ran on 5caf8b9.

How the kept bots stay unfixed: rule fixes are shared by both players in a game, so they cannot be held back per bot.
The 132 games between two kept entries are copied from the original season 6 (`results/league16-ten/season-5`;
same code and seed, so the same games). The 108 games with a DEEP bot and the playoffs ran on fba485e with kept
bots pinned to `+cfg:mull_model=0` (their old mulligan). Check: of the 17 playoff games that had the same series,
game number and seed in both runs, 16 came out identical.

Run: `league_season --entries ../results/league16-s6-fixed4/entries.json --seed 6 --out ../results/league16-s6-fixed4/season-6`
(`games.jsonl` prefilled with the kept-vs-kept games). Compare: `python tools/league_swap_compare.py
results/league16-ten/season-5 results/league16-s6-fixed4/season-6 results/league16-s6-fixed4/entries.json`.

## Result

Champion unchanged: ZACH beat MATT-CLASSIC 4-3 in the final, as in the original. Kept entries went 65-31 against the
old four and 56-40 against the DEEP four, so the swap is worth about 9 wins in 96 games (old four 32%, DEEP four 42%).
On the same deck, ZACH's bot did better than MOOO's (17-13 v 14-16, made the playoffs), STARSCREEN's better than
MOOO-MCTS-PUCT's (14-16 v 9-21) and MATT-CLASSIC's better than MOOO-GUESS's (12-18 v 9-21); MOOO-TURNPLAN did worse
than CODY on Princesses (9-21 v 11-19). One season: a 30-game record moves about +-3 wins by chance alone.

| slot (deck) | original entry | orig W-L | orig rank | new entry | new W-L | new rank | change |
|---|---|---|---|---|---|---|---|
| ZACH | ZACH | 24-6 | 1 | ZACH | 22-8 | 1 | -2 |
| STARSCREEN | STARSCREEN | 22-8 | 2 | STARSCREEN | 22-8 | 2 | +0 |
| MATT-CLASSIC | MATT-CLASSIC | 21-9 | 3 | MATT-CLASSIC | 21-9 | 3 | +0 |
| MOOO-TURNPLAN | MOOO-TURNPLAN | 17-13 | 5 | MOOO-TURNPLAN | 17-13 | 4 | +0 |
| MOOO | MOOO | 14-16 | 9 | ZACH-DEEP | 17-13 | 5 | +3 |
| MOOO-MCTS | MOOO-MCTS | 18-12 | 4 | MOOO-MCTS | 16-14 | 6 | -2 |
| MOOO-PLAN | MOOO-PLAN | 16-14 | 6 | MOOO-PLAN | 15-15 | 7 | -1 |
| KRISTON-MCTS | KRISTON-MCTS | 14-16 | 8 | KRISTON-MCTS | 14-16 | 8 | +0 |
| MATT | MATT | 15-15 | 7 | MATT | 14-16 | 9 | -1 |
| MOOO-MCTS-PUCT | MOOO-MCTS-PUCT | 9-21 | 16 | STARSCREEN-DEEP | 14-16 | 10 | +5 |
| MOOO-LINES | MOOO-LINES | 13-17 | 11 | MOOO-LINES | 13-17 | 11 | +0 |
| CODY-CLASSIC | CODY-CLASSIC | 12-18 | 13 | CODY-CLASSIC | 13-17 | 12 | +1 |
| ZACH-MCTS | ZACH-MCTS | 13-17 | 10 | ZACH-MCTS | 12-18 | 13 | -1 |
| MOOO-GUESS | MOOO-GUESS | 9-21 | 15 | MATT-CLASSIC-DEEP | 12-18 | 14 | +3 |
| MOOO-RACE | MOOO-RACE | 12-18 | 12 | MOOO-RACE | 9-21 | 15 | -3 |
| CODY | CODY | 11-19 | 14 | MOOO-TURNPLAN-DEEP | 9-21 | 16 | -2 |

Kept entries against the four swapped slots (8 games each):

| kept entry | vs old four | vs new four |
|---|---|---|
| STARSCREEN | 7-1 | 7-1 |
| ZACH | 7-1 | 5-3 |
| MATT-CLASSIC | 6-2 | 6-2 |
| MOOO-TURNPLAN | 5-3 | 5-3 |
| MOOO-MCTS | 6-2 | 4-4 |
| MOOO-PLAN | 6-2 | 5-3 |
| MATT | 6-2 | 5-3 |
| KRISTON-MCTS | 4-4 | 4-4 |
| MOOO-LINES | 4-4 | 4-4 |
| CODY-CLASSIC | 3-5 | 4-4 |
| ZACH-MCTS | 5-3 | 4-4 |
| MOOO-RACE | 6-2 | 3-5 |

New entries:

- ZACH-DEEP (on MOOO's deck): 13-11 vs kept entries, 4-2 vs the other new entries
- MATT-CLASSIC-DEEP (on MOOO-GUESS's deck): 9-15 vs kept entries, 3-3 vs the other new entries
- STARSCREEN-DEEP (on MOOO-MCTS-PUCT's deck): 11-13 vs kept entries, 3-3 vs the other new entries
- MOOO-TURNPLAN-DEEP (on CODY's deck): 7-17 vs kept entries, 2-4 vs the other new entries

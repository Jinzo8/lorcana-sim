# Season 6 rerun with six updated bots (2026-12-11)

Hayden: replace the worst 6 entries of the 6-season league (MOOO, MOOO-MCTS-PUCT, MOOO-GUESS, CODY, MOOO-MCTS,
CODY-CLASSIC) with newer bots and rerun on the 6th season's seed (seed 6, `results/league16-ten/season-5`).

Entries: `results/league16/entries-v2.json`. New entries (current main: learned mulligan on, engine audit fixes) take
the removed entries' decks: ZACH-2 (Amber/Ruby Actions), STARSCREEN-2 (Shere Khan), MATT-CLASSIC-2 (Amber/Emerald
Songs, `+cfg:mull_model=1`), MOOO-TURNPLAN-2 (Princesses), KRISTON-MCTS-2 (Emerald/Amethyst), MOOO-2 (Amethyst/Steel,
stand-in for DEVEN, which only exists in the Python engine). The 10 kept entries are pinned to their old mulligan
(`+cfg:mull_model=0`). The engine fixes apply to every bot.

Run: `league_season --entries ../results/league16/entries-v2.json --seed 6 --out ../results/league16-v2/season-seed6`.
Compare: `python tools/league_compare.py results/league16-ten/season-5 results/league16-v2/season-seed6`
(`compare-vs-original-seed6.md`; entries matched by deck).

## Result

- Same champion and same final: ZACH beat MATT-CLASSIC 4-3, game for game identical to the original season.
- Games between two kept bots: 88 of 90 came out the same, so the engine fixes alone barely change bot-vs-bot play.
- The six new bots scored 75 of 180 on the bottom six decks, against 73 of 180 for the bots they replaced. No change
  overall: the deck, not the bot, set these results. STARSCREEN-2 lifted Shere Khan from 9 to 16 of 30 (made the
  playoffs and took STARSCREEN to game 7); KRISTON-MCTS-2 dropped Emerald/Amethyst from 18 to 13; the rest moved by 3
  or less (about the noise of 30 games, ±2.7).
- ZACH's own search on Amber/Ruby Actions went 17-13 (ZACH on Amber/Steel: 24-6), so a large part of ZACH's lead in
  the earlier seasons is the Amber/Steel deck.

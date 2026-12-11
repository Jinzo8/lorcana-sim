# Deck-rotation league (2026-12-11): bot skill with the deck taken out

Hayden's ask: same bots, swap decks, to learn bot strength. Over the six league seasons (`results/league16-ten/`)
each bot kept its deck, so a bot's record was also its deck's record.

## Design

- The original 16 entries of `results/league16/entries.json` (bot strings unchanged), all on main at 7be952a.
- Rotation "+O": entry i pilots the deck of entry (i + O) mod 16. Each rotation is a full double round robin
  (240 games), regular season only (`--playoff 1`), so each bot pilots four decks and each deck has four pilots.
- Offsets 0, 4, 7 and 13 (seeds 101, 102, 107, 113). The first plan was 0, 4, 8, 12, but a +4 step alone splits
  the bots and decks into four closed groups (bots 0, 4, 8 and 12 only ever pilot decks 0, 4, 8 and 12), and
  then bot and deck strength can't be told apart between groups. An odd offset links all of them. The +8 and
  +12 rotations were stopped part way (44 and 29 games, seeds 103 and 104) and are kept as data.
- 1,033 games in all, about 130 per bot and per deck. About 2.5 hours on 4 cores.

Fit (`python tools/league_rotation_fit.py results/league16-rotation > FIT.md`): each game is
logistic(bot + deck + going first), maximum likelihood, Elo scale, 0 = average. The script warns if the
pilot graph is not connected. Archetype tags (`archetypes.json`) are my judgement call.

Run again: `results/league16-rotation/drive.sh` (resumes from the games on file; needs
`cargo build --release --bin league_season` with `CARGO_TARGET_DIR=/tmp/tgt`, or set `BIN`).

## Results (full tables in [FIT.md](FIT.md))

**The deck decides about four times as much as the bot does.** The spread of deck strengths is 114 Elo, and the
spread of bot strengths is 50 Elo, of which about 36 is noise. Both effects are real (likelihood ratio: bots
30.8 on 15 df, p ≈ 0.01; decks 129 on 15 df). Going first is worth about 100 Elo (64% between equal sides).

Bots (95% range about ±70 each; two bots need about 100 Elo between them to differ):

| bot | rotation rating | old 6-season record (own deck) |
|---|---|---|
| MOOO-PLAN | +61 | 47% (Amethyst/Ruby) |
| MOOO-TURNPLAN | +56 | 61% (Emerald/Steel) |
| MOOO-MCTS | +44 | 44% (Emerald/Amethyst) |
| CODY-CLASSIC | +42 | 45% (Amethyst/Steel) |
| MOOO | +41 | 34% (Amber/Ruby Actions) |
| ZACH | +37 | 74% (Amber/Steel) |
| STARSCREEN | +33 | 62% (Detectives) |
| MOOO-GUESS | +30 | 39% (Amber/Emerald Songs) |
| MOOO-RACE | -1 | 54% (Mickey & Minnie) |
| ZACH-MCTS | -7 | 46% (Steelsong) |
| MOOO-LINES | -18 | 49% (Circle of Life) |
| MATT | -27 | 50% (Amber/Amethyst) |
| MATT-CLASSIC | -40 | 62% (Princess aggro) |
| CODY | -83 | 42% (Princesses) |
| KRISTON-MCTS | -84 | 55% (Merida) |
| MOOO-MCTS-PUCT | -86 | 37% (Shere Khan) |

- ZACH's four titles came from the deck. Amber/Steel is the strongest deck by far (+233), and all four of its
  pilots won about 73% with it (CODY 22/30, KRISTON-MCTS 21/30, ZACH 22/30, ZACH-MCTS 25/30). The ZACH bot is
  average.
- MOOO went 34% in the old seasons because of its deck, Amber/Ruby Actions (-188). The bot itself is above
  average.
- The planning bots (MOOO-PLAN with race/stabilize/develop plans, MOOO-TURNPLAN) are on top, and MOOO-MCTS-PUCT,
  KRISTON-MCTS and CODY are at the bottom. Only the top-vs-bottom gaps (about 140 Elo) clear the noise.
- MCTS at 100 to 300 iterations is no better than the default search: MOOO-MCTS +44 v MOOO +41, ZACH-MCTS -7 v
  ZACH +37, and the PUCT root is last.

## Control decks

- All three control lists are below average: Circle of Life -30, Shere Khan -65, Emerald/Amethyst -94. Control
  averages -63, aggro +73, midrange +11. Between equal bots, the average aggro deck beats the average control
  deck about 69% of the time. These are tournament lists with real finishes, so the gap is more likely a piloting
  gap than a deck gap. The ladder also rates Emerald/Amethyst low (-131).
- No bot pilots control better or worse than its overall skill predicts. Adding a bot × control term improves the
  fit by 14.1 on 14 df (p ≈ 0.45). MOOO-RACE on control (-128 v -1 overall) and KRISTON-MCTS (-117 v -84) lean
  worse, and CODY-CLASSIC (+72 v +42) leans better, but all are inside the noise (±130 on 30 to 60 games).
- So the control weakness is shared by every bot, MCTS and planners included. None of the current bot ideas
  closes it, which points at something they all have in common, such as the evaluation, the deep principles or
  the engine's card handling, rather than at choosing the right bot.
- The two synergy decks (Amber/Emerald Songs -207, Amber/Ruby Actions -188) are the worst, whoever pilots them.
- ZACH and CODY never piloted a control deck, and STARSCREEN, ZACH-MCTS and MATT-CLASSIC did fewer than 10
  times (partial rotations only). With three control decks, four rotations can't give every bot one.

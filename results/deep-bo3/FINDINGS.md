# Deep macro study: Megatron vs Optimus, 1,000 best-of-3 matches (2026-12-08)

**Setup.** Latest main (fc45b77): Optimus = `LookaheadPolicy` defaults (combat upgrades, lethal defense, sanity
filter, duels.ink mulligans); Megatron = `MCTSPolicy` defaults (value net on, hand value, ink cap, lore-weighted
playouts). Each match draws fresh random decks for both AIs from the 7-deck pool (Porfiry v1 left out as an old
copy; mirrors allowed), game 1's first player is a coin flip, and the loser of each game goes first in the next.
2,434 decided games, every log saved. Runner: `tools/deep_bo3.py`; numbers: `analysis/deep_macro.py` →
[REPORT.md](REPORT.md). The aim was to learn how the game is won, not who wins, so most sections pool both AIs
and the rest compare how they play.

Logs: `logs.tar.gz` (`m0158_g1.log.gz` = match 158, game 2). Replay any game exactly (deterministic seeds) to
inspect a decision: same decks, `seed` from `matches.jsonl`, policies `MCTSPolicy(seed*31+1)`,
`LookaheadPolicy(seed*31+2)`.

## Headline

- **Megatron now beats Optimus**: 52.9% ± 3.1 of matches, 52.5% ± 2.0 of games. In the earlier
  `results/megatron-fix/` test, before the value net was turned on, it scored 46.7%.
- **Going first is worth nothing here**: the first player won 51.0% ± 2.0. With loser-goes-first, the
  on-the-play seat is mostly the player who just lost. The resource fit below even gives the on-the-play
  seat a slightly negative value once board, hand and ink are counted, because the draw step is worth a card.
- The game 1 winner took the match 80.9% of the time; 43% of matches went to game 3.

## 1. Win now beats win later (a real bug, now fixed on main)

Optimus started **1,408 turns with on-board lethal** (its lore plus the lore of every character that could legally
quest was at least 20) and **did not win on 324 of them (23%)**. It lost 8 of those games. Megatron did it on 35 of
1,237 (2.8%) and lost 2.

The cause is a missing value, not a missing rule. Every line that wins at some point in the look-ahead scores
the same 1e6, so "win this turn" and "win next turn" tie. The tie is then broken by the combat bonus, which
favors challenges. Replayed decision, match 5 game 1, turn 16: every candidate move scored 1,000,000 in all
6 samples, and the challenge won by its +0.036 combat bonus.

- *Match 5, game 1, turn 16* (Detectives): Optimus at 15 lore with six ready 1-lore characters (21 on board).
  It sent three of them into Stegmutt (7/7, the opponent at 3 lore), lost all three, and won on turn 18.
- *Match 158, game 2, turn 11* (Optimus on Amber/Steel vs Detectives): at 14 lore with 8 lore on board, Optimus
  used four characters to clear Megatron's board and quested only Thomas (15). Megatron rebuilt and won on turn 16.
- *Match 588, game 2, turn 13* (Princess Aggro mirror): Optimus at 16 with 4 lore on board challenged with three
  characters, quested once to 17, and lost the next turn.

**Fix**: while this run was going, main gained `lorcana/hardrules.py` (the 2026-12-08 logic review,
`results/mvo-logic/REPORT.md`, found the same bug independently). Its lethal rule checks on a copy of the game
and quests with everything when that reaches 20, for both AIs. This study's own version of the fix (a simpler
`take_win` rule) was dropped in favor of it. With that version, the replay of match 5, game 1 ended on turn 16
instead of 18, and a paired Optimus-vs-Optimus check scored 50.0% over 160 games
(`take-win-h2h-160.txt`): it changes rare spots only. **The deeper lesson for the search**: a won score should shrink with how many turns
the win takes, such as 1e6 minus 1e3 × turns. Any time every line saturates, the choice falls to noise.

## 2. Tempo: lore early is worth more than it looks

| First to reach | wins the game |
|---|---|
| 5 lore | 68-69% |
| 10 lore | 79% |
| 15 lore | 88-89% |

- **Megatron races, Optimus holds back.** Megatron quests with 62-67% of the lore it has available each turn.
  Optimus quests with 52-57%, and quests with nothing at all on 35-39% of its early and mid-game turns
  (Megatron: 25-29%). Optimus ends up with slightly *more* board lore (4.8 vs 4.5 at its 5th turn on the play)
  but *less* banked lore (4.9 vs 5.5).
- Questing costs Megatron something: 30% of its questers are banished in a challenge on the opponent's next turn
  (Optimus: 19%). It still comes out ahead, because quested lore is permanent. A challenge also uses the
  opponent's character for their turn, so it doesn't quest that turn.
- **Value Optimus seems to get wrong**: the price of exposing a quester. Its combat upgrade charges for
  "questing into a counter-attack" and its look-ahead charges again through the threat multipliers. Next test:
  halve the quest-safety charge in `lorcana/combat.py` and run a paired h2h against Megatron.
- Board lore is future lore. After both sides' 4th turn, when one side leads in lore and the other in board
  lore, the **board-lore side wins 61%**. Early on, a lore-making body matters more than the lore it has
  already made.

## 3. What a resource is worth (in lore)

Logistic fit of "who wins" on end-of-turn differences (43,000 snapshots). Each number is in lore, so
"hand 1.8" means one more card in hand is worth as much as 1.8 more lore.

| Phase (round) | board lore (per point) | card in hand | character | ink | on-the-play seat |
|---|---|---|---|---|---|
| 1-4 | 3.6 | 3.0 | 6.4 | 4.9 | -2.1 |
| 5-8 | 0.8 | 1.8 | 1.3 | 1.4 | -1.9 |
| 9+ | 0.9 | 1.9 | 0.4 | 0.9 | -1.1 |

- **Early, everything beats banked lore.** A character on board is worth about 6 lore, and an ink about 5.
- **By the midgame, cards in hand are the scarcest resource.** By their 7th-8th turn, both AIs hold only 1.0-1.6
  cards with 1.5-2 ink unspent. They are flooded and top-decking.
- **Card economy decides games.** Cards in hand plus characters, compared after both sides' 5th turn: +1 wins
  60%, +2 wins 62-70%, +3 wins 75-78%, and -3 wins 22-25%.
- **Optimus's evaluation underprices cards and ink.** Its fixed weights are hand 0.8, ink 0.7 (capped at 7)
  and 3.0 per lore. Ignoring its race and learned terms, that is about 0.27 lore per card and 0.23 per ink.
  The data says about 1.8 and 1.4 in the midgame. Megatron's 0.7 lore per card (up to 3) is closer.
  This is correlational: these are two AIs' games, and better positions bring all resources at once. But the
  factor of 5+ is large enough to test with `{"w": {"hand": 2.0}}` or the `stage` weights (hand_late 1.2+).
  Earlier CMA tuning of these weights found no gain, so test against Megatron, not only against Optimus itself.

## 4. Ink: hit 5 by turn 5, then stop feeding cards to the inkwell

- Ink lead after both sides' 5th turn: Megatron with +2 ink wins 75% and with -2 wins 38%. Optimus with +2 wins
  62% and with -2 wins 25%.
- The two AIs ink very differently. Optimus front-loads its ink (5.1 by its 5th turn, vs Megatron's 4.9) and
  then nearly stops: 6.5 at turn 8, and only 0.12 inks per game from its 8th turn on. Megatron keeps going:
  7.1 at turn 8, 7.5 cards a game in total, and 1.6 inks per game from its 8th turn on, while 2 ink is already
  sitting unspent.
- Megatron puts its best threats into the inkwell: 23% of its inks are characters with 2+ lore (Optimus 11%),
  and 11% are 7+ cost cards. Example: match 7, game 1, turn 2, it inked Lilo & Stitch - Fun-Loving Friends,
  Amber/Steel's 3-lore top end, and lost the game.
- **Principle**: ink is worth about 5 lore early and under 1 late, while a card in hand is worth about 2 late.
  So an ink past about 7, or with ink already unspent, trades a 2-lore resource for a 1-lore one. Megatron's
  `ink_cap` only limits inking inside its playouts. Next test: also make its real (root) ink choices respect the cap.

## 5. Quest or challenge

| | challenges/game | clean kill | trade | chip (nobody dies) | attacker dies only |
|---|---|---|---|---|---|
| Megatron | 4.1 | 55% | 24% | 16% | 5% |
| Optimus | 5.8 | 63% | 24% | 9% | 4% |

- Chip damage is weak value. Megatron's 16% of challenges that kill nothing are mostly wasted turns for that
  character. The side with more clean kills won only 55%, so kills help but are not the plan by themselves.
- **Both AIs fight least when the race is even** (0.21-0.26 challenges a turn, against 0.6-1.25 when ahead or
  behind). Yet at every race position, turns with a challenge lead to at least as many wins as pure-quest turns,
  and slightly more when even or behind (65% vs 62%, 50% vs 46%). In an even race, removing one quester flips
  the clock. That is the most important spot to challenge, and both AIs are at their most passive there.
- When far ahead, fighting and racing win equally (86-87%). Once a lead is big, how you close it barely matters.
  Lethal is the exception (section 1).

## 6. Decks (both AIs pooled, fresh random pairings)

Amber/Steel 63%, Princess Aggro 61%, Porfiry 60%, Detectives 58%, Emerald/Amethyst RED 44%, Circle of Life 42%,
**Emerald/Ruby 16%**. Emerald/Ruby is far below anything else. Before drawing deck conclusions, check whether the
AIs can pilot it (its plan, or missing card abilities).

## Next steps (ranked)

1. Lethal is now a hard rule on main. Next, make the search itself prefer faster wins (discount the 1e6 by turns).
2. Optimus: lower the quest-safety charge, then test against Megatron.
3. Optimus: raise the value of cards in hand mid-to-late (`hand` ~2, or `stage` with hand_late ≥ 1.5).
4. Megatron: apply the ink cap to real ink decisions, and stop inking 2+ lore characters and top-end cards
   while cheaper ink is in hand.
5. Both: challenge more when the race clocks are even.

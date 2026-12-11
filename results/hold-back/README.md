# Information first and holding back (2026-12-11)

Two moves the overlay got wrong in one of Hayden's Emerald/Steel games, and what was behind them.

## The two positions

1. **Turn 4**: 3 ink, Mushu - Stealthy Dragon and Tod on board, Elinor, Flash and a Tod in hand, the opponent holding
   6 cards. The plan was "ink Tod, play Flash, quest with Mushu (draw)". Mushu should quest first: the draw is free
   and the ink and the play can then use the card.
2. **Turn 3**: Tod, Vixey and a fresh Mushu on board, Elinor - Renowned Diplomat in hand, a fresh Darkwing Duck - Drake
   Mallard opposite. The plan quested with Vixey and Tod. Elinor's COORDINATED EFFORTS needs three exerted characters
   next turn, so a Tod traded away for the Darkwing costs the trigger.

## Why the engine missed them

- **Information moves were found by card text, and any "if" ruled a card out.** Mushu's draw is conditional ("if an
  opponent has more cards in their hand than you"), so neither the overlay's information-first reordering nor the
  bots' `info_tie` ever saw it. The same held for every conditional draw or look.
- **The search decides one move at a time and the rollout bot finishes the turn.** Two moves that both get made score
  the same whatever their order (the two quests on turn 3: 73.7% and 73.7%, the same rollouts). Order is then left to
  the instincts, which know nothing about seeing a card first.
- **A rollout's opponent is one bot playing its own line** (MOOO at temperature 0 for the roster search). It is not a
  search: the reply that hurts most is tried only if that bot happens to like it. In all 50 rollouts of "quest with
  Tod" the Darkwing never challenged him, so the three-turn look-ahead (which does play Elinor and count her
  trigger) saw no risk. `expose` only knows free kills (the attacker survives), and a trade is not one.
- **In the overlay the opponent's unseen cards are copies of the cards they have shown** until three distinct cards
  match a known list. In this game every rollout's opponent played nothing but Darkwing Ducks and Inkrunners, and
  with a temperature-0 rollout bot the 50 rollouts were 50 copies of one game. (Left to the overlay thread.)

## What changed

| Piece | Where | Default |
|---|---|---|
| `sanity::info_now`: a move is an information move if it draws or looks **now**; a conditional trigger is tested by playing the move on a copy and checking that our deck shrank (what it drew is not used) | overlay plan (`overlay/line.rs info_first`), `info_first` below | on for the overlay plan |
| `SearchConfig.info_first` (chance to win, e.g. 0.01): once the search has its move, "information move, then that move" is rolled out on the same deals; if it scores within the tolerance the information move goes first and the chosen move is offered again after it. Before an ink, an information quest is compared with the bot playing the turn itself. Never by another move of the same character | search bots | off |
| `SearchConfig.punish` (0 to 1): each finalist that leaves its character exerted and banishable (a trade counts) is rolled out again with the opponent's turn opening on that challenge, same deals. If that is worse for us the move loses `punish` x the difference, and the 3-point margin no longer protects it | search bots | off |

On the two positions: with `info_first=0.01` the engine quests with Mushu before the ink (and the overlay plan does so
with no setting). With `punish=1`, "quest with Tod" drops from 73.4% to 69.2% against "end turn" at 71.9%, and the
plan becomes "quest with Vixey, end turn".

## Paired test

Ladder (results/ladder), `mooo+search` today against the gauntlet's mooo and mooo+search, 200 games each on the same
decks, seats and seeds (labels `hb-base`, `hb-punish`, `hb-info`).

| Setting | Win rate | Baseline | Difference (95%) |
|---|---|---|---|
| `mooo+search:punish=1` | 58.5% | 57.0% | +1.5 ± 2.9 |
| `mooo+search:info_first=0.01` | 56.5% | 57.0% | -0.5 ± 5.0 |

`punish` by archetype piloted: aggro +6.2 ± 7.5, control 0.0 ± 8.3, midrange -1.0 ± 1.9. Neither result is outside
its range: no measured harm, no proven gain at this size. The earlier `info_tie` cost about 3 points; `info_first`
does not show that loss.

### Both checks on the roster bots (after Hayden's go-ahead, same day)

`zach`, `cody` and `matt` as they are today against the same bots with `+search:punish=1,info_first=0.01`, 200 paired
games each against the gauntlet's mooo and mooo+search (labels `zach-hb0` / `zach-hb`, and so on).

| Bot | With both checks | Without | Difference (95%) | Piloting aggro | control | midrange |
|---|---|---|---|---|---|---|
| ZACH | 53.5% | 53.0% | +0.5 ± 3.9 | +1.6 ± 5.5 | +5.6 ± 12.0 | -2.0 ± 5.8 |
| CODY | 57.5% | 58.5% | -1.0 ± 4.5 | 0.0 ± 7.8 | +5.6 ± 6.7 | -4.0 ± 6.6 |
| MATT | 54.5% | 56.0% | -1.5 ± 4.1 | +4.7 ± 4.5 | -8.3 ± 14.9 | -3.0 ± 5.1 |

No bot moves outside its range. The midrange column is below zero for all three (and for `mooo+search:punish=1`
above), the one pattern worth a larger run before either check becomes a bot default. The overlay uses both (Hayden's
choice, 2026-12-11).

## Same root, not fixed here

- The opponent in every rollout is still one line of play. `punish` tests one reply (a challenge on the character
  just exerted); removal from hand, a challenge on another exerted character, or a reply two moves long are not tested.
- Order between moves that both get made is still the instincts' choice, except for information moves.
- The value model reads the same game very differently by whose turn the leaf lands on (this position: 56% one turn
  deep, 91% two deep, 74% three deep). Scores are only compared at one depth, so the search holds together, but a
  check of the model's calibration by side to move is due.
- The overlay's stand-in for the opponent's deck (above).

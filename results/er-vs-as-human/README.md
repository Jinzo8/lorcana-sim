# Emerald/Ruby vs Amber/Steel: what the spectated human games show (2026-12-11)

Hayden asked to search the spectated human games for fixes after SEGHER on Emerald/Ruby (Portugal list), on the
play, won 28 of 100 against `mooo+search:expose=0` on Amber/Steel (`results/segher-er-vs-as`).

## Data

- Spectated games imported on 2026-12-10/11 (264 games): 43 have an Emerald/Ruby seat, **1 of them against
  Amber/Steel** (9 turns). So the comparison uses every Emerald/Ruby turn: 251 complete turns replayed through
  `mooo+search` (`turns_vs_bot.py`), and the board states at the start of each Emerald/Ruby turn (`tempo.py`,
  `early_turns.py`). `find_games.py` lists the games.
- Sim side: `control_audit` and `er_audit` with the hero on `emerald-ruby-portugal` against
  `mooo+search:expose=0` on `amber-steel-worlds`, and `gamelog` for readable games (`gamelog_turns.py`).

## What decides the matchup in the sim

`er_audit --hero mooo+search --opp mooo+search:expose=0 --vs amber-steel-worlds --games 100`: The Leviathan landed
in 26 games and Emerald/Ruby won 22 of those; it won **0 of the 74** where it did not land. With SEGHER (80 games):
24 landed, 20 won, 0 of 56 otherwise. Games last 6 of our turns. Everything that matters is getting Olaf, the
Device and The Leviathan together by turn 5 or 6.

## Where people differ

1. **The discard fills a turn faster.** At the start of their own turn (all opponents, spectated):

   | Own turn | Human actions in discard / cards in discard | Bot vs Amber/Steel |
   | --- | --- | --- |
   | 3 (16 seats) | 2.8 / 3.9 | 1.5 / 2.0 |
   | 4 (22 seats) | 3.8 / 6.3 | 2.4 / 3.3 |
   | 5 (28 seats) | 5.5 / 9.5 | 4.0 / 6.2 |

   Each action there is 1 ink off Olaf. In the 5 games watched from the start with an Olaf, people played him on
   turn 4 three times; the bot's first Olaf is turn 5 at the earliest in 92% of the games that see one. The bot
   inks its cheap actions: on turns 1 to 3 its ink is Malicious, Another Tale to Spin, Improvise, Inner Strength
   or Strike a Good Match about half the time, where people ink Prince Phillip, a spare Torn Corner or Device.
   Caveat: spectating mostly starts mid-game, the lists differ a little and the opponents are not Amber/Steel.
2. **Malicious and To Wither a Flower.** Against Amber/Steel the bot inks Malicious 44 times in 92 seen and
   discards To Wither a Flower 47 times in 62 (it casts it twice). People cast Malicious 25 times and ink it 7 over
   the same turns the bot cast it 10. The mulligan keeps Malicious against aggro (PR 258) and the bot then inks it
   on turn 1. Cause: Emerald/Ruby's ink and discard choices come from the deck note's own table
   (`notes.rs leviathan_keep`), which rates Malicious 4.5 on an empty board and Wither 3.0.

Not gaps: turn-by-turn plays with the same cards (Olaf, Tod, Device) match.

## Fixes built (both opt-in, off by default)

- `+cfg:sweep_keep=W` (`greedy.rs sweep_keep`): keep value for the two halves of the cheap sweeper pair, more with
  opposing characters the pair would banish. Counts in the ink and the discard choices, including the Leviathan
  note's table.
- `+cfg:fuel_keep=W` (`greedy.rs fuel_keep`): keep value in the ink choice for actions costing 3 or less while a
  character that costs 1 less per action in the discard is still in hand or deck. Read from card text.

## Tests

Bench: `run.sh NAME BOT [N] [SEED]` = `tourney_swap --a-first --no-swap`, hero on Emerald/Ruby Portugal on the
play, same deals for every bot. Results in `bench/`. Paired differences against SEGHER on the same deals:

| Bot | Deals | Wins (SEGHER) | Paired difference (1 SE) |
| --- | --- | --- | --- |
| `segher+cfg:sweep_keep=2` | 100 (seed 46) | 25 (32) | -7.0 ± 4.8 |
| `segher+cfg:fuel_keep=1` | 100 (seed 46) | 34 (32) | +2.0 ± 3.8 |
| `segher+cfg:fuel_keep=2.5` | 200 (seeds 46, 47) | 78 (72) | +3.0 ± 3.0 |
| `segher+cfg:fuel_keep=4` | 200 (seeds 46, 47) | 73 (72) | +0.5 ± 3.4 |

SEGHER's 32 on seed 46 was 28 in `results/segher-er-vs-as`; main moved in between (PR 265).

Behaviour (`control_audit`, 60 games; `er_audit`, 80 games, both seats):

- `sweep_keep=2`: Malicious inked 44 -> 4, cast 21 -> 51, characters it removed 9 -> 30; Wither cast 2 -> 13,
  removed 4 -> 24. Amber/Steel's lore after our turn 5 does not drop (10.7 -> 11.2) and the win rate falls: the
  sweeps cost the ink and cards the Leviathan turn needs, and Amber/Steel refills.
- `fuel_keep=4`: actions in the discard at turn 5 4.0 -> 4.8 (people 5.5), Olaf by turn 5 in 32 -> 36 of 80
  games, The Leviathan landed 24 -> 27, wins 20 -> 24.

## Reading

Keeping the sweepers is what people do but it does not help against this Amber/Steel list in the sim; it stays
off. Playing cheap actions for Olaf's discount moves the bot toward people and is slightly positive at weight 2.5,
inside the noise (one standard error). It needs a longer run, or the other matchups, before it could be a default.
The remaining gap is larger than either: half of the games never hold all three pieces by the time the game ends.

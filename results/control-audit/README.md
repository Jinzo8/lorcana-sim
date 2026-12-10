# Control-deck audit and turn lines (2026-12-10)

Question: where do the bots lose with control decks, and what engine piece fixes the biggest part of it?

## How it was measured

`rust/src/bin/control_audit.rs` plays a hero deck against a field and counts what the bot does with every card
(seen, inked, played, discarded, left in hand, opposing characters that left play while it resolved), the ink it
leaves, the free kills it passes up, and the opponent's lore after the hero's turns 3, 5 and 7.
`python tools/control_audit_show.py FILE` prints the tables. `rust/src/bin/gamelog.rs` writes a game with card
names, for reading.

```
rust/target/release/control_audit --hero mooo --opp mooo --deck circle-of-life-worlds --games 200 > a.json
rust/target/release/gamelog mooo+search mooo+search emerald-ruby-worlds princess-aggro-worlds 21 1
```

Files here: `a_mooo_<deck>.json` (the three control decks, 800 games each against Amber/Steel, Princess Aggro,
Detectives and Porfiry) and `b_mooo_<deck>.json` (those four decks, 600 games each against the field).

## What the audit found (MOOO without search)

| Hero deck | Win rate | Hero lore - opponent lore at the end | Opponent lore after hero turn 5 |
|---|---|---|---|
| Circle of Life | 24.5% | 7.4 - 18.3 | 8.2 |
| Emerald/Amethyst | 18.4% | 6.2 - 18.8 | 6.9 |
| Emerald/Ruby | 3.5% | 2.2 - 20.0 | 8.5 |
| Amber/Steel | 69.0% | 18.4 - 10.9 | 4.3 |
| Princess Aggro | 64.5% | 17.5 - 11.3 | 4.3 |
| Porfiry | 55.7% | 14.8 - 13.1 | 4.1 |
| Detectives | 50.7% | 14.0 - 13.5 | 4.6 |

With the search on (`mooo+search` both sides) the three control decks together win 20.6% of 384 games.

Gaps, biggest first:

1. **Payoff cards are inked, not cast.** Share of copies seen that were inked / played:
   Prince Phillip 62% / 8% (Circle of Life), 37% / 8% (Emerald/Ruby); Above the Crowd 74% / 18%; Strange Things
   82% / 10%; The Horseman Strikes! 68% / 16% (Porfiry); Circle of Life 22% / 32% with 28% left in hand; The
   Leviathan 0% / 1% with 76% left in hand. The search never looks at the ink choice: the wrapped bot's instinct
   picks the card.
2. **Sweepers fire without their set-up.** Opposing characters removed per cast: Malicious, Mean, and Scary 0.77,
   Prince Phillip 1.03, Don Karnage 0.56. To Wither a Flower, which only works after a set-up, gets 2.0. The search
   scores one move and lets the rollout bot finish the turn, so a set-up move only looks good if the rollout bot
   happens to play the payoff.
3. **Control loses the race before it stabilises.** Against Amber/Steel and Princess Aggro the opponent has 10 to 12
   lore after the control deck's fifth turn. Mulligans send Malicious and To Wither a Flower back against aggro.
4. **The value model was trained on games where control loses**, so the leaf judge rates control positions low.
5. **Effect choices are fixed rules.** Circle of Life's free play, Milo's bounce and Tod's discard are not searched.
6. **Rollouts play both sides without plans**, so the opposing aggro deck never holds back from a sweeper.
7. **Other decks.** Detectives and Porfiry skip their ink on 41% and 38% of turns. Judy Hopps - Always Vigilant
   banishes 0.36 to 0.39 characters per cast and Gaston 0.56 to 0.66.

Free kills (the attacker survives, an exerted character dies) are taken: passed on 5% of the turns that had one
with Circle of Life and under 1% with the other decks. Leaving an on-board lethal is also rare, so the hard rules
do their job.

## Turn lines (gaps 1 and 2)

`rust/src/bot/lines.rs`, switched on with `lines=true` in a search bot's name (`mooo+search:lines=true`).

- **Planner.** At each searched decision it walks this turn's plays, songs, shifts, abilities and banishing
  challenges up to 5 moves deep (300 positions at most) on the copy the search already ranks on, and keeps the lines
  that swing the board by at least 3 lore-equivalents and by 1.5 more than both the best single move and the sum
  of the line's moves made one at a time. The swing is the worth of the characters removed (`control::worth`: lore
  over the turns it has left, plus the card and its body), minus ours, plus the lore that moved. It reads no card
  names, so it works for every deck.
- **Search.** Each line is one more candidate. Its rollouts play the whole line, then the rollout bot finishes the
  turn, and the same leaf judge scores it against the single moves. Lines get their own rollouts on top of `sims`.
  The rest of a chosen line is offered again at the next decision.
- **Holding.** Before the bot inks, the cards of the best line available with this turn's ink, or with `hold` more
  (default 2), are taken off the list of cards to ink while another card can be inked. When this turn's ink is
  what brings a line online, the ink is made even if the bot would have stopped inking.

### Result

Same deals and seeds, hero on the control deck against `mooo+search` (`tools/control_paired.py paired-base.jsonl
paired-lines.jsonl`):

| Hero deck | Games | `mooo+search` | with `lines=true` | Difference (95%) |
|---|---|---|---|---|
| Circle of Life | 128 | 35.2% | 35.2% | 0.0 ± 9.0 |
| Emerald/Amethyst | 128 | 19.5% | 28.9% | +9.4 ± 7.0 |
| Emerald/Ruby | 128 | 7.0% | 16.4% | +9.4 ± 6.3 |
| All three | 384 | 20.6% | 26.8% | **+6.2 ± 4.4** |

Other decks, same method (`paired-mid-base.jsonl`, `paired-mid-lines.jsonl`): hero on Detectives or Porfiry against
the other of the two, Amber/Steel and Princess Aggro, 64 paired games: 40.6% without, 39.1% with, -1.6 ± 9.3. No
sign of harm and no sign of gain at this size. Amber/Steel and Princess Aggro as the hero are not measured: their
searched games take 40 to 160 s each on the cloud machine.

The first version (no synergy test, lines sharing the rollout budget, no forced ink) scored +3.1 ± 6.9 over the
first 192 of these deals. The version above was changed from reading its traces, then run on all 384.

Cost: no visible change on the control decks' games (8 to 10 s each, four games); on wide boards the planner adds
roughly a third (four games, each with and without: 39 -> 45 s, 108 -> 165 s, 10 -> 27 s, 10 -> 6 s; the games
diverge, so this is rough). The ink step walks the planner three times and is the first place to trim.

## Next, in order

1. Search the ink choice itself, with the held cards as a prior, and retrain the value model on games played with
   lines on (gap 4).
2. Matchup-aware mulligan for the control decks: keep the cheap sweeper and its set-up against fast colours (gap 3).
3. Search the effect choices that decide a line (which card a discard, a bounce or a free play takes) (gap 5).
4. Give the rollout bots the lines too, so both sides play around sweepers (gap 6).

# Win odds from the kept hand, and matchup win rates (pilot, 2026-12-08)

Question: Lorcana has hidden information, so how likely is a given post-mulligan hand to win, and what does that
say about which hands, decks and play styles win?

## Method: fixed-hand replays (`handodds/sim.py`)

1. Deal a random 7 and let the deck's own mulligan choose what to keep. That kept hand is one sample.
2. Replay that exact kept hand many times (100 here), each time with a fresh shuffle of the rest of the deck,
   a fresh opponent deck and opening hand, half on the play and half on the draw.
3. The hand's win rate over its replays estimates **P(win | kept hand)** with the hidden information
   (opponent's hand, both players' draws) averaged out. Replay *k* uses the same seed for every hand, so all
   hands face the same opponent shuffles (common random numbers), and hand-vs-hand differences are sharper.
4. Subtract the replay noise from the spread of per-hand win rates to get the true hand-to-hand spread,
   and shrink each hand's estimate toward the mean (empirical Bayes) before ranking hands.

This differs from the existing keep-7 model (`lorcana/mulligan.py`), which fits one noisy game per hand.
Here each hand gets its own measured win rate, so hand features and per-card effects can be read directly.

Pilot runs used the fast greedy AI (~0.1 s a game; Optimus is ~20 s a game), in the cloud, about 6 minutes in all.
Treat the numbers as a demonstration of the method: greedy plays worse than Optimus and some decks suffer more.

## Results

### Matchups, 8 decks, 300 games per pair (greedy) — `pilot-matrix-greedy-report.txt`

| Deck | overall | on play | on draw |
| --- | --- | --- | --- |
| amber-steel | 82.4% | 92.3 | 72.5 |
| princess-aggro | 71.4% | 83.2 | 59.5 |
| porfiry | 63.3% | 67.8 | 58.8 |
| porfiry-v1 | 58.7% | 62.3 | 55.1 |
| detectives | 57.8% | 64.5 | 51.1 |
| emerald-amethyst-red | 38.5% | 42.0 | 35.0 |
| circle-of-life | 26.0% | 27.1 | 25.0 |
| emerald-ruby | 1.9% | 1.4 | 2.3 |

Emerald/Ruby at 1.9% means the greedy AI (or the engine) can't play that deck; it needs a look before its numbers mean anything.
For the five older decks, the Optimus keep-7 data (4,496 games, `optimus-keep7-matrix-report.txt`) gives the same order:
Amber/Steel 71.5%, Porfiry 47.7%, Circle of Life 29.6%. Porfiry vs Amber/Steel is 30.7% with greedy and 35.2% with Optimus.

### Porfiry vs Amber/Steel: 60 kept hands x 100 replays — `pilot-porfiry-vs-amber-steel-report.txt`

- Average 28.7%: 44.1% on the play, 13.2% on the draw.
- True hand-to-hand spread: sd about 8 points (replay noise 4.4). Hands run from about 7% to 40% (shrunk).
- Which hand you keep explains about 3% of the game-outcome variance. Play/draw explains about 12%. The rest is draws and play.
- Curve matters, inkable count barely does: cheap cards (cost 2 or less) r = +0.61, average cost r = -0.61, inkables r = +0.09.
- Best cards to hold: Judy Hopps - Day Camp Instructor (+7.8 pts), Higgins (+5.6), Eilonwy (+5.1).
  Worst: Hamm - Piggy Bank (-10.8), Nick Wilde - Toy Drive Officer (-8.7), Judy Hopps - Always Vigilant (-7.8).
- **The current mulligan keeps hands it shouldn't.** The worst kept hands (5-10%) hold four or five 4-drops.
  Those are hands to send back, so the mulligan rules for Porfiry need a cap on 4+ cost cards.

### Amber/Steel vs Porfiry: 60 kept hands x 100 replays — `pilot-amber-steel-vs-porfiry-report.txt`

- Average 73.6%: 87.6% on the play, 59.6% on the draw. Hand-to-hand sd about 12 points (hands 50% to 98%).
- The hand explains about 7% of outcome variance (play/draw 10%). The strong deck has more upside from a good hand.
- Lilo - Bundled Up in the kept hand: +24 points (12 hands). Mickey Mouse - Expedition Leader: -9.

## Proposed next steps

1. **Check the greedy results with Optimus** (on Hayden's computer): the same 60 Porfiry hands x 30 replays with
   Optimus, about 1,800 games, roughly 1-2 hours. If the hand rankings agree, greedy can map hands cheaply
   across every matchup and Optimus confirms the top and bottom ones.
2. **Matchup table at Optimus level** for all 8 decks, about 200 games a pair, overnight on Hayden's computer.
   Fix or explain Emerald/Ruby first.
3. **Hand-odds model:** fit P(win | hand, play/draw, opponent) on the per-hand win rates (much cleaner targets than
   single games), then plug it into the mulligan and test with `h2h_all.py`.
4. **Compare play styles on the same hands:** replay identical hands and seeds with Optimus, Megatron and ISMCTS
   (and aggro/control weight settings). Paired on seeds, the per-hand difference shows which style wins
   with which kind of hand. Log each game's line (ink timing, quest vs challenge by turn) to see what the
   winning lines do differently.

Commands:
```
python -m handodds.sim hands --deck porfiry --opp amber-steel-worlds --hands 60 --reps 100 --out results/handodds/x.jsonl [--ai optimus]
python -m handodds.report hands results/handodds/x.jsonl
python -m handodds.sim matrix --games 300 --out results/handodds/m.jsonl [--ai optimus]
python -m handodds.report matrix results/handodds/m.jsonl
```

## Check against human data (duels.ink opener stats) — `human-check.txt`

`python -m handodds.human_check <pilot file>` lines up each card's sim effect (hand win rate with the card minus
without) with duels.ink's human numbers for the closest archetype (win rate when kept minus when tossed, and keep rate).

- Agreement is weak but positive: rank correlation with human kept-minus-tossed +0.29 (Porfiry) and +0.24 (Amber/Steel);
  with human keep rate +0.44 and +0.30. The 60-hand pilot measures each card to about ±5 points, so some of the gap is noise.
- Both agree that cheap early plays are good keeps (Judy Hopps - Day Camp Instructor, Higgins, Eilonwy, Mickey - Best in Town,
  Lilo - Snow Artist) and that pricey 4-6 drops are weak keeps.
- Disagreements worth a look, since each points at the AI rather than the card:
  - Lilo - Bundled Up (Amber/Steel): sim +24 points, humans -1. She ignores the first damage on the opponent's turn,
    and the greedy opponent probably keeps challenging into her.
  - Hamm - Piggy Bank (Porfiry): sim -11, humans keep it 77% (+1). The AI likely misuses its "exert: next character costs 1 less".
  - Pudge - Controls the Weather (Amber/Steel): humans +10, sim -3. Free with a Lilo in play; the AI may not set that up.
- Caveats: humans pick what they keep (selection bias), face the whole meta rather than one opponent,
  and duels.ink "Detectives"/"Rockstar Aggro" are close to, not the same as, our lists.

Use for calibration later: shrink the sim's per-card and matchup numbers toward the human ones, and treat big gaps
(like the three above) as AI bugs to fix before trusting the sim on those cards.

## Human matchup win rates (duels.ink) vs the sim — `human-matrix.txt`

New data: `lorcana/data/duels_matchups.json` (refresh with `tools/duels_matchups.js` in the duels.ink console).
Each of our 8 decks is matched to the closest duels.ink archetype by decklist. Porfiry, Porfiry v1 and Detectives
all land on "Detectives" with low similarity (~0.5), so they share one set of human numbers. The other decks match well (0.73-0.92).
Human numbers come from 3,000 to 19,000 Bo1 games per matchup (±1-2 pts).

- **Direction mostly right, size badly inflated.** Greedy sim vs human: r = +0.76 over 25 matchups, but the sim's matchups
  spread about 3.5x wider than human ones (sd 36 vs 10 pts from 50%). Optimus keep-7 data (5 matchups) does the same: sd 20 vs 6.
  Real Bo1 matchups sit between about 32% and 65%; the sim produces 10-90% results.
- A first calibration: human log-odds ≈ 0.15-0.2 x sim log-odds (greedy k = 0.14, Optimus k = 0.19, Emerald/Ruby left out).
  So a 75% sim matchup means roughly 54-55% in human play.
- **Where the sim is wrong in direction**, so a calibration factor won't fix it:
  - Circle of Life vs Princess Aggro: human 51%, sim 11%.
  - Porfiry/Detectives vs Circle of Life: human 50%, sim 82-88% (Optimus: 66%).
  - Emerald/Ruby: human 35-61% depending on matchup, sim 0-9%. This deck is broken in the sim.
  - Circle of Life vs Emerald/Amethyst: human 48%, sim 27%.
- Play/draw: in human play, going first wins 51-60% of games depending on colours (duels.ink). In the sim, Porfiry vs Amber/Steel is 44% on the play and 13% on the draw, a far bigger gap.

Takeaway: use human matchup numbers as the matchup anchors. Use the sim for *relative* comparisons within a matchup
(which hand, which line), after fixing the decks whose direction is wrong.

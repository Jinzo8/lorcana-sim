# The mulligan: what people keep, what wins, and a learned keep for the bots (2026-12-10)

Hayden asked for a deep look at the mulligan ("arguably the most complex part of the game"). In Lorcana you may
put any number of your opening 7 on the bottom and draw that many, once. So the decision is which subset to keep,
given your deck, the opponent's deck and play/draw. This covers what the bots did, what the human replays say,
and the new learned mulligan, which is now the default for the roster bots.

## 1. What the bots did

`bot/mulligan.rs` keeps each card with the rate duels.ink players keep it (per deck, play/draw), at temperature 0
for MOOO, CODY and MATT, i.e. keep the card if people keep it at least half the time. It scores each card on its
own: it never looks at the rest of the hand (ink count, curve, duplicates) or at what a redraw would bring.

Measured (810 games, MOOO, `mull_data --hero-mull bot`): MOOO sends back **1.95 cards** on average. Per deck:

| Deck | Sent back |
| --- | --- |
| Circle of Life | 5.0 |
| Detectives | 3.3 |
| Amber/Steel | 3.1 |
| Emerald/Amethyst | 2.8 |
| Princess | 2.7 |
| Amber/Amethyst | 0.7 |
| Amethyst/Steel, Amethyst/Ruby, Emerald/Steel | **0.0** |

The keep-rate table has no data for the three newest lists (and almost none for Amber/Amethyst). Every card falls
back to the 55% base rate, and at temperature 0 that means keeping all seven, every game. Four of the nine proven
decks were effectively playing without a mulligan.

## 2. What the human replays say

Source: the duels.ink replays on Hayden's PC (8,476 files), read with `tools/duels_openers.py` and analysed with
`tools/mull_human.py`. That gives 7,243 games with a known opening hand, mulligan and winner. Mostly four strong
accounts, 54% wins overall, decks from every Core archetype; only about 550 games use one of the sim's exact lists.

- **People mulligan hard:** 4.15 cards on average, the same on the play and on the draw. Only 2% keep 7.
- **Play vs draw:** 61% wins on the play, 48% on the draw (+13.6 points with the hand held fixed).
- **What a good final hand has** (logistic fit on the final 7, controlling for player and deck colours; points
  are approximate): a 1-drop +6, a 2-drop +6, a 4-drop +3, a 3-drop +1.7 (not significant); all seven inkable
  about -4 (not significant); each 5+ cost card about -0.7.
- **The mulligan repairs bad hands:** once the final hand is known, the dealt hand's ink count and curve predict
  almost nothing.
- **Light vs heavy:** players who sent back 2 or fewer won about 4.6 points more than those who sent back 3 to 5,
  and those who sent back 6 or 7 about 4.4 points less, with the dealt hand's features held fixed. That is partly
  hidden hand quality (a player keeps because the hand is good in ways the features miss), so it is not a rule.
- **The opponent's mulligan tells you something:** when the opponent sent back 6-7 we won 59-60%, vs 52-55% when
  they sent back 1-4.
- **Malicious, Mean and Scary / To Wither a Flower** (the control audit's question): people keep Malicious about a
  third of the time and Wither about half. Keeping Wither went with more wins against most colour pairs (e.g. vs
  Amber/Steel 55% kept vs 31% sent back, n=27), keeping Malicious did not. Samples are small (14-120 per pair).

## 3. The learned mulligan (`bot/mullmodel.rs`)

**Data.** `mull_data` (new bin) plays games where the hero keeps a random 7 (`--hero-mull keep7`), so the hands
are a fair sample, and the opponent mulligans as usual. 170,000 games, MOOO without the turn planner on both sides
(~65 games/s; with the planner it is ~10/s), every ordered pairing of the 9 proven decks: ~18,900 hands per deck,
~2,100 per matchup. Data: `keep7-170k.jsonl.gz`.

**Model** (`tools/fit_mull.py`, weights in `rust/data/mull_model.json`). One logistic model per deck:
P(win | 7-card hand, play/draw, opponent's deck). Features: play/draw, inkable-count buckets, has a 1/2/3/4-drop,
number of 5+ cost cards, play x 1/2-drop, and per card "has one" and "has a second". The opponent's deck adds an
intercept plus per-matchup card deviations with a stronger penalty, so a matchup model is the deck model nudged
toward that matchup's data. 5-fold cross-validated log loss, every deck: hand features beat the opponent-only
baseline by 0.007 to 0.025 nats, and the matchup terms helped on all 9 decks at penalty 100 (`fit-report.txt`).

**Decision.** For every distinct keep (at most 128 for 7 cards), the replacements come from the 53 cards left in
the deck. The cards sent back go to the bottom, so they can't come back. Each keep's model win chance is averaged
over the same 160 random deck orders, and the bot keeps the best. If the opponent's colours are shown
(`Game.public_colors`: the league runner does this; duels.ink shows them too), it averages over the opponent decks
with those colours, otherwise over all nine. Decks the model doesn't know (anything outside the 9 proven lists)
keep the old human-rate mulligan.

It sends back about 3.1 cards on average (2.7 to 3.4 by deck), the same on the play and the draw. That sits
between old MOOO (1.95) and people (4.15).

What the model values (pooled log-odds of holding one copy, vs a random other card): Pluto +0.49 (Detectives), Woolter
& Jesse +0.52 (Emerald/Steel), Pepita +0.39-0.41 (Amethyst/Steel, Amethyst/Ruby), Dale - Ready for His Shot
+0.33-0.37 (Amber/Steel, Princess), Chernabog +0.34 (Circle of Life). Worst: Circle of Life itself -0.33, Peter
Pan's Shadow -0.38, Can't Hold It Back Anymore -0.35. For Circle of Life, To Wither a Flower is +0.08 pooled
and +0.25 vs Princess; Malicious, Mean and Scary is -0.06 pooled, +0.10 vs Princess and -0.20 vs Detectives. So
against aggro, the model now keeps the removal the old bots threw back.

## 4. Results

Paired games (same seeds, decks, seats; `tools/paired_cmp.py`), mirror against MOOO:

| Test | Games | Win-rate change |
| --- | --- | --- |
| MOOO (turn planner on), final model, fresh seeds (`paired-mooo-seed8.txt`) | 2,160 | **+4.2 ± 1.2** |
| MOOO, first model on 42k hands (`paired-mooo-seed6-model42k.txt`) | 1,440 | +3.5 ± 1.5 |
| MOOO without planner, first model | 1,440 | +4.2 ± 1.4 |
| CODY (no search) vs MOOO on the old mulligan, fresh seeds (`paired-cody-seed9.txt`) | 1,080 | +3.3 ± 1.8 |
| MATT (no search), same (`paired-matt-seed9.txt`) | 1,080 | +2.0 ± 1.8 |

By deck, final model: Emerald/Amethyst +10.0, Amethyst/Ruby +7.5, Amethyst/Steel +6.2, Princess +6.2, Emerald/Steel
+2.9, Amber/Amethyst +2.5, Amber/Steel +2.1, Circle of Life +1.7, Detectives -1.2 (each ± ~3.5).

Ladder under search (`mull-model` vs `mull-base`, same build, quick run of 16 blocks against cody, matt and
mooo): +0.0 ± 10.8 points (95% range) on 144 shared games. That is far too few to see a 4-point change. A
searched paired run big enough to see it (about 2,000 games) would take about 5 hours on this 4-core box.
The unsearched paired runs above are the evidence. The search uses the wrapped bot's mulligan, so it gets the
same keeps.

## 5. Default

Hayden (2026-12-10): make it the default. `bot_config` sets `mull_model = 1` for the roster bots (cody, matt, mooo,
kriston and the bots that wrap them, so every search bot too, since the search uses the wrapped bot's mulligan).
`+cfg:mull_model=0` turns it off. Unchanged: the `-v4` parity bots, the `-v5`/`-d1`/`-classic` variants and MIMIC
(which should mulligan like people). The ladder gauntlet is pinned to the old mulligan with `+cfg:mull_model=0`.

## 6. Gaps and next steps

- The hand model is fit on MOOO games without the turn planner and without search. The pilot matters: a model fit
  on searched games would value cards the search plays well. About 10x the cost with the planner on.
- The model is per exact decklist: a new proven deck needs `mull_data` games and a refit (about 20k hands per deck).
  Until then it falls back to human keep rates, and the fallback for unknown lists still keeps 7.
- People send back a card more than the model does. Fitting on human replays could show whether the sim's bots
  under-value digging. The extracted human data mostly covers other lists, so it can't be plugged in directly.
- Card-pair terms (Shift targets with their base character, songs with singers) are not in the model yet.
- The opponent's own mulligan count is a free signal after both mulligans (see section 2). Nothing uses it yet.

# Hand-aware inking and mulligan (2026-12-11)

Hayden's ask: the ink and mulligan choices should value a card by the other cards in hand, not by one fixed
score per card.

## What the bots did before

- **Ink choice** (`greedy.rs` `keep_values`): a hand-written keep value (curve needs, a fixed list of combo
  partners) minus 8 x a human ink score that is **one preference per card** plus six position features
  (`lorcana/data/human_ink.json`, fit on 6,344 decisions), plus a small value-net term. The preference is the same
  whatever else is in hand.
- **Mulligan**: for the 9 proven lists, the learned win model (`mullmodel.rs`, PR 201). Its hand context is the
  curve only (inkable count, has a 1/2/3/4-drop, number of 5+ cards) plus **one additive term per card**: no term
  says two cards are worth more together. Any other deck falls back to per-card duels.ink keep rates.

## Data

`mulligan-study/openers.jsonl` (8,476 of Hayden's duels.ink replays, four strong accounts) logs every draw, play
and ink of the replay's own player, so the **full hand at every ink** can be rebuilt
(`tools/hand_ink_data.py`): hand = dealt - sent back + drawn, then each draw added and each play / ink removed.
A game is cut at the first ink of a card the rebuilt hand doesn't hold (the logs don't name discards), and only a
game's first 8 inks are used.

- `ink.jsonl.gz`: 39,228 ink decisions with the whole hand (6x the old model's data, and no partial-hand bias).
- `mull.jsonl.gz`: 8,162 opening hands with the cards sent back.

Check on the rebuild: on the play the hand at the first ink is 7 cards in 3,873 of 3,873 cases; on the draw it is
8 in 3,719 of 4,110 (the rest are 7: the log missed the first draw).

## The models

Both are fit to **what the human did**, with pair terms so a card's score moves with each other card in hand.

**Ink** (`rust/data/hand_ink.json`, `tools/fit_hand_ink.py`), a choice logit over the inkable cards in hand:

    score(c | hand) = pref[c] + w . features(c, hand, ink) + sum over other cards h in hand of pair[c, h]

`pair[c, h]` exists for pairs seen together 15+ times (8,732 pairs), with a 5x stronger shrinkage than `pref`.

**Mulligan** (`rust/data/hand_mull.json`, `tools/fit_hand_mull.py`), one keep / send decision per dealt card:

    logit P(keep c | 7 dealt, play/draw) = b + pref[c] + w . features(c, hand) + sum of pair[c, h]

What the pairs learned, restricted to cards of the Circle of Life list (negative ink score = kept):

| ink | keep at the mulligan |
|---|---|
| -0.71 Max Goof - Karaoke Star with To Wither a Flower | +1.38 Malicious, Mean, and Scary with To Wither a Flower |
| -0.69 Max Goof - Chart Topper with Max Goof - Karaoke Star | +0.95 To Wither a Flower with Malicious, Mean, and Scary |
| -0.63 Circle of Life with Prince Phillip - Vanquisher of Foes | +0.79 Max Goof - Chart Topper with Max Goof - Karaoke Star |
| -0.60 Malicious, Mean, and Scary with Max Goof - Chart Topper | +0.74 Ariel - Ethereal Voice with Angel - Siren Singer |
| -0.59 Malicious, Mean, and Scary with To Wither a Flower | +0.73 Malicious, Mean, and Scary with Max Goof - Karaoke Star |

Across all decks the strongest are shift lines and engines: keep Tramp with Lady (+1.76), Bullseye with Woody
(+1.71), Lilo - Escape Artist with Bobby Zimuruski (+1.67); don't ink Touch the Sky with Paradise Falls (-1.14).

### Held-out fit (1 game in 5 never used for fitting)

| ink model | picks the human's card | log loss |
|---|---|---|
| uniform guess | 28.3% | |
| old `human_ink.json` (what the bots use) | 46.5% | 1.239 |
| refit, card only | 49.7% | 1.149 |
| + hand curve features | 50.1% | 1.144 |
| **+ pairs** | **52.2%** | **1.098** |

| mulligan model | keep/send choices right | log loss |
|---|---|---|
| constant | | 0.675 |
| card + cost + play/draw | 77.1% | 0.486 |
| + hand shape | 78.0% | 0.462 |
| **+ pairs** | **80.4%** | **0.430** |

So the other cards in hand carry real information about what a human does, for both decisions.

## In the bot (opt-in, Rust only)

`rust/src/bot/handink.rs`. Opt-in for bots without the search; on by default for search bots (see Recommendation).

| setting | what it does |
|---|---|
| `+cfg:hand_ink=W` | the ink choice uses the hand-aware model with weight W in place of the card-only one (which weighs 8). Suggested 16. |
| `hand_ink_base=X` | weight of the hand-written keep value alongside it (default 1) |
| `hand_ink_pair=X` | scale of the pair terms (default 1; 0 = no hand context, for the ablation) |
| `+cfg:hand_mull=W` | mulligan. On a deck the win model knows: adds W x (mean log-likelihood of the human making those 7 choices) to the win model's score of each keep (suggested 0.05). On any other deck, or with `mull_model=0`: keeps exactly the cards the human model keeps more often than not. |

It stacks with the other ink work: `song_keep` (PR 219) and `recur` (PR 221) still add to the keep value;
`ink_reach` (deep-spectate branch) decides whether to ink, this decides which card.

## Yardstick 1: how close to the human choice (games the fit never saw)

`ink_agree` and `mull_agree` (new bins) put each human decision in front of a roster bot. Built with the fits that
left the held-out games out.

| bot | same ink card as the human |
|---|---|
| mooo (also cody, matt: same ink code) | 41.9% |
| `+cfg:hand_ink=4` | 46.4% |
| `+cfg:hand_ink=8` | 48.2% |
| `+cfg:hand_ink=16` | **49.2%** |

Cards the bot over-inked most (share of the times the card was an option):

| card | humans ink | bot before | hand_ink=16, pairs off | hand_ink=16 |
|---|---|---|---|---|
| Bobby Zimuruski - Spray Cheese Kid | 33% | 83% | 62% | under 42% (out of the 25 most over-inked) |
| Above the Crowd | 16% | 70% | 45% | 34% |
| Max Goof - Rebellious Teen | 21% | 56% | | 35% |
| Angel - Experiment 624 | 29% | 57% | | out of the 25 most over-inked |
| Piercing Attack | 9% | 49% | 34% | 33% |

With the pair terms switched off (`hand_ink_pair=0`) the agreement is 45.9%: the pairs are worth 3.3 of the 7.3
points.

Mulligan, on the humans' own decks (none is one of the 9 proven lists, so the win model doesn't apply):

| bot | keep/send choices matching | whole hand matching | cards sent back |
|---|---|---|---|
| humans | | | 4.16 |
| mooo | 50.8% | 3.1% | 1.14 |
| `+cfg:hand_mull=...` | **80.8%** | **22.0%** | **4.24** |

Off the proven lists the current bots keep almost everything (no keep-rate data for the deck). This is the
clearest gain here: any deck that is not one of the nine now gets a human-like mulligan.

## Yardstick 2: win rate in the sim

MOOO vs MOOO, every proven deck against every proven deck, both seats, same deals for both arms
(`tools/hand_ink_paired.py`), 3,240 paired games per set of deals. Points of win rate, B - A.

| B (A = mooo) | deals 1 | deals 2 | deals 3 | pooled |
|---|---|---|---|---|
| `hand_ink=16` | +0.8 | +0.5 | -1.0 | **+0.1 ± 0.5** |
| `hand_ink=8` | -0.4 | +0.8 | | +0.2 ± 0.6 |
| `hand_ink=4` | -0.9 | | | -0.9 ± 0.8 |
| `hand_ink=16,hand_ink_pair=0` | | +1.0 | | +1.0 ± 0.8 |
| `hand_mull=0.05` | | +1.2 | -0.1 | **+0.6 ± 0.5** |
| `hand_ink=16,hand_mull=0.05` | | | -0.3 | -0.3 ± 0.9 |

Without the learned win model (A = `mooo+cfg:mull_model=0`, the old per-card keep rates; B adds `hand_mull=1`, the
human model alone): **+0.2 ± 1.0** over 3,240 paired games. Amber/Amethyst, the proven list the old keep rates
have almost no data for (the bot keeps all 7), reads +11.1 ± 3.4 on this one set of deals; the other eight are
within two standard errors of zero, and single-set per-deck numbers have not been reliable here (see below).

Control decks against aggro decks (360 games per set): -1.9, -0.6, +0.3 for `hand_ink=16`; +0.3, +0.6 for
`hand_mull=0.05`. No movement toward the human control-vs-aggro numbers.

**Reading:** against the sim's own bots neither piece changes the win rate by an amount these tests can see
(about 1 point). Per-deck numbers swing by 5+ points between sets of deals and are not reliable at 360 games: on
deals 1 Amethyst/Ruby was -8.6 and Amber/Steel +6.9, on deals 2 they were -1.7 and -0.6. Only Princess was positive
on both (+4.7, +4.4).

This matches every earlier ink test (PR 173's ink search, `song_keep`): human-like inking pays only when the bot
then plays what it kept. The control-audit comparison on Amethyst/Ruby shows the mechanism: with `hand_ink` the
bot inks Merlin's Shop 21% instead of 33% and plays it more (45% -> 54%), but it also inks Hades - Looking for a
Deal 51% instead of 36% and casts it less (58% -> 43%), as humans on that deck do; the bot does not turn the Shop
into the value humans get from it.

## Under the search (added later the same day)

`mooo+search` piloting Circle of Life against `mooo+search` on Amber/Steel, Princess and Emerald/Steel, both seats,
same deals per arm, 300 paired games per set of deals (`results/hand-ink/search/`).

| B (A = mooo+search) | deals 710000 | deals 720000 | pooled |
|---|---|---|---|
| `+cfg:hand_ink=16,hand_mull=0.05` | +4.0 ± 2.9 (32.7% -> 36.7%) | +4.0 ± 3.1 (33.0% -> 37.0%) | **+4.0 ± 2.1** (600 games) |
| `+cfg:hand_ink=16,hand_mull=0.05,recur=1` | +3.3 ± 2.9 | | |
| `+cfg:recur=1` | +0.7 ± 1.5 | | |

Unlike the no-search tests, the hand-aware pieces lean positive here and the same on two independent sets of
deals: about 1.9 standard errors, so likely real but not proven. The recursion value adds nothing on top. The HUMAN
bot thread (PR 235) saw the same shape: its hand-model switch was +1.5 without the search and +10.4 ± 9.2 with it
(144 games). Not separated here: how much is the ink choice and how much the mulligan.

### All nine proven decks under the search

`mooo+search` on every proven deck against `mooo+search` on every proven deck, both seats, 4 deals per pairing,
same deals per arm: 648 paired games per arm, one shared baseline (47.5%), main at a617ffb
(`results/hand-ink/search9/`).

| B (A = mooo+search) | win rate | change |
|---|---|---|
| `+cfg:hand_ink=16,hand_mull=0.05` | 52.2% | **+4.6 ± 2.1** |
| `+cfg:hand_ink=16` | 50.3% | +2.8 ± 1.9 |
| `+cfg:hand_mull=0.05` | 49.5% | +2.0 ± 1.6 |

The two pieces add up (2.8 + 2.0 against 4.6 together). With both on, eight of the nine decks are at or above
zero (Emerald/Steel -1.4 ± 6.1); the largest are Circle of Life +15.3 ± 7.0, Emerald/Amethyst +11.1 ± 7.0 and
Princess +9.7 ± 6.3, but at 72 games a deck those are not reliable one by one. The three arms share one baseline,
so they are not independent of each other; the independent evidence is this run plus the two Circle of Life runs
above (+4.0, +4.0, +4.6).

## Recommendation

- **On by default for every search bot since 2026-12-11 (Hayden's choice):** `hand_ink=16`, `hand_mull=0.05`
  (`roster.rs resolve`). `-nohand` in the name, or `+cfg:hand_ink=0,hand_mull=0`, turns them off. Bots without the
  search are unchanged (no gain measured there), and the ladder gauntlet is pinned with `-nohand`. The search's
  rollout bots play as before.
- `hand_mull` is worth turning on for decks outside the nine proven lists (the overlay, new decks): it replaces
  "keep nearly all 7" with a human-like mulligan. That is Hayden's call.
- The value of `hand_ink` is as the keep-side half of the control fixes that make the bot *play* its engine cards
  (`recur`, Merlin's Shop). Re-test it stacked with those, and under the search with a control hero.
- A win-based (not imitation) pair model would need randomised ink choices in self-play, about 100k games per deck;
  not attempted.

## Reproduce

    python tools/hand_ink_data.py openers.jsonl --out /tmp/hand           # or gunzip the two files here
    python tools/fit_hand_ink.py /tmp/hand/ink.jsonl --compare --out rust/data/hand_ink.json
    python tools/fit_hand_mull.py /tmp/hand/mull.jsonl --compare --out rust/data/hand_mull.json
    cargo run --release --bin ink_agree -- /tmp/hand/ink.jsonl mooo "mooo+cfg:hand_ink=16" --holdout 5 --by-card
    cargo run --release --bin mull_agree -- /tmp/hand/mull.jsonl mooo "mooo+cfg:hand_mull=0.05" --holdout 5
    python tools/hand_ink_paired.py --a mooo --b "mooo+cfg:hand_ink=16" --seeds 20 --seed0 91000,200000,300000 --out /tmp/paired

For a clean held-out number, fit with `--train-only` before building `ink_agree` / `mull_agree`; the shipped files
are fit on all games (with them the held-out ink agreement reads 54.5%, which is not a fair number).

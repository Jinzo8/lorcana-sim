# Remaining human-likeness gaps: what drives them, ranked fixes (2026-12-09)

Follow-up to [results/human-style](../human-style/README.md) and the 64-game test with every human option on
(project file `mvo-human-test-2026-12-09/FINDINGS.md`). Nothing new is built here except two scorecard changes.

## Scorecard fixes (`tools/style_card.py`)
- **Hand size bug.** The replay owner's hand is stored as a list of cards, not a count; the scorecard read it as 0,
  so half of people's turns counted an empty hand. Corrected, people end turns with **2.90** cards, not 1.45. The
  AIs (2.46 / 2.50) hold slightly *fewer*. The "AIs sit on cards" gap does not exist.
- **New: ready characters.** Characters that could quest or challenge at the start of the turn (dry, not exerted),
  and what happened to them.

56 Optimus vs Megatron games, every deck pairing ([scorecard.md](scorecard.md)):

| | People | Megatron | Optimus |
| --- | --- | --- | --- |
| Quests per turn | 0.64 | 1.06 | 1.05 |
| Ready characters at turn start | 1.41 | 1.75 | 1.82 |
| ... quested | 44% | 61% | 58% |
| ... challenged | 22% | 29% | 29% |
| ... stayed home (incl. singing / exert abilities) | **35%** | **10%** | **13%** |
| Challenge before the first play | 22% | 56% | 45% |
| Ink left when passing | 0.86 | 1.31 | 1.23 |
| Hand when passing | 2.90 | 2.46 | 2.50 |
| Inked on own turn 6 / 7+ | 64% / 42% | 63% / 48% | **34% / 23%** |

So the quest gap has two halves: the AIs have about 0.4 more ready characters per turn (they play more characters
on turns 2-4: about 1.6 plays vs people's 1.3), and they send far more of them out (people keep a third home).

People's "keep home" is partly about risk and partly about value (S14 replays, ready characters, lore below 14):
1-lore characters that an opposing character could banish next turn quested 34% of the time, safe ones 46%;
2+-lore characters 56-59% either way.

People's ink decision depends smoothly on inkwell and hand size (share of turns with an ink):

| Inkwell \ cards in hand | 1 | 2 | 3 | 4 | 5+ |
| --- | --- | --- | --- | --- | --- |
| 5 | 17% | 44% | 64% | 77% | 86% |
| 6 | 12% | 33% | 50% | 70% | 79% |
| 7 | 13% | 27% | 50% | 64% | 72% |
| 8 | 7% | 28% | 42% | 50% | 67% |

Optimus's rule (`ink_stop`: stop at 5+ ink once nothing in hand costs more and the hand is 3 cards or fewer; hard
cap 7 unless a big card is in hand) inks far less than this from turn 6. Megatron's default inking is already close
to people's; its human prior pushed turn 5-6 inking up (94% / 86%) because ink moves get no human nudge while every
other move gets a negative one, so inking wins near-ties.

## Fixes, ranked by value for effort

1. **Learned "ink this turn?" model** (small). Fit P(ink | inkwell, hand size, cards castable next turn, turn) on
   the 18,000 human turns (logistic or the table above, smoothed). Optimus: replace or blend the `ink_stop`
   thresholds. Megatron: give ink moves the nudge log P(ink) and "no ink" the nudge log P(no ink), which also fixes
   the human prior's over-inking. Fixes the largest gap left for Optimus. Strength check needed: inking past 7 cost
   strength before, but `ink_big` (ink toward a big card) gained 2.5 points.
2. **"Quest or keep home" model** (medium). A small per-character model fitted from the ~27,000 human
   character-turns: lore value, willpower left vs the strongest opposing character, Bodyguard/Evasive, lore race,
   whether it could challenge something instead. Use it as a nudge on quest moves in both AIs (as the human prior
   does), or as an extra feature for the human move net. Halves of the quest gap it addresses: the 35% vs 10-13%
   keep-home rate. Megatron's existing `quest_risk` (rules-only exposure penalty, off by default) is a cheaper first
   test of the risk half.
3. **Play before challenging, when it doesn't matter** (small). People play first in 78% of turns with both. When
   the search scores a challenge and a play within its "equal" margin and neither changes the other (the play doesn't
   give strength, Rush, Bodyguard, a challenge trigger, or need the challenger's ink), take the play first. A
   tie-break in `lorcana/sanity.py` next to `challenge_first`, used by both AIs. Megatron's human prior already moved
   this 49% → 32%.
4. **Fewer early characters** (medium, check first). The AIs have 0.4 more ready characters, from more character
   plays on turns 2-4. Part of this may be our 7-deck pool vs the whole ladder; the per-deck tables are too small to
   say. Re-run the scorecard per deck with 200+ games before changing anything.
5. **Unspent ink** (low). 1.2-1.3 vs 0.86 left when passing. Likely shrinks once 1 and 4 are done; measure again
   then.

Suggested next batch: 1 and 3 together (both small, one strength run each), then 2.

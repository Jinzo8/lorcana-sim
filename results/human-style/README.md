# Playing like people: scorecard, human mulligan, human prior for Megatron (2026-12-09)

Hayden's ask: find more ways for the AIs to copy human play. Survey and ranked proposals: [PROPOSALS.md](PROPOSALS.md).
This round builds proposals 1-3. All new options are **off by default**.

Human data: the 1,015 Set 14 duels.ink replays (`tools/human_games.py` output, kept on Hayden's PC and copied to
`data/human-s14/`, not committed), 1,013 complete games, 18,006 turns. Mulligans of people: duels.ink's opener
stats (`lorcana/data/duels_openers.json`), since replays don't say which cards went back.

## 1. Scorecard (`tools/style_card.py`)

The same play-style numbers for people and for AIs. AI side: 84 Optimus vs Megatron games, every deck pairing,
both seats and play orders ([scorecard.md](scorecard.md), with a per-deck breakdown).

| | People | Megatron | Optimus |
| --- | --- | --- | --- |
| Plays per turn | 1.41 | 1.37 | 1.32 |
| **Quests per turn** | **0.64** | **1.05** | **1.05** |
| Challenges per turn | 0.33 | 0.43 | 0.49 |
| Abilities per turn | 0.22 | 0.09 | 0.11 |
| Quest before the first play (turns with both) | 18% | 27% | 23% |
| **Challenge before the first play (turns with both)** | **22%** | **54%** | **48%** |
| Challenge before the first quest (turns with both) | 79% | 66% | 81% |
| Ink left when passing | 0.86 | 1.25 | 1.17 |
| Passed with 2+ ink up | 19% | 28% | 26% |
| Cards in hand when passing (corrected, see below) | 2.90 | 2.58 | 2.68 |
| Inked on own turn 6 / 7+ | 64% / 42% | 59% / 53% | **34% / 30%** |
| Own turn of the first challenge | 4.7 | 4.4 | 4.1 |

What stands out (same pattern deck by deck where people's decks are labelled):
- ~~People empty their hand; the AIs sit on cards.~~ **Corrected the same day:** the scorecard read the replay owner's
  hand (a list of cards, not a count) as 0 cards, halving people's number. People actually end turns with 2.90 cards,
  slightly more than the AIs. Optimus inks much less than people from turn 6 (34% vs 64%).
- **The AIs use their board more:** 65% more quests per turn and more challenges. People keep more characters home.
- **People play first, then challenge** (challenge first in 22% of such turns); the AIs challenge first about half
  the time.
- Caveat: people's games are from the whole S14 ladder, the AIs' from our 7-deck pool, so the all-deck row mixes
  deck differences in; the per-deck tables in scorecard.md compare like with like (smaller samples).

## 2. Human mulligan (`mull="human"`, both AIs)

`lorcana/duels_mulligan.human_bottom`: each card is kept with the probability duels.ink players keep it (on the
play or the draw; archetype panel rates for decks without full data; the deck's average otherwise). Hands vary
the way people's do instead of a fixed rule per card. Never bottoms all 7. `mull_temp` < 1 sharpens toward the
common choice (0 = keep when players keep it half the time).

200 dealt hands per deck ([mulligan.md](mulligan.md)). Keep-rate gap = mean |AI keep rate - people's keep rate| per
card, weighted by how often it was dealt.

| Deck | People put back | Optimus (default) | Megatron (default) | `mull="human"` |
| --- | --- | --- | --- | --- |
| Porfiry | 3.79 | 2.98, gap 25 pts | 3.23, gap 25 pts | 3.41, gap 5 pts |
| Amber/Steel | 2.94 | 2.81, gap 28 pts | 3.44, gap 30 pts | 3.20, gap 7 pts |
| Circle of Life | 4.24 | 3.81, gap 27 pts | 3.79, gap 27 pts | 4.38, gap 5 pts |
| Detectives | 3.88 | 3.10, gap 27 pts | 3.10, gap 27 pts | 3.73, gap 9 pts |

The existing per-card `duels` rule had the same 24-34 point gap as the defaults: a fixed keep/bottom per card can't
match a card people keep 45% of the time. Biggest default gaps: Optimus keeps Don Karnage on the play 91% (people
17%) and Meilin Lee - Losing Control 100% (people ~40%).

Strength, Optimus `mull="human"` vs default: **48.0% ± 5.9 over 200 paired games** (`h2h-opt-mullhuman-vs-opt.txt`):
no clear loss, but the interval allows a few points. People's mulligans are a style choice here, not a strength gain.

## 3. Human move model in Megatron (`human_prior`, `human_cap`)

Megatron had no human input. Now `MCTSPolicy(human_prior=w)` adds w x eps x (log P_human(move) - log P_human(people's
favourite)) to every playout result of a root move, at most `human_cap` x eps (eps = 0.03, the gap at which its
search calls two moves equal). It uses the rules-only net (`human_policy3_nogain.json`) through
`lorcana/humannet.py`, so Megatron still shares no code with Optimus (`tests/test_mcts.py`). Ink moves get no nudge.

Same move as the human, 656 held-out S14 positions (`tools/ai_agreement.py --policy-holdout --policy megatron`, new
`megatron` option); ink decisions (143) are unchanged by design:

| Megatron | All positions | Non-ink positions |
| --- | --- | --- |
| Default | 42% | 42% |
| `human_prior` 2 | 50% | 53% |
| `human_prior` 4 | 49% | 52% |
| `human_prior` 8 | 49% | 52% |
| **`human_prior` 4, `human_cap` 2** (strength-tested) | **52%** | **55%** |
| `human_prior` 4, `human_cap` 4 | 53% | 57% |

For comparison Optimus scores 57% on these positions and the human net alone 61%.

Strength, `human_prior` 4 + `human_cap` 2 vs default Megatron: **48.3% ± 4.5 over 288 paired games**, SPRT [-3, 0]
inconclusive (LLR -0.14): no clear loss, but not shown to be free either (`h2h-meg-hp4cap2-vs-meg.txt`).

## Commands

```
python tools/style_card.py --human data/human-s14 --ais optimus megatron --games 84 --out results/human-style
python tools/style_card.py --games 0 --mull 200 --mull-ais optimus megatron optimus-human megatron-human --out results/human-style
python tools/ai_agreement.py --data data/human-s14 --policy-holdout --policy megatron --limit 800 --ai '{"human_prior": 4, "human_cap": 2}'
python h2h_all.py '{"ai":"megatron","kw":{"human_prior":4,"human_cap":2}}' megatron --games 288 --sprt=-3,0
python h2h_all.py '{"ai":"optimus","kw":{"mull":"human"}}' optimus --games 200
```

## Next

The scorecard points at the next human-likeness targets: Optimus's inking on turns 6+, questing with characters
people would keep home, and playing before challenging. Round 2 (ready characters per turn, the hand fix):
[results/human-style2/README.md](../human-style2/README.md).

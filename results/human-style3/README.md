# Human ink timing, play before challenging, quest or stay home (2026-12-09, default on)

Fixes 1-3 from [results/human-style2](../human-style2/README.md). Data: Hayden's 1,013 complete S14 replays
(`data/human-s14`, not committed).

## What's new

| Option | Where | What it does |
| --- | --- | --- |
| `lorcana/ink_when.py` + `data/human_ink_when.json` | `tools/human_ink_when.py` | P(people ink this turn) by inkwell (0-10) and hand at turn start (0-7), smoothed toward the inkwell row. 18,737 turns; held-out log loss 0.363 vs 0.423 for the inkwell alone |
| Optimus `ink_when`, `ink_when_cap` | `ai.py` `search_ink` | nudges ink vs no-ink by `ink_when` x close x (log P - log P(usual choice)), capped |
| Megatron `human_prior` | `mcts.py` `_human_bias` | ink moves now get log P(ink), ending the turn without inking gets log P(no ink). Before, ink moves had no nudge while every other move had a negative one, so the prior made Megatron over-ink |
| `play_first` (both AIs) | `sanity.play_before_challenge` | when the search picks a challenge, a card play rated within its margin (Megatron eps, Optimus close) is made first if both orders leave exactly the same position (`sanity.order_free`, checked on copies) |
| `lorcana/quest_home.py` + `data/quest_home.json` | `tools/quest_home.py` | logistic model: does a player quest with this ready character? 26,783 character-turns, 14 features (lore, strength, willpower left, exposed to a counter-attack, can banish an exerted opponent now, lore race, board sizes). Held-out: 69.7% right vs 57.9% always "home", log loss 0.594 vs 0.684. Biggest weights: lore (+), opposing characters (-), our ready characters (+), could challenge for a kill (-) |
| `quest_home`, `quest_home_cap` (both AIs) | `ai.py` / `mcts.py` | quest moves nudged by log P(quest) - log P(usual choice), capped |

## Scorecard (56 Optimus vs Megatron games each, every deck pairing)

"Before" = round 2 defaults ([../human-style2/scorecard.md](../human-style2/scorecard.md)). "All on": Optimus
`ink_when` 4 (cap 4), `play_first`, `quest_home` 4; Megatron `human_prior` 4 (cap 2), `mull="human"`, `play_first`,
`quest_home` 4 ([c/scorecard.md](c/scorecard.md)).

| | People | Megatron before | Megatron all on | Optimus before | Optimus all on |
| --- | --- | --- | --- | --- | --- |
| Quests per turn | 0.64 | 1.06 | 0.87 | 1.05 | 0.92 |
| Ready characters: quested | 44% | 61% | 43% | 58% | 46% |
| Ready characters: stayed home | 35% | 10% | 29% | 13% | 27% |
| Ready characters at turn start | 1.41 | 1.75 | 2.03 | 1.82 | 2.02 |
| Challenge before the first play | 22% | 56% | 34% | 45% | 30% |
| Inked on own turn 5 / 6 / 7+ | 76 / 64 / 42% | 73 / 63 / 48% | 80 / 77 / 35% | 75 / 34 / 23% | 62 / 55 / 17% |
| Ink left when passing | 0.86 | 1.31 | 1.12 | 1.23 | 1.22 |

About 450 turns per AI column; differences under ~10 points are noise.

- **Quest or stay home works:** both AIs now quest with about the same share of their ready characters as people
  and keep 27-29% home (people 35%). Quests per turn are still higher than people's because the AIs have more ready
  characters (2.0 vs 1.4), the open item from round 2.
- **Play first:** challenge-before-play 45-56% → 30-34%. The rest are cases where the order changes the result or
  the search prefers the challenge by more than its margin.
- **Megatron's inking** with the human prior is back near people's (run with `play_first` only:
  [scorecard.md](scorecard.md), 80 / 68 / 42% on turns 5 / 6 / 7+; it was 94 / 86% on turns 5 / 6 in the earlier test).
- **Optimus still inks too little late, and the ink nudge is not why.** `ink_when` 2 and 4 moved its turn 6 rate
  from 34% to 41-55% and left 7+ at 17-23%. Logging 6 games: at 5+ ink, 11 of 40 Optimus turns had **no inkable
  card in hand**, and only 9 skipped an ink it could make. Optimus keeps its uninkable cards and inks the rest
  early, so late in the game it has nothing to ink. A fix would be in which card it inks earlier (keep an inkable
  card back), not in whether it inks.

## Strength

Paired, every deck pairing, everything on vs today's defaults:

| Test | Score |
| --- | --- |
| Optimus: `ink_when` 4 (cap 4), `play_first`, `quest_home` 4 | **52.0% ± 4.4** over 200 games (`h2h-opt-all-vs-opt.txt`) |
| Megatron: `human_prior` 4 (cap 2), `play_first`, `quest_home` 4 | **51.7% ± 5.6** over 240 games (`h2h-meg-all-vs-meg.txt`) |

No loss on either; both are within noise of 50%, so playing more like people costs nothing measurable here. Hayden then made these the defaults: Optimus `ink_when` 4 (cap 4), `play_first`, `quest_home` 4;
Megatron `human_prior` 4 (cap 2), `play_first`, `quest_home` 4. `mull="human"` stays opt-in (it was not part of
these strength runs).

## Commands

```
python tools/human_ink_when.py --data data/human-s14        # refit the ink table
python tools/quest_home.py --data data/human-s14            # refit quest or stay home
python tools/style_card.py --ais optimus-q4 megatron-q --games 56 --out results/human-style3/c
python h2h_all.py '{"ai":"optimus","kw":{"ink_when":4,"ink_when_cap":4,"play_first":true,"quest_home":4}}' optimus --games 200
python h2h_all.py '{"ai":"megatron","kw":{"human_prior":4,"human_cap":2,"play_first":true,"quest_home":4}}' megatron --games 240
```

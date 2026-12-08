# Fixes for the 2026-12-08 logic review (results/mvo-logic/REPORT.md)

## On by default

**Hard rules for both AIs** (`lorcana/hardrules.py`). These run before any search and override it
(Hayden: "We should never miss lethal or lethal defense").
1. **Lethal.** If questing with every character that can quest this turn reaches 20, the AI quests. The check
   runs on a copy of the game, so quest triggers and "can't quest" effects count.
2. **Lethal defense.** If the opponent can reach 20 next turn with what is already in play (their lore, plus the
   lore of all their characters, plus their locations), and the AI can't win first, it searches every
   sequence of challenges on game copies and plays the first challenge of the one that leaves the opponent
   lowest. The search covers several attackers on one defender, Bodyguard order, Evasive, Resist and challenge
   triggers.
   - Limits: the threat count can't see the opponent's hand (songs, actions, lore from abilities). It also only
     uses challenges, not removal cards from hand.
- Option: `hard=False` turns both rules off for either AI.
- Tests: `tests/test_hardrules.py` covers simple boards, a two-attacker kill, and the review positions g002 T18
  (lethal defense) and g036 T19 (lethal). Each AI is tested over 5 seeds.

**Megatron `end_guard`.** Megatron never ends its turn while a card can still be inked and its inkwell is
below `ink_cap` (6). Benchmark vs without: 55.0% ±7.9 over 120 paired games. That isn't significant, but the
review found Megatron passing whole turns without inking. Early skipped inks fell from 23 to 8 in the re-run.

## Built, measured, left off (options in `lorcana/mcts.py`)

All of these are Megatron vs Megatron with the hard rules on, 120 paired games, seed 1209000:

| Option | Score | Verdict |
|---|---|---|
| `dev_stop=True`: score plays as max(normal, "then end turn") | 47.5% ±6.8 | no gain |
| `dev_stop="only"`: score plays only as "then end turn" | 25.0% ±7.8 | much worse |
| `play_guard=True`: never end while a character is playable | 52.5% ±8.3 | inconclusive |
| `quest_risk=0.05`: penalty for questing into a free kill | 49.2% ±5.5 | no gain |
| `futile=True` (`sanity.futile_challenge`): drop chip challenges that only lose the attacker | 46.7% ±5.1 | no gain |

**Optimus with control decks** (`--only emerald-ruby-worlds`, Optimus vs Optimus, 120 games):

| Change | Score |
|---|---|
| `hwm=false, initiative=0` | 51.7% ±3.3 |
| `mtg=false` | 47.5% ±3.6 |

Neither helps, so the passivity is not fixed. Note that Optimus-vs-Optimus can hide a flaw both sides share.

## Re-run of the 72-game matchup test (`mvo-after/`, same seeds as the review, on main merged in after PRs 47 to 55)

| | Before | After |
|---|---|---|
| Missed on-board lethal | 13 | **0** |
| Missed lethal defense (by challenges, board lore only) | 2 | **0** |
| Megatron early skipped inks | 23 | 9 |
| Megatron whole turns passed | 5 | 6 |
| Result (Megatron–Optimus) | 42–30 | 34–38 |

The log detector flags two more endgames. Neither is a miss:
- **g015 T10:** Lilo Bundled Up ignores the first damage, so no challenge line could get under 20.
- **g021 T13:** Optimus got Megatron's board below 20, but Megatron still reached 20 through Elinor's end-of-turn
  ability. The rule can't see lore from abilities.

The benchmarks in the tables above were run before main was merged in.

Scripts: `run_meg.sh`, `run_opt.sh`. Re-run: `python tools/mvo_logic.py --out results/logic-fixes/mvo-after`.

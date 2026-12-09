# AI logic audit (2026-12-07)

Goal: find where the sim AI breaks the rules or plays clearly badly, fix it, and measure each fix.

## How it was checked

- `analysis/trace.py A B --games N`: turn-by-turn log (hand, ink, both boards, every action, unspent ink).
- `analysis/misplays.py --games N`: counts clear misplays over lookahead-vs-lookahead games in every pairing:
  missed lethal, suicide challenges, ending a turn with a castable character and spare ink, idle ready
  characters, paying ink for a song a character that then sat idle could have sung, inking the only castable play.
- `analysis/teacher.py --games N`: at sampled decisions, re-scores every option with a deeper search
  (6 samples, one extra turn) and lists where the AI's choice is clearly worse.
- Card text checked against printed cards: Malicious, To Wither a Flower, Prince Phillip, Circle of Life,
  Chernabog, Milo Thatch, Don Karnage, Tod, Dale, Clawhauser, Judy Lead Detective, Mickey Best in Town.
  Engine rules checked: challenges, Bodyguard, Ward, Evasive/Alert, shift, singing, drying, turn order.

## Findings (140 audited games, 700 re-scored decisions)

| Check | Result |
| --- | --- |
| Rules / card bugs | none found |
| Missed lethal (could quest to 20, didn't) | 0 |
| Ended turn with castable character and spare ink | 0.3% of turns |
| Paid ink for a song while an idle character could sing it | 0.3% of turns |
| Suicide challenge (attacker dies, target lives) | 1.7% of turns, most are set-ups for a second challenge |
| Circle deck inks its only early play while holding 7-9 cost cards | 0.5% of turns |
| Ready characters left idle | ~10% of turns, the deeper search mostly agrees (avoids being challenged) |
| Deeper search disagrees by a large margin | 44 of 701 decisions, mostly endgame turns decided on 2 samples |

## Fixes and head-to-head results (paired, vs the AI without the fix)

| Fix | Result |
| --- | --- |
| `ink_far`: cards you can't cast for several turns are inked before your next plays | 50.7% ±2.6 (400) |
| `endgame=6`: 6 samples per option once a player is near 20 lore | 50.5% ±0.7 (400) |
| `choice_v2`: discard the card you least want to keep (Phillip/Milo when Circle of Life is in hand); Circle of Life picks its target by simulation | 50.0% ±0.7 (400) |
| `bg_aware` (weight, off): Bodyguards enter exerted when safe; threat check respects them | 49.5% ±0.7 (400), not adopted |
| All adopted fixes together vs main (after PR 11/12) | 50.5% ±1.8 (800) |

`ink_far`, `choice_v2` and `endgame=6` are now defaults (each fixes a visibly wrong move and none hurts).
Switch off with `feat: ["no_ink_far", "no_choice_v2"]`, `endgame: 0`.

## Conclusion

The AI follows the rules and agrees with a deeper version of itself on almost every decision, so
self-play changes keep landing at 50%. What remains wrong is what both AIs share (e.g. holding characters
back instead of questing). Finding those needs real games: concrete moves from duels.ink where a human
can see the AI is wrong.

## Hard rules vs human play (2026-12-09)

An audit of hard-coded rules that stop the AIs playing like people, with all nine findings fixed. None of
these changes was measured head-to-head, at Hayden's request.

| Finding | Fix |
| --- | --- |
| `threatened` treated any lethal challenge as a threat, even an even trade, and ignored Bodyguards | Threat = free kill or trade up; exerted Bodyguards protect (`bg_aware` on by default; `w={"bg_aware": 0}` = old). The learned model keeps the old features (`old=True`) |
| Optimus never played a Bodyguard exerted | On by default through `bg_aware` |
| Sing Together offered one group (biggest characters first), only when no single singer existed | Up to 6 minimal groups, least lore exerted first, also alongside single singers (`engine._sing_together_groups`) |
| Ink card chosen by heuristic, never "no ink"; Megatron forced to ink below 6 | `ink_search` on by default, with a "no ink" candidate from 4 ink; Megatron `end_guard_ink=4` |
| Optimus always paid optional ink/discard costs and took every "may" effect | Tried on a copy of the game; ink counts as the best card it would stop us casting (`_may_choice`) |
| Lethal defense used only challenges and preferred overkill | Cheapest working plan, challenges plus removal actions/songs (`hardrules.lethal_defense`, `lethal_defense_challenge`) |
| `wasted_challenge` trial declined every "may" | Trial takes "may" effects |
| Reckless didn't have to challenge | The turn can't end while a Reckless character can challenge |
| 0-lore quests always pruned | Pruned only when the quest changes nothing but exerting the quester |

Tests: `tests/test_audit_fixes.py`.

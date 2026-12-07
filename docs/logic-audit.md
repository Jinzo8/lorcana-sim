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

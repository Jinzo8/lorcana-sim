# Emerald/Ruby fixes on the ladder (2026-12-10)

A side ladder for the two Emerald/Ruby lists, which are out of the main ladder (`../ladder`, `exclude_decks`).
Same decks, seeds and block numbering as the main ladder, but only the 21 pairings (of 66) that hold
`emerald-ruby-portugal` or `emerald-ruby-sky`, against cody, matt and mooo (pinned as in the main ladder).

- `base-*`: main at 996791c, before the fixes.
- `flow-*`: a local build of main + PR 187 + PR 188, plain bot names: the card-flow fix (PR 188) only.
- `erl-*`: the same build with the `-erl` name: card flow plus the combo plan (PR 187).

Win rate piloting the two Emerald/Ruby lists (144 games per entry, 72 per list), same games for all three:

| pilot | base | card flow | card flow + combo plan | paired gain of the last column (portugal / sky) |
|---|---|---|---|---|
| mooo | 19.4% | 25.0% | 40.3% | +16.7 ± 9.0 / +25.0 ± 17.7 |
| matt | 31.3% | 25.0% | 42.4% | +9.7 ± 17.4 / +12.5 ± 21.1 |
| cody | 29.9% | 27.1% | 32.7% | +0.0 ± 18.9 / +5.6 ± 13.9 |
| mooo+search | 36.8% | 40.3% | 47.2% | +12.5 ± 21.7 / +8.3 ± 11.6 |

Only mooo's gain is outside its 95% range. The card-flow fix alone is inside it everywhere.

Reproduce a row: `ladder compare erl-mooo base-mooo --by-deck --dir ../results/ladder-er` (the "piloting
emerald-ruby-*" lines). Only those lines are clean: in the other games of these blocks the opponent pilots
Emerald/Ruby, and in the fixed build it has the card-flow fix too. For the same reason this folder has no
rating table.

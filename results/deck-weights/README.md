# Per-deck AI tuning: `race` weight for all 8 decks (2026-12-09)

Only Circle of Life had its own AI setting (`match.py` DECK_KW, `race` 5.5, chosen when the default was 4.0;
the default is now 6.0). To treat every deck the same, `tools/deck_weights.py` tuned `race` for every deck:
the deck's AI with a candidate value plays every other deck (default AI) on the same seeds as every other
candidate, both play orders, and a value replaces the default only if its paired gain clears 2 standard errors.

## Screen: greedy AI, 28,000 games (`greedy.jsonl`)

100 games per opponent per value, 700 paired games per deck and value. Paired gain over race 6.0, points:

| Deck | 4.0 | 5.0 | 7.0 | 8.0 |
| --- | --- | --- | --- | --- |
| porfiry | +0.1 ± 0.7 | -0.6 ± 0.5 | +0.9 ± 0.6 | -0.1 ± 0.8 |
| porfiry-v1 | +0.3 ± 0.8 | +0.4 ± 0.6 | +0.7 ± 0.6 | +0.6 ± 0.8 |
| amber-steel-worlds | -0.3 ± 0.5 | +0.0 ± 0.4 | -0.1 ± 0.2 | -1.1 ± 0.5 |
| circle-of-life-worlds | +0.1 ± 0.6 | +0.1 ± 0.5 | +0.0 ± 0.2 | -0.4 ± 0.4 |
| detectives-worlds | -1.1 ± 0.8 | -0.7 ± 0.6 | -0.4 ± 0.3 | -1.7 ± 0.6 |
| princess-aggro-worlds | +0.6 ± 0.6 | +0.1 ± 0.4 | -0.7 ± 0.4 | -1.6 ± 0.6 |
| emerald-ruby-worlds | -0.6 ± 0.4 | -0.7 ± 0.4 | +0.1 ± 0.3 | +0.1 ± 0.3 |
| emerald-amethyst-red | +0.0 ± 0.8 | +0.0 ± 0.6 | -0.9 ± 0.5 | -1.3 ± 0.7 |

No value beats the default for any deck; every gain is under 1 point. Moving `race` far from 6.0 (8.0) costs
Detectives, Princess and Emerald/Amethyst/Red 1-2 points.

## Check: Optimus (lookahead, match.py settings), Circle of Life 5.5 vs 6.0 (`lookahead.jsonl`)

56 paired games against the other 7 decks: 55 of 56 games were move-for-move the same (same winner and same
number of turns). Circle of Life's old setting changed almost nothing.

## Result

Every deck uses the default AI: `match.py` DECK_KW and `skills.py` OPP_KW are now empty. The card-specific
combo logic in `lorcana/ai.py` (Circle of Life, Leviathan, set 14 combos) is unchanged: it belongs to cards,
not decks, and any deck that plays those cards gets it.

Rerun: `python tools/deck_weights.py --ai greedy --grid 4.0,5.0,6.0,7.0,8.0 --games 100 --out results/deck-weights/greedy.jsonl`,
then `--report`.

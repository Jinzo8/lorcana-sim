# Actions, songs and combo pieces: valuation and inking (2026-12-09)

Hayden: "The AI doesn't value actions and songs appropriately" and "The AI inks combo pieces too often", and inking a
combo piece is sometimes right, so it has to be a decision made from the value net and other factors, not a rule.

## What was wrong

1. **Every non-character looked like the cheapest card in hand.** When choosing what to ink (and what to discard to
   Tod / Strike a Good Match), `keep_values` started from `char_value_static`, which gives characters
   1.6 x lore + 0.35 x (strength + willpower) + 0.2 x cost (about 1.6 + 1.0 x cost in our decks) but every action,
   song and item 1.0 + 0.3 x cost. A 3-cost Malicious, Mean, and Scary was worth 1.9, a 3-cost Tod 3.25, a 5-cost
   character 6.5 and a 5-cost removal action 2.5.
2. **Combo pieces had no context.** Nothing in the default AI knew that Circle of Life is worth keeping while a
   Phillip or Milo is around, or that the second copy is fine to ink. (Only the Leviathan plan had its own bonus.)
3. **Sing Together songs were priced as hard-cast cards.** `ink_far` cut 0.8 per turn of ink missing, so an 8-cost
   Circle of Life looked like a card you can't use for 4 turns, though the board sings it.
4. **Sing Together picked the biggest characters.** `singer_options` offered one group, built from the highest-cost
   characters, so Circle of Life was sung with your best questers (results/combo-test flaw 1, still open).

## What changed (all default on; `{"kw": {"feat": ["no_ink_v2"]}}` is the old AI)

- `ink_card_value`: actions, songs, items and locations are valued like an average character of the same cost
  (`act_a` 1.6 + `act_b` 1.0 x cost) when choosing what to ink or discard.
- `combo_keep_bonus` (soft, never a ban): `KEY_CARDS` weights plus `COMBO_PARTNERS`. Full bonus while a partner is in
  hand or in play, half while partners are only in the deck, and split across copies (2 copies: a third each), so a
  spare copy is still good ink. If every other card is worth keeping more, the piece is inked.
- Value net term (`w["ink_vnet"]` 1.0): for each ink candidate, 10 x the drop in the human-trained value net's logit
  (`results/baseline/value.json`) when the card moves from hand to inkwell. Real decisions only, not inside rollouts.
- Sing Together songs are exempt from the `ink_far` penalty.
- Discards (Tod, Strike a Good Match, ...) use the same values, except in the Leviathan deck, whose plan wants
  actions in the discard.
- Engine: Sing Together singer groups. This branch first offered up to 3 minimal groups ranked by lore given up; main
  fixed the same flaw independently (`Game._sing_together_groups`, up to 6 groups), and the merge keeps main's version.
  The runs below used this branch's version.

## Card fates, same 144 self-play deals (6 decks), `tools/card_fate.py`

Old AI (`before2.txt`, run from main) vs new AI (`after-v2.txt`). Inked / cast / discarded copies:

| Deck | Card | Inked | Cast | Discarded |
| --- | --- | --- | --- | --- |
| Circle of Life | Circle of Life | 35 → 13 | 25 → 40 | 12 → 13 |
| Circle of Life | Prince Phillip | 37 → 46 | 12 → 10 | 13 → 16 |
| Circle of Life | Strike a Good Match | 35 → 29 | 25 → 36 | 14 → 16 |
| Amber/Steel | Strength of a Raging Fire | 9 → 2 | 11 → 17 | 1 → 1 |
| Emerald/Amethyst RED | Malicious, Mean, and Scary | 17 → 11 | 52 → 55 | 6 → 6 |
| Emerald/Amethyst RED | Junior Woodchuck Guidebook | 41 → 29 | 29 → 41 | 5 → 8 |
| Emerald/Amethyst RED | Retro Evolution Device | 34 → 32 | 23 → 27 | 10 → 9 |
| Emerald/Ruby | Retro Evolution Device | 58 → 50 | 24 → 30 | 11 → 10 |
| Emerald/Ruby | Prince Phillip | 24 → 13 | 12 → 12 | 1 → 3 |
| Detectives | Besties, Assemble! | 25 → 23 | 6 → 10 | 0 → 0 |

Phillip in Circle of Life is inked a bit more now: with Circle of Life kept, Phillip is the one that goes (it comes
back from the discard for free), which is also what real players do (human ink preference +0.21, above average).

## Strength (paired head-to-head, every deck pairing, `h2h_all.py`)

| Test | Score |
| --- | --- |
| Ink values + combo bonus + value net, vs the old AI | 54.2% ± 4.6 over 144 games (SPRT [-3, 0]: no loss, accepted) |
| Full set (also discards, Sing Together pricing), vs the old AI | 49.7% ± 2.6 over 576 games (SPRT [-3, 0] undecided at the cap; the interval rules out a loss bigger than 3 points) |

The Sing Together engine change applies to both sides in these tests (it is a rules-level move list), so it is not
inside either number. Files: `h2h-v1.*`, `h2h-v2.*`, `before*.json`, `after-*.json`.

## Not changed

- The `human_ink` term (weight 8) still dominates the ink choice for cards with duels.ink data; these fixes matter
  most for cards with little or no human data and for the combo context, which a per-card preference can't see.
- Casting decisions for actions were checked with the new "held while castable" count: characters are almost never
  held castable, songs are (MMS 22-24 times in Emerald/Amethyst), mostly waiting for targets. Left for a later pass.

**Reading the numbers.** The full set plays at the same strength as the old AI (49.7% ± 2.6; the first 144-game
screen of the ink part alone, 54.2% ± 4.6, was within noise of that). So this is a behaviour fix, not a strength
gain: the AI now keeps and casts its actions, songs and combo pieces the way the decks intend, at no cost in wins.

# Megatron vs Optimus review, 32 logged games (2026-12-09): five logic fixes

Games: `python tools/mvo_audit_sim.py DECK_A DECK_B 16 OUT` (every real-game action checked by `tools/rules_audit.py`),
Amber/Steel vs Circle of Life and Detectives vs Emerald/Amethyst RED, blocks of 4 per seed (each AI plays each deck,
both play orders). `before-*` = main @ 82189f9, `after-*` = with the fixes. Both runs: no crashes, no rules violations.
Every logged cost, lore and combat damage that differs from the printed card was traced to a card effect.

| Run | Optimus wins | Time (4 cores) |
| --- | --- | --- |
| Before | 20 / 32 | 658 s |
| After | 20 / 32 | 545 s |

## Fixes

1. **Challenge before the sweeper it sets up** (`lorcana/sanity.challenge_first`, both AIs). Before: Megatron cast To
   Wither a Flower (2 damage to each *damaged* opposing character), then challenged the undamaged Dale with Meilin Lee:
   Meilin died, Dale lived (before-as-col game 1, T8). Now, when an action would banish more (by cost, then lore) after
   one of the legal challenges, the challenge is made first and the action stays available. Before: 6 challenges after
   a Wither in the same turn; after: 2, both correct (Lilo - Bundled Up's shield only stops damage on its first hit, and
   Wither skips her when she has no damage). Off: Megatron `order=False`, Optimus `feat: ["no_order"]`.
2. **Optimus follows through on Support-for-removal** (`ai.py` `_support_for_removal` / `_follow_support_plan`). Support
   went on an opposing character so Judy Always Vigilant could banish it, then the search played other cards (before
   det-red game 15, T8). The line found when choosing the target is now kept and played out while the target is
   still in play. Same game after the fix: Pluto, shift Judy Always Vigilant onto Judy On the Case, Aladdin banished.
3. **Retro Evolution Device: the player chooses** which character to banish (`dino_banish`) and which to play
   (`dino_play`) (`lorcana/custom.py`). The effect used to fix both itself. Optimus keeps the old rule (biggest
   upgrade for the least lost); Megatron now searches it. Same-cost and cheaper characters stay legal, as the card
   says ("up to 2 more"); the code comment that called them upgrades was wrong.
4. **Megatron's Chernabog default** (`mcts.default_options`, `shuffle_away`): shuffle away the costliest opposing
   character only if it costs more than the best character in that player's discard (they replay one for free).
   Before: it shuffled a 1-cost Mickey and handed back a Lilo - Bundled Up banished that turn (before-as-col game 11, T11).
5. **Taran - Magically Armed's WEAKEN THE CAULDRON** now asks (`cauldron`): up to 2 cards, both from one chosen
   player's discard. Both AIs default to the opponent's costliest characters, as before.

Tests: `tests/test_mvo_fixes.py`. Not measured head to head yet (the fixes target specific situations; 32 games
can't show a strength change).

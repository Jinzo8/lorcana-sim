# Nuances both AIs miss (Amber/Steel vs Detectives), 2026-12-08

Sources: the 3,000 logged games in `results/mega-vs-opt-3000/` (log mining), 48 extra games with every effect
choice recorded, the AI code (`lorcana/ai.py` Optimus, `lorcana/mcts.py` Megatron), and head-to-head tests.
Seat counts below are summed over all 3,000 games (each AI piloted each deck 1,500 times).

## 1. The matchup itself

| Nuance | Evidence | Who misses it |
| --- | --- | --- |
| **Mike Wazowski is card draw for both players.** Detectives is 58 of 60 characters, so almost every Mike trigger hands the Detectives player a card. A/S wins on tempo and Detectives on card quality, so the card is worth more to Detectives. | Megatron's Mike: opponent took 3,819 cards, Megatron 2,468. Optimus's Mike: 2,925 vs 2,815. | Megatron's playout score has no hand term at all. Optimus counts hand cards at 0.8 each for both sides, so Mike reads as a free +1 lore. |
| **Mickey Mouse - Best in Town gives both players an ink drop every turn** (Adventurous: must quest, can't challenge; drops last until spent). A/S tops out at 5 cost; Detectives has Lead Detective (6), Gaston, Fangmeyer (5). Ramp helps the deck with the expensive cards. | A/S quested Mickey about 2 times a game (6,139 total), so Detectives gets about 2 free ink a game. | Optimus values drops at 0.4 for each side, so they cancel. Megatron ignores ink completely. |
| **Dale - Ready for His Shot turns A/S's 0-strength walls into killers.** With Dale, characters deal their willpower in challenges, attacking and defending: Thomas and Mike (0/4) hit for 4, and Mickey - Amber Champion's +2 willpower becomes +2 damage. | Engine is correct (`challenge_damage`). | Megatron's playouts judged challenges by strength, so they couldn't see Dale (fix 2 below). Optimus's character value uses printed strength. Mickey - Expedition Leader's -2 strength does nothing against an A/S board with Dale, but both AIs still use it on those characters. |
| **Lilo - Bundled Up**: on the opponent's turn the first damage is ignored, so pop it with a cheap character, then kill it with a second one. | Detectives popped the shield 663 times. Optimus followed up with the kill 97% of the time (205 of 211), Megatron 75% (339 of 452). | Optimus's `threatened()` says Lilo can never be killed, even when two attackers are ready. |
| **Gaston / Judy Always Vigilant need a 5+ strength target, and A/S barely has one** (Chief Powhatan 5/5; Dale works off willpower, so A/S strength stays low). Support can pump an *opposing* character to 5 to make it a target. | 58% of these plays found no target (858 of 1,473). | Both AIs mostly play them as bodies. |
| **Elisa Maza and Mowgli whiff against A/S** (4 actions in 60 cards). Against A/S they are just bodies, and good ink. | 98% whiff (864 of 880). | Neither AI takes the opposing list into account when choosing what to ink. |
| **Priscilla - Efficient Clerk enters exerted**, so A/S (especially with Dale) can kill her straight away. | Played-at-least-once win rate for Detectives: lowest card for both AIs (14% Megatron, 18% Optimus). | Both play her on curve without checking whether she'll survive. |
| **Who's the beatdown.** A/S is the beatdown in this matchup. On the draw, Detectives has to deny lore (challenge the questers), not race. | Detectives wins 36% on the play and 13% on the draw. | Both AIs race with Detectives anyway. |

## 2. Megatron (MCTS) specific

1. **Choices inside effects were coin flips (fixed, default now).** Its playouts made every effect choice at
   random, and it picked whichever option had the best average, even with 1 or 2 samples. Over 48 recorded games:
   it turned down its own revealed character from Mike 30% of the time (Optimus 0%), skipped Judy Day Camp's
   free ink 31% (Optimus 0%), gave Support to an *opposing* character 53% of the time, and healed opposing characters.
   Fix: "may" effects default to yes, helpful effects (support, heal, buff) aim at its own characters and harmful
   ones (damage, debuff, banish, bounce) at opposing characters. Playouts follow these defaults 75% of the time,
   and search only overrules a default with 6+ samples and a 3-point edge. Bodyguard, entering exerted and paid
   costs stay with search. Still rules-only: no card text is read.
   **Result: 54.4% ± 3.2 vs the old Megatron (480 paired games, both decks, both seats).** Old behaviour: `choices: "raw"`.
2. **Playout challenge math ignored Dale** (`challenge_factor` used strength). Option `smart: "dmg"` uses the
   engine's challenge damage instead. Head-to-head: 48.3% ± 4.6 (240 games), no gain, so it stays off.
   Playouts are random enough that this arithmetic barely moves the result; the real cost of Dale is in the
   decisions above the playouts.
3. **The score ignores hand and ink.** Cards drawn, ramp (Judy Day Camp, Belle, Priscilla) and Mike's gift
   to the opponent count only if a random playout happens to use them within 4 turns. Next test: small hand and
   ink terms in `score()`.
4. **Wasted challenges**: 392 suicide challenges vs Optimus's 72, and 368 challenges that dealt 0 damage
   (mostly Mike, Thomas, Pluto, Priscilla) vs 97.
5. **Heavier mulligans on A/S** (3.3 cards vs 2.8; 5+ cards in 18.5% of games vs 10%) and more skipped inks on
   A/S (1.16 of turns 1 to 6 vs 0.60).

## 3. Optimus (look-ahead) specific

1. **Printed strength in character value** (`c_str * d.strength`): blind to Dale and Support.
2. **Lilo - Bundled Up is never "threatened"**, even when two attackers are ready, and the `shield` weight is 0.
3. **0-damage challenges** with Mike or Thomas (51 times, mostly into Priscilla or Pluto). They exert a character that
   could have quested (Mike's quest is +1 lore and a reveal).
4. **Hand and ink are valued the same for both decks**, so Mike's card and Mickey's ink drops always cancel out,
   though they help Detectives more.

## Fixes to try next (in order)

1. Megatron: hand and ink terms in the playout score.
2. Optimus: count the opponent's gain from Mike and Mickey drops by the receiving deck's curve (or test simply
   raising `hand`/`ink_drop` for the opponent's side).
3. Optimus: Lilo shield in `threatened()` (killable when two attackers can reach her), and use
   `challenge_damage` instead of printed strength in character value.
4. Both: matchup-aware inking (ink dead cards like Elisa and Mowgli against A/S first).
5. Both: Priscilla timing (don't play her into a board that kills her for free).

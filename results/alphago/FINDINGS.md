# AlphaGo leaf mixing for Optimus (2026-12-09): built, tested, off by default

**Idea.** AlphaGo judged each leaf as (1 - λ) × value net + λ × result of a fast rollout from that leaf, and the
mix beat either part alone. Optimus judges each candidate move after ~1.5 turns (rest of our turn + the
opponent's reply) with its hand-written evaluation only. `LookaheadPolicy(roll_mix=λ)` adds AlphaGo's mix at
that leaf, in chance-to-win space: `(1 - λ) · win_prob(evaluate) + λ · z`, converted back to evaluation units.

| z (the longer rollout) | Option | Cost per decision | vs current Optimus (paired, every pairing) |
| --- | --- | --- | --- |
| 4 Megatron rules-only playouts, 3 more turns, scored by the lore race (lore, board lore, cards in hand) | `{"roll_mix":0.5,"roll_n":4}` | ~1.0x | **46.9% ± 3.5**, 288 games, SPRT rejected (LLR -4.39) |
| Optimus's own greedy play for 2 more turns, scored by its own evaluation (TD(λ)-style mix of two depths) | `{"roll_mix":0.5,"roll_pol":"greedy","roll_turns":2}` | ~2.7x | **48.3% ± 3.4**, 288 games, SPRT rejected (LLR -3.22) |

**What this says.**
- Seeing further does not help Optimus right now. Random playouts are worse than useless: they pull its judgment
  toward a crude lore race (Megatron's view). Even its own greedy continuation, judged by its own score, adds only
  noise: two extra greedy turns drift away from what either player would really do.
- This matches earlier results (`extra_turns`, `desperate` 50%, a deeper teacher agreeing on almost every decision,
  `docs/logic-audit.md`): the limit is the quality of the leaf value, not the horizon.
- So the lever is the value function (Hayden is building a value net). AlphaGo's mix only paid off because its
  value net and its rollouts were each good. Once a value net plays at least as well as `evaluate`, retest with
  the net as the leaf value and `roll_mix` 0.25 to 0.5 over a greedy (or human-policy) continuation.

Files: `h2h-mix05-n4.jsonl`, `h2h-greedymix05-t2.jsonl` (one line per game), `*-sprt.txt` (full reports).

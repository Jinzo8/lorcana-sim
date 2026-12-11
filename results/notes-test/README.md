# Deck notes: keep them (2026-12-11)

Deck notes (rust/data/deck_notes.json) exist for two decks only, Circle of Life and Emerald/Ruby, so the leave-one-out
NO-NOTES result in ../feature-ablation (57%) was noise: on the other decks the two bots were identical. Here the full
MOOO-F2 bot with notes (NOTES) and with `-notes` (NONOTES) each play the full bot on the other 7 test decks, 8 Bo3
rounds (seed 880000), plus their head-to-head mirror.

| deck | with notes vs opponents | without notes vs opponents | head to head (notes) |
|---|---|---|---|
| Circle of Life | 60/144 = 41.7% ± 8.1 | 62/145 = 42.8% ± 8.1 | 7-13 |
| Emerald/Ruby | **48/160 = 30.0% ± 7.1** | 21/145 = 14.5% ± 5.7 | **16-4** |

- Emerald/Ruby notes (Leviathan ink plan, keep combo pieces) roughly double the deck's win rate: keep.
- Circle of Life notes: no measurable effect (-1 point; the 7-13 mirror is within noise for 20 games).

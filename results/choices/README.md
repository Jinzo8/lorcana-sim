# AI-made card choices + no peeking at draws: head-to-head (2026-12-09)

New AI (this PR) vs the same AI with `feat: ["fixed_choices", "peek_draws"]` (the old behaviour), lookahead
defaults, `batch.py --seed 901`, 32 games per pairing and seat order, the same deals with the AIs swapped.
Pairings use the decks that hold the affected cards (Detectives: Belle - Snowfield Strategist; Emerald/Ruby:
Hercules - Young Rescuer; Emerald/Amethyst/Red: Hades - Looking for a Deal, Aladdin & Genie).

| | New AI wins |
| --- | --- |
| all 192 games | 98 (51.0% ± 7.1) |

No measurable change in strength, as expected: the change removes information a real player doesn't have and
lets the AI make choices the old rules made for it, rather than adding skill.

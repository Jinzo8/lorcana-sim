# MOOO + the six fundamentals: tuning (2026-12-09)

The six principles from the fundamentals study (Study 1: Amethyst/Steel vs Princess Aggro, ZACH vs ZACH, 200 games)
as move nudges on top of MOOO's human move model: `lorcana/fundamentals.py`, HumanPolicy's `fund` option. Each
principle scores a move in lore-equivalents and the sum, times the weight, is added to log P_human.

| # | Principle | Nudge |
| --- | --- | --- |
| 1 | Initiative: tempo is a resource | pass with ink and a play up: -0.5 - 0.25 x ink (max 4); play a character +0.25 |
| 2 | Lore race is about rate (clocks) | clock = turns to 20 at board lore rate; quest +0.3 x lore x race lead, kill +0.3 x lore x race deficit (lead capped at 2 turns) |
| 3 | Value threats by lore x turns alive | a character is worth lore x turns it survives (3 if safe, 1 if the opponent can cleanly banish it) + 1 for the card |
| 4 | Challenges are exchanges | challenge = 0.5 x (their character's worth if banished, 0.15 x lore for chip damage - our attacker's worth if it dies, half if it is left exposed - the quest it gives up) |
| 5 | Earn the right to quest | a kill that clears the only threat to our ready questers +0.5 x their lore (the quest penalty is off, see below) |
| 6 | Defending deck flips to scoring | quest a safe character +0.5 x lore once our board rate matches theirs and we are not behind in the race (or are behind on lore) |

## Head to head vs the previous MOOO (h2h_all.py, 1,000 games, every deck pairing, both sides played by both)

| Variant | Score vs old MOOO |
| --- | --- |
| all six, weight 1 (first version, quest penalty for any threatened character) | 47.4% +- 1.7 |
| only 1 | 49.7% +- 0.8 |
| only 2 | 49.9% +- 1.3 |
| only 3 + 4 | 49.7% +- 0.8 |
| only 5 (first version) | 47.5% +- 1.7 |
| only 6 | 49.8% +- 0.8 |
| 5 softened (clean kills only, half the lost lore) | 48.8% +- 1.5 |
| all six, softened 5, weight 1 | 48.6% +- 1.4 |
| all six, softened 5, weight 2 | 48.0% +- 1.7 |
| 1, 2, 3, 4, 6, weight 2 | 51.1% +- 1.6 |
| all six, 5 = penalty only when our clock is slower + bonus for clearing threats, weight 2 | 50.9% +- 1.6 |
| only that 5, weight 2 | 49.1% +- 0.6 |
| **all six, 5 = clearing threats only (no quest penalty), weight 2: kept** | **51.3% +- 1.6** |
| same, weight 3 | 49.2% +- 1.8 |
| same, weight 5 | 47.0% +- 2.0 |
| same, weight 10 | 44.7% +- 2.0 |
| same, weight 25 | 42.9% +- 2.2 |

What it says: a penalty on questing a character the opponent could banish costs MOOO 1-2.5 points every way it was
written. Skipping the quest gives up lore now for a character the opponent can usually still pressure, which
matches the study's own caveat that early questing is mostly a sign of winning, not a cause. Principle 5 is kept
in its positive form (clear the threat, then quest). Alone, each nudge changes few moves (+-0.8 intervals: most
games play out identically); together at weight 2 they are a small, not yet significant, gain.

Heavier weights (asked for after the first league) lose steadily: past weight 2 the nudges overrule the human
model in spots where its move was better. League at weight 10: fundamentals-league-504-heavy.md.

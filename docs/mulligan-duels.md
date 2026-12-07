# Mulligan: what real players do on duels.ink (2026-12-07)

## Where the data comes from
Each archetype page on [duels.ink/stats](https://duels.ink/stats/core-bo1) has an
"Opening > Mulligan & tempo" panel (Core Set 14 BO1, about 1.2M games): the 5 most kept and 5 most
mulliganed cards (keep rate, win rate, and the win-rate swing between keeping and shipping the card), the 5
cards with the biggest swing either way, and how often players keep the 2nd copy. About 15 cards per
archetype. These were read by hand from the pages into `lorcana/duels_mulligan.json`.
The full per-card table is only in duels.ink's API, which its robots.txt disallows (it also blocks
Claude's crawlers), so it was not used. For the full table: ask duels.ink, or mine our own overlay logs.

Archetypes covered: Detectives (porfiry, porfiry-v1, detectives-worlds), Rockstar Aggro (amber-steel-worlds),
Circle of Life, Lilo & Stitch Songs, Princess Aggro, Retro Device, Ruby R.E.D. (Emerald/Ruby Leviathan).
Decks not in `deck_map` are matched to the archetype whose listed cards overlap their decklist most.

Baseline: going first wins 56.9% on duels.ink.

## How far the old mulligan was from players (Circle of Life, 1,500 random openers)
| Card | Players keep | Optimus (learned model) keeps |
| --- | --- | --- |
| Milo Thatch (7) | 12% | 58% |
| Circle of Life (8) | 12% | 56% |
| Don Karnage - Debonair Pirate | 16% | 99% |
| Angel - Siren Singer | 73% | 9% |
| Ursula - Vanessa | 78% | 50% |

## What changed
- Optimus: `mull="duels"` (now the default). The learned hand model's score for each way to bottom cards
  gets `mull_lam` (0.01) x the players' keep log-odds of the cards it keeps (2nd copies use the 2-copy
  rate, plus a small nudge from the win-rate swing). Decks with no learned model (e.g. detectives-worlds)
  use the checklist, overridden by players' keep rates where known. `mull="model"` is the old behaviour.
- Megatron: its own reader of the same file in `lorcana/mcts.py` (no code shared with Optimus). It adds a
  "bottom what players bottom" candidate and a `mull_prior` (0.03) x keep log-odds bonus to each
  candidate's playout score. `mull_prior=0` is the old behaviour. This is the only place Megatron looks at
  card names.

## Results (paired h2h_all, 5-deck pool)
| Test | Score | Games |
| --- | --- | --- |
| Optimus duels (lam 0.03) vs Optimus model | 48.2% +/- 4.0 | 400 |
| Optimus duels (lam 0.01) vs Optimus model | 51.5% +/- 3.6 | 400 |
| Megatron prior vs Megatron no prior | 52.6% +/- 11.8 | 76 |
| Optimus duels (0.01) vs Megatron | 65.8% +/- 9.3 | 76 |
| Optimus model vs Megatron (same seeds) | 59.2% +/- 11.4 | 76 |

Read: neutral in self-play; against Megatron the prior version scored 6.6 points better on the same seeds
(mostly detectives-worlds, which has no learned model: 57% vs 29%), but 76 games can't confirm it.
Logs: `results/mulligan-duels/`.

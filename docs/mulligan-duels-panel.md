# Mulligan: duels.ink archetype panel, and blending it into Optimus's learned model (2026-12-07)

Complements `lorcana/duels_mulligan.py` / `data/duels_openers.json` (PR 23), which has full per-card data
for 4 decks. This adds:

## The public panel (`lorcana/data/duels_panel.json`)
Each archetype page on [duels.ink/stats](https://duels.ink/stats/core-bo1) shows an "Opening > Mulligan &
tempo" panel: the 5 most kept and 5 most mulliganed cards (keep rate, win rate, keep-vs-bottom swing), the
5 biggest swings each way, and how often players keep the 2nd copy. About 15 cards per archetype, read by
hand from the pages, for all 7 archetypes in the pool: Detectives, Rockstar Aggro, Circle of Life,
Lilo & Stitch Songs, Princess Aggro, Retro Device, Ruby R.E.D. (Emerald/Ruby Leviathan).
duels.ink's robots.txt disallows `/api/` (and Claude's crawlers), so this used only what the pages show.

Uses:
- `duels_mulligan.panel_bottom`: Optimus's and Megatron's `duels` mulligan use it for decks with no full
  data (princess-aggro-worlds, emerald-ruby-worlds, emerald-amethyst-red), instead of falling back to the
  learned model (Optimus) or playouts (Megatron).
- Optimus `mull="blend"`: the learned hand model (`lorcana/mulligan.py`) scores every way to bottom cards;
  blend adds `mull_lam` (0.01) x players' keep log-odds of the kept cards. Off by default.

## How far the learned model was from players (Circle of Life, 1,500 random openers)
| Card | Players keep | Learned model keeps |
| --- | --- | --- |
| Milo Thatch (7) | 12% | 58% |
| Circle of Life (8) | 12% | 56% |
| Don Karnage - Debonair Pirate | 16% | 99% |
| Angel - Siren Singer | 73% | 9% |
| Ursula - Vanessa | 78% | 50% |

## Results (paired h2h_all)
| Test | Score | Games | Pool |
| --- | --- | --- | --- |
| blend (lam 0.03) vs learned model | 48.2% +/- 4.0 | 400 | 5 decks |
| blend (lam 0.01) vs learned model | 51.5% +/- 3.6 | 400 | 5 decks |
| blend (0.01) vs Megatron; learned model vs Megatron, same seeds | 65.8% +/- 9.3; 59.2% +/- 11.4 | 76 each | 5 decks |
| blend (0.01) vs main's `duels` default | 53.5% +/- 4.4 | 200 | 8 decks |

For comparison, PR 23 measured `duels` vs the learned model at 43.5% +/- 7.4. None of these is a clear
win; blend is at least as good as both. Logs: `results/mulligan-duels/`.

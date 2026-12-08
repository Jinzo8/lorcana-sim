# How much stronger are the 2026-12-08 Optimus and Megatron? (compiled)

"New" = main at 4546fa7 (PRs 38, 42, 39). "Old" = the same AI with those changes switched off by their flags,
so both sides play under the same rules engine (the Rush fix applies to both). All runs use `h2h_all.py`:
games in blocks of 4 with the same shuffles, each AI playing each deck on the play and on the draw, deck
pairings cycling through all 8 decks. Intervals are 95%, paired by block.

## Bottom line

- **Megatron: about 4 to 6 points stronger.** Every full new-vs-old test lands above 50%: 54.5% over 400 games
  and 56.0% over a fresh 100. Against Optimus it went from 42.5% to 46.7% on the same seeds.
- **Optimus: no measurable change.** Its new rules (no 0-lore quests, no challenges that lose a character for
  nothing, lethal defense) almost never alter a game's result: 51.0%, 50.0% and 50.0% across three tests.
  They are safe to keep, as they remove clearly bad moves without costing anything.

## New vs old, whole update

| Test | Games | New AI score | 95% | Source |
|---|---|---|---|---|
| New Megatron vs old Megatron (this run, seed 912000) | 100 | **56.0%** | ±7.6 | `megatron-100.txt` |
| New Megatron vs old Megatron (earlier run) | 400 | **54.5%** | ±3.6 | `../megatron-fix/all-vs-old-400.txt` |
| New Optimus vs old Optimus (this run, seed 912000) | 100 | 51.0% | ±2.0 | `optimus-100.txt` |

In the 100-game runs, 24 of 25 Optimus blocks were exact splits; Megatron's new version won 7 blocks and the
old one 3.

## Megatron, piece by piece

| Change | Games | Score with it | 95% | Source |
|---|---|---|---|---|
| Cards in hand count in the score (hand_w) | 240 | 53.8% | ±5.3 | `../megatron-fix/hand-vs-old-240.txt` |
| Sensible effect choices (vs coin-flip choices) | 240 | 52.5% | ±4.5 | `../experiments/megatron-sane-choices-vs-raw-240.txt` |
| Same, second seed set | 240 | 56.2% | ±4.5 | `../experiments/megatron-sane-choices-vs-raw-240-b.txt` |
| Skip challenges that lose the attacker for nothing | 240 | 50.0% | ±2.9 | `../megatron-fix/megatron-sanity-240.txt` |
| Dale-aware playout math (stays off) | 240 | 48.3% | ±4.6 | `../experiments/megatron-dale-aware-playouts-240.txt` |

## Optimus, piece by piece

| Change | Games | Score with it | 95% | Source |
|---|---|---|---|---|
| Sanity filter (0-lore quests, wasted challenges) | 240 | 50.0% | ±0.0 | `../megatron-fix/optimus-sanity-240.txt` |
| Lethal defense | 200 | 50.0% | ±1.4 | `../loop/post-merge-h2h-lethal-defense.txt` |

## Against each other

| Test | Games | Megatron score | 95% | Source |
|---|---|---|---|---|
| Old Megatron vs Optimus | 240 | 42.5% | ±5.1 | `../megatron-fix/old-vs-optimus-240.txt` |
| New Megatron vs Optimus (same seeds) | 240 | 46.7% | ±6.0 | `../megatron-fix/new-vs-optimus-240.txt` |

Optimus is still the stronger AI, but the gap closed from about 15 points to about 7.

## Old configs

- Old Optimus: `{"ai":"optimus","kw":{"lethal_defense":false,"feat":["no_sanity"]}}`
- Old Megatron: `{"ai":"megatron","kw":{"ink_cap":null,"quest_lore":false,"hand_w":0,"zero_quest":true,"skip_waste":false,"choices":"raw"}}`

Re-run the two 100-game tests with `results/new-vs-old/run.sh` (about 13 minutes on 4 cores).

# Value model retrained on search-bot full games (2026-12-10): no gain

Idea (option 2 from the league thread): the value model learned mostly from no-search bots and replays, so retrain it
on full games where both seats are strong search bots, and let it also see what is left in its own deck (zone
`my_deck`: the player knows the list, never the order), so setup turns can count as progress.

## Data (Hayden's PC)
- 2,000 games, every seat a search bot on its league deck (`entries-search-data.json`: the quick-league six plus
  KRISTON on Circle of Life; no Emerald/Ruby): 273,950 positions, 2 h on 15 threads.
- 80,000 no-search bot games (3.76M positions) and the 8,456 duels.ink replays (669k positions, never in git).

## Models
| model | search-bot games (100 test) | no-search bot games | human replays |
|---|---|---|---|
| shipped (PR 159) | 0.395 / 79.7% | 0.363 / 84.2% | **0.553 / 69.6%** |
| v2 (search games x2) | **0.357 / 83.0%** | 0.328 / 84.7% | 0.593 / 68.6% |
| v2-nodeck (v2 without `my_deck`) | 0.361 / 83.1% | **0.326 / 84.8%** | 0.583 / 68.5% |
| v3 (search games x8, 1M no-search) | 0.375 | 0.361 | 0.574 |

(log loss / picks the winner, held-out games.) A cloud model without the replays predicted search games worse than
the shipped one (0.50 vs 0.42): the replays are what make it generalise.

## In the search: seed-paired A/B (`bo3_league --ab`, `tools/ab_score.py`)
Every search bot of `entries-ab.json` gets a twin on the new model; each pair of decks (and each mirror) plays twice
on one seed, new vs old then old vs new. A null test (old vs old) scores exactly 50%.

| new model | games | new model's share | 95% |
|---|---|---|---|
| v2, cloud, seed 710000 (`ab-v2-cloud.jsonl`) | 311 | 47.3% | 43.6-50.6 |
| v2, PC, seed 720000 | 613 | 51.1% | 48.4-53.9 |
| v2-nodeck, PC, seed 720000 | ~610 | 50.2% | 47.7-52.7 |
| v3, PC, seed 720000 | ~610 | 49.5% | 47.0-52.0 |

Better prediction did not make better moves: every version is within noise of the shipped model, and the own-deck
zone made no difference. The shipped model stays the default; nothing changes for any bot.

## What stays useful
- `leaf=value@<path>`: any search bot can run a model file, so two models can meet in one league.
- `bo3_league --ab LEAF` + `tools/ab_score.py` (per bot: win rate with the new leaf vs the old on the same seeds).
- `valuedata selfplay --entries file.json [--minutes M]`: search bots on their own decks.
- `value_train.py --drop-zones / --folder-weights / --max-rows / --val-folders / --compare MODEL.json`.
- Zone `my_deck` in `observe` (models without it load and ignore it).

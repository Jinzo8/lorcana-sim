# Human move model v3: every replay, every card (2026-12-09)

Follow-up to [results/human-v2](../human-v2/README.md). Same model (`lorcana/humannet.py`), trained on all of
Hayden's duels.ink replays instead of the Set 14 ones only, with the older sets' cards in the sim.

## Data

- `tools/human_games.py --no-sim` over all 5,994 replays: 5,990 games, 457,554 moves (Set 14 was 1,044 games, 84,550
  moves). Formats: core-bo1 2,036, core-bo3 1,557, unknown 715, Set 13 quick play 567, S14 1,015, other 100.
  The importer was quadratic in the number of moves (it re-filtered the whole move list after every replay); now it
  only does that for a game it has already seen.
- 186,609 usable non-ink positions; 154,672 rebuild in the sim with the human's move legal (83%, about the same rate
  as Set 14 alone, 81%).

## Older cards (Hayden's question: "would it be better if we just imported all the cards?")

The sim only knew Core (sets 9-14). In older-season games the missing cards became stand-ins: 3-cost 2/3/1 guesses,
or real stats with no abilities. In a sample of 1,000 positions, 241 different cards were stand-ins.

`tools/build_card_db.py --legacy` now writes `lorcana/data/legacy_cards.json` from the same catalogue: 1,456 cards
from sets 1-8 that Core never reprinted (stats, keywords, ability text for the generic parser), plus 175 old ids of
cards that Core did reprint (Ursula - Deceiver 3-90 = 9-90, ...). `lorcana/cards.py` loads them after Core, never
replacing a known id, and lists them in `cards.LEGACY`; no deck uses them and the Core coverage test skips them.
Same sample afterwards: 15 stand-ins left (enchanted and promo printings the catalogue doesn't list).

## Picks the human's move (Set 14 held-out games, 2,466 positions, 64 hidden units)

| Training data | Top-1 | Top-3 | Log loss |
| --- | --- | --- | --- |
| Set 14 games only | 59.1% | | 1.053 |
| Every game, old cards as stand-ins | 59.5% | 90.5% | 1.034 |
| **Every game, real old cards (`lorcana/data/human_policy3.json`)** | **60.9%** | **90.9%** | **1.014** |
| Rules-only version, no greedy gain (`human_policy3_nogain.json`) | 58.8% | 90.3% | 1.061 |

For reference on the same positions: greedy pick 48.5%, v1 net 52.4%. So 6x the games and the real cards add about
2 points over Set 14 alone; the real cards are worth more than the extra games with stand-ins.

## Agreement (`tools/ai_agreement.py --policy-holdout --limit 800`, 656 held-out positions incl. ink)

| AI | Same move as the human |
| --- | --- |
| Model alone, no search (`'{"ai": "human"}'`) | 57.0% with v2 -> **61.3%** with v3 |
| Optimus, `human_prior` 2 | 56.8% with v2 -> 57.0% with v3 |
| Optimus, `human_prior` 4 / 8 with v3 | 57.8% / 56.7% |

The better model shows up fully when it plays on its own, and hardly at all inside Optimus: the look-ahead decides
most moves and the prior only breaks near-ties. `HumanPolicy` now uses v3 by default.

## Strength

Optimus with v3 vs Optimus with v2: **53.0% ± 3.5 over 432 paired games**, SPRT [-3, 0] accepted "no loss"
(`h2h-v3-vs-v2.txt`, games in `h2h-v3-vs-v2.jsonl`). v3 is now Optimus's default (`human_policy="data/human_policy3.json"`).

# Leave-one-out: which of the features added since the first Rust roster matter? (2026-12-11)

FULL = MOOO-F2's bot (`mooo+search:sims=36,cands=6,depth=3,quest_cand=true,leaf_tie=0.01`, every default feature on)
vs the same bot with one feature off, mirror matches (both on the same deck) on the 8 decks of the old-vs-new test
(results/bo3-league/oldnew16). 5 Bo3 rounds per deck (Hayden: a quarter of the planned 20), seed 870000, about 100
games per feature. Score = games won by the bot WITHOUT the feature: below 50% means the feature helps.

| feature switched off | switch | score without it | 95% |
|---|---|---|---|
| deck notes | `-notes` | 57.1% | ±9.5 |
| quest_cand | `quest_cand=false` | 50.5% | ±9.3 |
| focus fire | `-nofocus` | 50.0% | ±9.4 |
| learned mulligan | `+cfg:mull_model=0` | 49.5% | ±9.6 |
| deep principles | `-nodeep` | 49.0% | ±9.6 |
| leaf_tie | `leaf_tie=0` | 48.5% | ±9.9 |
| d1 move model (v5 instead) | `mooo-v5` | 46.2% | ±9.5 |
| free-kill quest penalty | `-noexpose` | **38.2%** | ±9.4 |

Per-deck counts: summary.md (`python3 report.py`). Entries: entries-TAG.json, runner: run.sh.

- **The free-kill penalty (expose) is the one clear gain**: the bot without it won 38%, so it is worth about +12
  points here, outside the noise. The earlier ladder test of expose alone had found no gain.
- Deck notes: the 57% is noise. Notes exist only for Circle of Life and Emerald/Ruby, so on the other decks both bots were identical. The focused test (../notes-test) shows they help Emerald/Ruby a lot (30% vs 14.5%) and do nothing measurable on Circle of Life.
- Everything else is within ±4 points of even at this sample size: no measurable effect.

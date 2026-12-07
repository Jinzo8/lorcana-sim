# Best-of-3 exploration (2026-12-07)

![Summary](../charts/bo3-600-summary.png)

**Setup.** 6 decks: `porfiry`, `porfiry-v1`, `amber-steel-worlds` (Worlds #6), `lilo-stitch-songs`,
`circle-of-life-worlds` (Worlds #1), and new `detectives-worlds` (Worlds #4 Amber/Sapphire, 3 new cards:
Darkwing Duck - Drake Mallard, Priscilla - Efficient Clerk, Belle - Snowfield Strategist).
Plan per 100 matches: Porfiry vs each other deck ×10, every other pairing ×5. Game 1 first player by coin flip,
then the loser goes first. Look-ahead AI both sides (`all_challenges`, `top_k` 6, `samples` 4, `feat` "all").

- `bo3-100.jsonl`: the requested 100 matches (250 games). Chart: `../charts/bo3-100-summary.png`, text: `summary-100.txt`.
- `bo3-500-followup.jsonl`: 500 more matches (same plan ×5, new seed) to check what was real. Combined: `summary-600.txt/json`.

Ruby and Amethyst meta lists (Worlds #2 Emerald/Ruby, #24 Emerald/Amethyst) were not added: they rely on items
and locations, which the engine doesn't support yet.

## What the 100 matches suggested, and what held up over 600

| 100-match read | 600-match result |
| --- | --- |
| Amber/Steel 57% match wins, mid-pack | **Real and bigger:** 72% match wins, best deck by far; favored vs everything |
| Porfiry 6-4 vs Amber/Steel | Noise: Porfiry 40% of matches (43% of games) |
| Porfiry 5-5 vs Circle of Life | Noise: Porfiry 62% matches (59% games), close to the old Bo1 68% |
| Detectives swept Circle of Life 5-0 | Real: Detectives 80% of matches vs Circle |
| Going first worth +10 for Porfiry | Smaller: +3 pts (53% vs 50%). Porfiry barely cares about play/draw |

## Findings

1. **Best-of-3 stretches edges.** A 57% game edge became 60% of matches; 70% became 83%. Weak matchups get
   worse in Bo3: Porfiry v1 wins 30% of games but only 17% of matches vs Amber/Steel.
2. **Amber/Steel is the deck to beat** (64% of games, 72% of matches) and the fastest: its games end in about
   15-17 turns, versus 22-25 for detective mirrors. It also has the biggest going-first edge: 76% first, 55% second.
3. **Going first matters, but not much for Porfiry.** Overall the first player wins 54%. Amber/Steel +22 pts,
   Lilo & Stitch +16, Porfiry v1 +10, Detectives +6, Porfiry +3, Circle of Life +1.
4. **Game 3 happens in about half of matches (51%).** The game 1 winner takes the match 78% of the time.
   Winning the coin flip only matters a little (53% match wins), because the loser goes first in game 2.
5. **Porfiry vs Amber/Steel is much closer than the old Bo1 runs** (43% now vs 25-27% before). The difference
   is the round 1 AI upgrade (`feat: "all"`) used here on both sides, so the old number may have been AI
   weakness on Porfiry's side, or the upgrade may be hurting Amber/Steel. Worth a direct A/B.
6. **Current Porfiry vs Porfiry v1: 53% of games, 55% of matches.** A small edge for the new list, within noise.
7. **Detectives (Worlds #4) is a worse Porfiry here:** 45% of games against Porfiry, 46% vs v1.
8. **Circle of Life is last (31% of matches)** and mulligans 2+ cards in half its games. The AI still under-plays
   its combo, so this is a floor for the deck, not a verdict.
9. **Card in opening hand (Porfiry, 740 games):** Bagheera +12 pts, Higgins +8, Daisy Duck +7; The Horseman
   Strikes! -9 (also -11 in Porfiry v1, so the most consistent signal), Fauna -8, Eilonwy -6. These are
   correlations: matchup and mulligans mix in, so treat them as leads for a deck-change test, not proof.
10. **Missed ink drops don't hurt Porfiry**: it wins 65% of games with 2+ missed drops in turns 1-6 (n=40),
    vs 49% with none, likely because holding cards beats inking them in grindy matchups. Amber/Steel is the
    opposite: 78% with no missed drops, 58% with one.

Rerun: `python match.py --out results/bo3/x.jsonl` (100 matches, ~6 min on 4 cores),
`python analyze_bo3.py results/bo3/*.jsonl`, chart: `python results/charts/make_bo3_chart.py ... > x.html && node results/charts/shot.js x.html x.png`.

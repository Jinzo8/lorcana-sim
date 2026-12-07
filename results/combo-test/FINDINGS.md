# Combo test: Circle of Life vs Porfiry, 50 games (2026-12-07)

`python tools/combo_test.py --games 50 --out results/combo-test/circle-vs-porfiry-50.jsonl`

Circle of Life played with every combo option on (`feat: "all"`, `combos: true`, `combo_keep: true`,
`w: {combo: 0.5}`). The same 50 shuffles were also played with the default AI as a baseline. Porfiry used the
default look-ahead AI in both. Play order alternated. Every game log is saved in the jsonl.

## Win rates

| Circle of Life AI | Circle wins | Paired games that flipped |
| --- | --- | --- |
| Combo AI | 17 / 50 (34% ± 13) | won 7 the baseline lost |
| Default AI | 15 / 50 (30% ± 13) | won 5 the combo AI lost |

That's +4 points, well inside noise at 50 games.

## How often each combo fired (combo AI vs default)

| Combo | Combo AI | Default AI |
| --- | --- | --- |
| Circle of Life resolved | 19 (18 games, won 11) | 4 (4 games, won 2) |
| ...brought back Prince Phillip (wipe) | 5 (won 4) | 0 |
| Phillip hard-cast / shifted | 8 (won 5) | 7 (won 4) |
| Malicious, Mean, and Scary | 50 casts in 29 games | 23 in 15 |
| Malicious then Wither/Phillip the same turn | 13 | 5 |
| To Wither a Flower | 46 (70 kills) | 38 (75 kills) |
| Max Goof Chart Topper quest (free song replay) | 15 | 28 |

Circle of Life went off almost 5 times as often. When it brought back Phillip the deck won 4 of 5.
Its reanimation pick was right every time we could check: it took Phillip whenever one was in the discard.

## Logic flaws found

1. **Sing Together only offers one way to sing, and it picks the biggest characters** (`engine.singer_options`).
   Circle of Life was sung with Don Karnage + Chernabog (11 power for an 8 song) when Chernabog + Meilin Lee
   would do, so Karnage's 2 lore never quests. If any one character can sing alone, group singing isn't offered
   at all, so it exerted Prince Phillip (3 lore) to sing it twice. Affects both AIs and every song.
   Fix: offer several singer sets (smallest overshoot, fewest lore lost) and let the search choose.
2. **Circle of Life still gets inked with `combo_keep` on**: 31 times in 50 games (60 without), 10 of them at
   6 ink, one turn from being able to sing it. Cause in `keep_values`: `ink_far` treats it as a cost-8 card you
   must hard-cast (only songs costing 4 or less are exempt), which wipes out the keep bonus. Fix: exempt
   Sing Together songs from the `ink_far` penalty, or price them by the board's sing power.
3. **Duplicate penalty counted twice** in `keep_values` (-0.6 per copy under `ink_far`, then -0.8 again under
   `combo_ink`), so a second copy of a key piece looks much cheaper to ink than intended.
4. **Won't quest when it should race** (both decks). Seed 700014: Circle sat on 13 lore with a 3-lore Ward
   Milo Thatch for three turns (protecting him from a challenge) while Porfiry went 7 to 20. In 4 of 100 games
   the loser left at least as much lore unquested as it finished short of 20. The one-turn look-ahead counts the
   character it might lose, but not the turns of racing it gives up.
5. **Chart Topper quest fired half as often with the combo AI** (15 vs 28). Seed 700019 (default AI) shows Chart Topper
   shifted in and not questing, skipping a free song.
6. **The learned evaluator is still off by default.** It was the only change to clear noise (+9.5 ± 7.2), but
   these games (and both AIs here) ran on the hand-written formula.

## Not flaws (checked)

- Malicious with no follow-up usually still kills 1-willpower Porfiry characters (Eilonwy, Day Camp Judy, Pluto).
- Porfiry skipping its ink drop at 5-6 ink (96 turns) is the intended "stop inking when nothing in hand needs it".

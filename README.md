# lorcana-sim

A Disney Lorcana simulator: a rules engine (Comprehensive Rules v2.0.0) plus AI players, for running
thousands of Bo1 Core games between two decklists and measuring win rates.

## Quick start (Python 3.10+, no dependencies)

The simulator, AI and advisor need only the standard library. For the weight tuner (`tune_cma.py`) and
refitting the mulligan model (`mulligan/fit.py`), install the extras: `pip install -r requirements.txt`.

```
python run.py --games 20 --deck-a porfiry --deck-b amber-steel-worlds --log      # quick look + one game log
python batch.py --deck-a porfiry --deck-b amber-steel-worlds --games 1000 \
    --ai-a lookahead --ai-b lookahead --out results/run.jsonl                     # parallel, saves per-game results
python tune.py '{"opp_mult":1.3}' --games 3000                                    # test AI weight changes
```

Decks: `porfiry`, `porfiry-v1`, `amber-steel-worlds`, `circle-of-life-worlds` (see `lorcana/decks.py`).
Decks: `porfiry`, `porfiry-v1`, `amber-steel-worlds`, `circle-of-life-worlds`, `lilo-stitch-songs`, `detectives-worlds` (see `lorcana/decks.py`).
Newest: `princess-aggro-worlds`, `emerald-ruby-worlds`, `emerald-amethyst-red`. Megatron vs Optimus on them, 1,000 logged games and the bugs found: [results/mvo/FINDINGS.md](results/mvo/FINDINGS.md).

### Rust engine (the default for bot games and replay checks)

`rust/` is a Rust port of the rules engine, every card and deck, the duels.ink replay reader and the bots CODY,
MATT and MOOO. It plays move for move like the Python engine (checked on every named-deck pairing, every card
pool and all 8,450 of Hayden's duels.ink replays) and runs bot games ~16x and replay checks ~8x faster. Build it
once with [Rust](https://rustup.rs): `cd rust && cargo build --release`.

`tools/bot_league.py`, `deck_league.py`, `random_league.py` (with `--no-reveal`), `bot_tournament.py` and the
replay half of `tools/human_games.py` then use it automatically (`lorcana/rust.py`). Games with a bot the port
lacks (ZACH, Optimus, Megatron) or the colour reveal still run in Python. `LORCANA_ENGINE=python` forces Python;
a missing or out-of-date build falls back to Python with a warning.

**The Python engine is frozen as the reference.** A rules or card change must land in both engines, and the
parity checks in [rust/README.md](rust/README.md) must pass, before it is merged.

### Fast games without search: `fastsim`

`rust/target/release/fastsim` plays bulk games with no search, on all cores, for quick card-ability checks and for
bot or training runs where search is too slow. Speeds on 4 threads: random bots ~5,000 games/s with the ability
counters (~15,000 without), `mooo-turnplan` ~180 games/s, `mooo` ~18 games/s (search bots: ~0.5).

```
fastsim --games 50000 --cards cards.csv                       # random bots, random decks: ability coverage of every card
fastsim --include 9-24,12-65 --games 5000 --cards cards.csv    # put 4 of each into every random deck to test them
fastsim --bots mooo-turnplan,mooo --decks proven --games 2000 --out games.jsonl   # bot vs bot, win rates by bot/seat/deck
fastsim --decks random:s14 --games 50000 --cards cards.csv    # ability coverage of the cards in the set 14 decks
fastsim --bots mooo-turnplan --decks s14 --games 20000 --log data/fastsim-s14   # training positions, set 14 decks
```

`--decks s14` is every named deck with a set 14 card (`cards::deck_pool("s14")`, also taken by `valuedata selfplay
--decks s14`). `--log DIR` writes every non-ink decision with 2+ legal moves as a training position in the
`learn::data` shard format that `policy_train` reads (what the mover saw, the move the bot picked, and flag `F_WON`
when the mover went on to win); `mooo-turnplan` logs ~60 positions a game at ~200 games/s. For value-model rows
use `valuedata selfplay --bots mooo-turnplan --decks s14`.

It prints speed, win rates by bot, seat and deck, game length, crashes with their seeds (each game is caught), and
the cards whose triggered or activated abilities never changed the game in `--min-plays` plays. `--cards` writes
per-card counts (games in a deck and that deck's win rate, plays, quests, challenges, how often each ability hook
fired and changed the state). The counters live in `rust/src/stats.rs`, are off unless fastsim turns them on, and
leave games unchanged (parity checks pass). First run and the card bugs it found: `results/fastsim/FINDINGS.md`.

PyPy also works (`pypy3 batch.py ...`) and gives identical games, but it was not faster in testing
(`results/pypy-benchmark/`), so plain Python is the recommended way to run.

## Layout

- `lorcana/engine.py` – game state, turn structure, inking, questing, challenges, shift, singing, state checks
- `lorcana/abilities.py` – card abilities, implemented card by card
- `lorcana/cards.py` – card definitions (data from duels.ink)
- `lorcana/mcts.py` – `MCTSPolicy` ("Megatron"), an independent Monte Carlo rival AI (see below)
- `lorcana/ai.py` – `GreedyPolicy` (one-step), `LookaheadPolicy` (plays out the rest of the turn and the
  opponent's next turn over sampled hidden hands). Strongest settings so far:
  `{"all_challenges": true, "top_k": 6, "samples": 4}`
- `advisor/`, `extension/` – live move advisor for duels.ink: a local server that runs the AI on a
  real game position, a Chrome overlay that reads your duels.ink game and shows the move, and a replay
  review (`python -m advisor.review game.replay.gz`) that compares your moves with the AI's (see `extension/README.md`)
- `decks/`, `docs/strategy-notes.md` – decklists and strategy notes the AI follows

## Results so far (Porfiry going second vs Worlds 2026 Amber/Steel)

| Run | AI | Games | Porfiry win rate | File |
| --- | --- | --- | --- | --- |
| 1 | first look-ahead, both sides | 500 (of 1,000 alternating) | 18.0% | porfiry-vs-amber-steel-lookahead.jsonl |
| 2 | upgraded for Porfiry only (not fair) | 5,000 | 25.6% ± 1.2 | porfiry-second-vs-amber-steel-5000.jsonl |
| 3 | upgraded, both sides (stopped early) | 2,000 | 23.7% ± 1.9 | porfiry-second-vs-amber-steel-fair-partial.txt (totals only) |
| 4 | upgrade round 1, both sides | 5,000 | 25.8% ± 1.2 | porfiry-second-vs-amber-steel-5000-v3.jsonl |
| 5 | upgrade round 2, both sides (stopped early) | 1,126 | 24.7% ± 2.5 | porfiry-second-vs-amber-steel-5000-v4.jsonl |

Summary table: `results/summary-going-second-runs.csv`. Head-to-head AI test results: `results/upgrade-tests-*.txt`.

## Results: Porfiry vs Worlds 2026 #1 Emerald/Amber "Circle of Life"

![Win rate by AI version](results/charts/porfiry-vs-circle-of-life-win-rates.png)

| Run | AI | Games | Porfiry win rate (95%) | First / second |
| --- | --- | --- | --- | --- |
| First AI | look-ahead both sides (`all_challenges`, `top_k` 6, `samples` 4) | 1,000 | 67.8% ± 2.9 | 67.4% / 68.2% |
| Round 1 upgrade | + `feat: "all"` both sides (combos, combo-piece inking), Circle of Life `race` 5.5 | 5,000 | 68.0% ± 1.3 | 65.7% / 70.4% |
| Round 2 upgrade | + `feat: "round2"` (ink past 7 toward big cards, steadier mulligans) | 750 (stopped early) | 64.8% ± 3.4 | not recorded |

A/B screening runs for each AI change are in `results/experiments/`; none moved the win rate past noise.
Logged-game analysis scripts and a 120-game sample are in `results/analysis/`. The AI still plays the
Emerald/Amber combo less often than a strong human would, so treat these numbers as an upper bound for Porfiry.

## AI upgrade round 3 (2026-12-07): 100-game multi-deck sim

`python sim100.py --games 100 --out results/x` plays every deck pairing and mirror (all five decks),
saves every game log and a per-turn audit (unspent ink, cards left in hand). `python h2h_all.py NEW OLD`
plays two AI configs against each other across every pairing, both seats and both play orders.

| Change | Head-to-head vs previous AI |
| --- | --- |
| Look-ahead judges the position from the side about to move, and also tries "play this, then end the turn" (now default) | 52.0% ± 3.5 (800 games) |
| Turn-aware judging alone | 50.5% ± 3.5 (800) |
| Ink every turn up to 7 | 38.5% ± 6.9 (200), rejected |
| Keep removal and combo cards out of the inkwell | 45.5% ± 6.9 (200), rejected |
| Two-step combo search + keep key cards + ink toward 9-drops | 44.5% ± 6.9 (200), rejected |
| 6 samples instead of 2; threat weights; inking thresholds | 47 to 50% (200 each), no gain |

Same 100 seeds, old vs new AI: turns that ended with a castable character still in hand dropped from
11 to 4, and turns spent doing nothing but inking from 66 to 54 (`analysis/blunders.py`).

Deck-by-deck advice for human play, backed by these runs: `docs/playbook.md`.

## Testing AI changes (sharper head-to-head)

`python h2h_all.py NEW OLD --games 400` plays two AI configs across every deck pairing and mirror.
Games come in blocks of 4 on one seed: both decks get the same shuffles in all 4 games, and each AI plays
each deck once going first and once going second (duplicate format). Rollout seeds follow the seat, not
the AI, so two identical configs now play identical games (A/A test: exactly 50.0%). The error bar is
computed from block scores, so shared card and matchup luck cancels.

| 400 games | Naive error bar (old script) | Paired error bar |
| --- | --- | --- |
| Greedy AI, `race` 3 vs 6 | ± 4.9 | ± 2.1 |
| Look-ahead AI, main's `feat: "round2"` vs none | ± 4.9 | ± 3.3 |

For the look-ahead AI that is about 2.2x fewer games for the same certainty (400 paired games are as sharp
as ~880 unpaired). Options: `--target 3` stops once the 95% interval is within ±3 points, `--out f.jsonl`
saves every game, and the report shows the new AI's edge per deck pairing with its own error bar.

## AI upgrade round 4 (2026-12-07): search, opponent model, combo planning (all off by default)

Look-ahead options in `lorcana/ai.py`, each tested over 400 games vs the round 3 AI (old ± 4.9 error bars):
`opp_model` (sample the opponent's hand from known and likely cards) 48.2%, `winprob: 25` (choose by
chance to win, fitted in `analysis/calibrate_eval.py`) 51.5%, plus `desperate: 0.3` (look 2 turns further
when losing) 50.0%, `w: {combo: 0.5}` + `combo_keep` (Circle of Life / Phillip set-up value) 50.2%,
`plans: 2` (sampled turn plans) 50.0%. Main's `feat: "round2"`: 52.8% (400), 47.2% (800), and 50.0% ± 3.3
with the paired harness. None adopted. Logs: `results/experiments/`.

## Rival AI: Megatron vs Optimus (2026-12-07)

The main AI (`LookaheadPolicy` in `lorcana/ai.py`) is **Optimus**. **Megatron** (`MCTSPolicy` in
`lorcana/mcts.py`) is a second AI built to share nothing with it: it imports only the rules engine, with no
evaluation function, weights, card lists, deck rules or effect-choice heuristics from `ai.py`. At each
decision it re-deals the hidden cards, tries every legal action with a few hundred short random playouts
(UCB1 at the root), scores each playout by the lore race, and picks targets inside effects from the same
playouts. Its point is to be an outside yardstick, so Optimus changes stop being measured only against Optimus.

```
python h2h_all.py megatron optimus --games 240            # every deck pairing, both seats, both play orders
python h2h_all.py '{"ai":"megatron","kw":{"iters":500}}' optimus   # stronger (slower) Megatron
python h2h_all.py NEW_OPTIMUS_CONFIG megatron             # test an Optimus change against the rival
```

| Megatron version (60-game screens vs Optimus) | Megatron score |
| --- | --- |
| random playouts to the end of the game, 100 per decision | 8.3% |
| playouts stop after 4 turns, scored by lore lead | 21.7% |
| + quest-heavy playouts, board lore in the score | 31.7% |
| + 250 playouts per decision | 36.7% |
| + shared playout seeds, drop settled moves early, smaller budget for ink-only choices (default) | see below |

Full runs, 240 games each, the 4-deck pool (Lilo & Stitch Songs removed 2026-12-07), same seeds:

| Megatron search | Megatron score | Time (4 cores) |
| --- | --- | --- |
| first version (`{"prune": false, "ink_frac": 1.0}`) | 43.8% ± 5.9 | 13.0 min |
| smarter search (default) | 48.3% ± 7.0 | 8.7 min |

The smarter search uses about 40% fewer playouts per move with no loss of strength. Megatron does best
with Amber/Steel (70%) and worst with Circle of Life (27 to 38%), whose combo plan random playouts rarely
find. (On the old 5-deck pool, with Lilo & Stitch Songs, the first version scored 32.9% ± 5.3.)
Results: `results/rival/`.
## Megatron vs Optimus, 3,000 games (2026-12-07)

Amber/Steel vs Detectives, the AIs swap decks every game, the loser goes first, Megatron first in game 1
(`tools/mega_vs_opt.py`, 4 chains of 750). Megatron **47.7%** (45.9 to 49.5). With the same deck and play
order, Optimus wins about 6 points more in every spot (Amber/Steel on the play 90.3% vs 84.5%; on the draw
66.2% vs 60.1%). Amber/Steel beats Detectives 87% on the play and 64% on the draw. The first player won 79%,
mostly because the loser takes Amber/Steel and goes first. No rules bugs found (`tools/log_audit.py` over all
3,000 logs). Details: `results/mega-vs-opt-3000/FINDINGS.md`.

## Mulligans from duels.ink players (2026-12-07, the default for both AIs)

`lorcana/data/duels_openers.json` holds duels.ink's opening-hand stats (Core Set 14 BO1, all time) for our
Porfiry, Detectives, Amber/Steel and Circle of Life lists: for each card, how often real players kept it and
the win rate when kept vs bottomed, on the play and on the draw. `lorcana/duels_mulligan.py` keeps a card
when players keep it at least half the time, nudged by that win-rate gap. Use it with
`{"kw": {"mull": "duels"}}` (Optimus) or `{"ai": "megatron", "kw": {"mull": "duels"}}` (Megatron; `"duels+playouts"`
adds the duels.ink hand to its playout candidates). Refresh the data with `tools/duels_openers.js` in the
browser console on duels.ink.

First test, Optimus with duels.ink mulligans vs the current learned mulligan: 43.5% ± 7.4 over 200 paired
games (`results/experiments/duels-mulligan-optimus-h2h-200.jsonl`), not a clear gain, but it is now the
default for both AIs (Hayden's call) so they mulligan like real players. The old defaults are `mull: "model"`
(Optimus) and `mull: "playouts"` (Megatron). Decks without duels.ink data (Porfiry v1) use the learned model. Copying each card's
keep rate on its own bottoms a lot of cards (Circle of Life often sends back 5 or 6), because players decide
per hand, not per card.

**Whole-hand version (default since 2026-12-07): `mull: "duels-hand"`.** For every way to bottom part of the
hand (all 128), it draws the replacement cards from the library and scores each resulting 7 as the learned
hand model's win chance (shape: ink count, early plays, curve; as a logit) plus 0.5 × the sum of duels.ink card
values (keep rate − 50% + win-rate gap). A card is only bottomed if what replaces it is expected to be better,
so Circle of Life now sends back 3.8 cards on average instead of 4.7. Megatron uses the duels.ink part only
(no learned model). Tests: 51.0% ± 4.6 vs the old learned mulligan (200 paired games,
`results/experiments/duels-hand-mulligan-vs-model-h2h-200.jsonl`) and 50% ± 17 vs the per-card duels.ink
mulligan (50 games). Even with the old default, and it plays like real players.

## Best-of-3 matches across all decks

`python match.py --out results/bo3/x.jsonl` plays 100 Bo3 matches (loser goes first), `python analyze_bo3.py`
summarises them. 600 matches so far: Amber/Steel wins 72% of matches; Porfiry 53% overall, 40% of matches vs
Amber/Steel and 62% vs Circle of Life. Details and caveats: [results/bo3/FINDINGS.md](results/bo3/FINDINGS.md).

Everything learned so far, including the AI skill tests (`skills.py`): [docs/learnings.md](docs/learnings.md).

![Best-of-3 summary](results/charts/bo3-600-summary.png)

## Sim-and-improve loop (2026-12-07): 10 rounds, +7 points

Ten rounds of "sim 50 games, read the misplays, change one thing, test it against the previous AI over 200
paired games". Three changes stuck and are now the default: look one more turn ahead near the end of a game
(`endgame_turns: 1`), two extra samples when the best two moves are close (`adaptive: 2`), and the learned
win-chance model added to the hand-written score at half weight (`learned_blend: 0.5` in `eval_weights.json`).
Final AI vs the round 0 AI on fresh deals: **57.0% ± 3.1** over 400 paired games. About 1.5-2x slower per game.
Round log, rejected ideas and all data: [results/loop/LOG.md](results/loop/LOG.md). Tools: `tools/loop_sim.py`
(audited sim), `tools/refit_learned.py` (retrain the learned model on the AI's own games). The old AI:
`results/loop/round0-config.json`.

## 100-game sim and fixes (2026-12-08)

100 Megatron vs Optimus games on all 21 pairings of the 7 current decks, every action checked by
`tools/rules_audit.py`: no crashes, no rules violations, Megatron 54%. Findings: `results/sim100-2026-12-08/FINDINGS.md`.
Fixes (200 paired games each, `results/sim100-fixes/SUMMARY.md`):

- Optimus inks past 7 toward a big card in hand (`ink_big` 1 in `eval_weights.json`): **52.5% ± 2.5** vs without.
- Optimus endgame look-ahead capped at 48 rollouts per decision (`endgame_budget`): a 4.5-minute turn now takes
  35 s, 49.0% ± 1.4 vs no cap. `endgame_budget=None` removes it.
- Both AIs skip challenges by a 0-strength attacker that do nothing (`lorcana/sanity.py`).
- Megatron discard defaults (`choices: "cheap"` / `"notmax"`) lost 46.0% and 46.5%, so they stay off.

## Human games (2026-12-08)

`python tools/human_games.py` turns the overlay's live game logs and duels.ink replays into one dataset
(`data/human/`: a `human-game/v1` record per game and every move with its position) and replays each logged move
in the sim to find rules and mapping gaps. First run, 24 games: the sim matched duels.ink on 187 of 230 moves.
Details: [results/human-games/FINDINGS.md](results/human-games/FINDINGS.md), format: `docs/live-game-logs.md`.

## Deep macro study: 1,000 Bo3 matches, Megatron vs Optimus (2026-12-08)

`python tools/deep_bo3.py --matches 1000 --out results/deep-bo3` (fresh random decks every match, loser goes first, full
logs plus per-turn snapshots), `python analysis/deep_macro.py results/deep-bo3` for the report. Megatron 52.9% ± 3.1 of
matches. Found that Optimus skipped on-board lethal in 23% of such turns (main now fixes this for both AIs with
`lorcana/hardrules.py`, found independently in the logic review), plus lore-tempo, card-value and inking lessons: [results/deep-bo3/FINDINGS.md](results/deep-bo3/FINDINGS.md).

## Choices inside effects (typed decisions)

Every choice an ability asks (`Game.ask`) reaches the bot as a typed `Decision` in `info["decision"]`
(`lorcana/decision.py`): its kind (target, optional, mode, order, name_card, scry, discard, distribute), its
polarity (+1 helps the chosen card's controller, -1 hurts it), the effect being resolved (`"tuck"` vs `"banish"`,
`"exert"` vs `"cant"`, a `("mods", changes, duration)` stat change), the source card and ability text, and how
many options may be taken. The old string kind is still passed, so existing bots work unchanged.
`LORCANA_STRICT_DECISIONS=1` (or `Game.strict_decisions = True`) turns an unknown kind, an unanswered forced
choice or an answer outside the options into an error; `python tools/decision_fuzz.py --games 10000` plays
random two-colour decks from the whole card pool in that mode.

## Card scenario tests and drafting help

`lorcana/scenario.py` sets up a board in a few lines and answers each choice by its typed kind:
`Scenario(p0_hand=["9-0"], p1_play=["9-13"]).answer("name_card", "Mickey Mouse").activate("9-0")`, then check
`.zone`, `.lore`, `.hand`, `.damage`. Cards whose text is only simple effects (draw, lore, damage, banish, exert,
bounce) get a generated test each (`tests/test_scenarios_generated.py`). For the long tail,
`python tools/draft_ir.py --dry-run` shows the prompt for each line the parser can't read (nearest parsed lines and
their effects); without `--dry-run` it asks Claude (`claude-opus-5-5`, needs `pip install anthropic` and
`ant auth login` or `ANTHROPIC_API_KEY`) for a rewrite in the parser's dialect, checks that it parses and writes it
to a review file. Nothing is applied automatically: an accepted line needs an override and a scenario test.

## Ability-aware scoring and search over effect choices (roadmap steps 7 and 8, off by default)

The bots can now read what a card does from its typed effect IR (`lorcana/ir.py` tags) instead of only its printed
stats. `W["c_abil"]` adds the value of a character's repeating abilities and keywords (draw and lore engines,
auras, Ward, Bodyguard, Evasive, ...) to its board value; `W["tag_keep"]` keeps removal, draw and cheat cards out
of the inkwell when `KEY_CARDS` doesn't name them. The GreedyPolicy/LookaheadPolicy feature `search_targets`
replays the effect being resolved on a copy once per candidate target and keeps the best position;
`may_rollout` tries "you may" effects both ways inside look-ahead copies too. `lorcana/encode.py: ir_dense` gives a
net the summed tags of each side (it covers cards the vocabulary has never seen); it is not in `N_DENSE`, so the
trained nets are unchanged. All of these are off by default until a head-to-head shows a gain.

## Known gaps

Triggered abilities wait in a bag (`generic.bag_scope`, CR 6.2.3 / 1.8): the triggers one event raises are
resolved after it, the active player's first, in the order the player chooses (Decision kind `order`; the default
is the order the engine raised them in), and triggers raised meanwhile join the bag. The Rust port has the same bag
(`rust/src/generic.rs: bagged`). One gap remains: hand-written cards in `abilities.py` fire their triggers outside
the bag.
Every Core card has each ability line parsed or hand-coded, but that is not
the same as understood: of 997 Core cards with ability text, the parser alone reads 557, 570 run only structured
effects a bot can inspect (the rest use opaque Python handlers), and 139 are named in a test or pass a generated
scenario test. See
`docs/card-coverage.md` (`python tools/card_coverage.py`; `tests/test_coverage.py` fails if a card loses a level).

## Learned mulligan (default for the look-ahead AI)

`lorcana/mulligan.py` holds a per-deck logistic model of the win chance of an opening 7, fit on 4,496
keep-7 games (`mulligan/gen_openers.py`, `mulligan/fit.py`, data in `results/mulligan/`). To mulligan, the
AI scores all 128 ways to bottom cards by sampling replacement draws and picks the best.
`LookaheadPolicy(mull="model")` is now the default (uses the opponent's deck when known); `"model-blind"`
ignores the opponent and `"checklist"` is the old rule set. Against the old checklist: 56.6% ± 3.5 over
800 games (`model`), 55.5% ± 4.9 over 400 (`model-blind`). Readable keep values: `python -m mulligan.report`.

## Evaluation weights and self-play tuning

The AI's position evaluation weights live in `lorcana/eval_weights.json` (keys missing there fall back to
`BASE_W` in `lorcana/ai.py`, the PR #2 hand-picked set). `python tune_cma.py --gens 40 --games 800`
tunes them by CMA-ES self-play (`--resume` continues a stopped run). Test a weight file with
`python h2h_all.py '{"w":"path.json"}' '{"w":"base"}' --games 800`. First result: no gain over the
hand-picked weights for the lookahead AI (50.4% ±3.5); see `results/tuning/RESULTS.md`.

## Megatron fixes from the 3,000-game series review (2026-12-08, now default)

The series (`tools/series3000.py`, `results/series3000/`, `results/series-v2/`) showed Megatron inking more cards
than Optimus (7.1 vs 5.9 a game), questing later, and questing for 0 lore into Don Karnage. Four fixes, all rules-only:
cards in hand (up to 3) count in the playout score (`hand_w` 0.7), playouts ink rarely past 6 ink (`ink_cap`),
playout quests are weighted by the lore they gain (`quest_lore`), and 0-lore quests are dropped at the root (`zero_quest=False`).

| Test (paired, every deck pairing) | Score |
| --- | --- |
| New Megatron vs old Megatron | 54.5% ± 3.6 (400 games) |
| Hand value alone vs old Megatron | 53.8% ± 5.3 (240) |
| New Megatron vs Optimus | 46.7% ± 6.0 (240) |
| Old Megatron vs Optimus, same seeds | 42.5% ± 5.1 (240) |

Old Megatron: `{"ai":"megatron","kw":{"ink_cap":null,"quest_lore":false,"hand_w":0,"zero_quest":true}}`. Results: `results/megatron-fix/`.
Per-turn lessons script (hand, board, board lore, ink snapshots): `python analysis/timeline_lessons.py results/series-v2`.

## Phase 1 testing tools (2026-12-08): decide faster, test wider

From the AI improvement plan (research doc: https://claude.ai/artifact/9vaDXDBx5MwBek2uxuPGb9). Three tools that
make each AI experiment cheaper and harder to fool, plus a small speed-up.

**Sequential test (SPRT) in `h2h_all.py`.** `python h2h_all.py NEW OLD --sprt 0,3 --games 3000` plays paired blocks
and stops as soon as the evidence picks between "NEW scores 50%" (no gain) and "NEW scores 53%" (+3 points), with 5%
error rates (`--alpha`, `--beta`). It checks once per full rotation of deck pairings (36 blocks = 144 games with 8
decks), so every decision rests on the same matchup mix. Simulated on blocks with the look-ahead AI's measured spread
(`tools/sprt_check.py`):

| True edge of NEW | Accepted | Average games | Fixed-size test with the same error rates |
| --- | --- | --- | --- |
| -1 point | 0.5% | 559 | 1,360 |
| 0 | 3.2% | 841 | 1,360 |
| +1.5 | 41% | 1,366 | 1,360 |
| +3 | 94% | 880 | 1,360 |
| +5 | 99.8% | 435 | 1,360 |

**Position test bank (`tools/position_bank.py`).** Real decisions from Optimus self-play, each candidate move labelled
by a deep search (12 re-dealt hands, one extra turn) as a chance to win. `score NEW OLD` has both AIs pick a move in
every saved position and reports regret (win-% points lost per decision vs the teacher's best move), with a paired
comparison. A screen in minutes before a head-to-head; it rewards thinking like Optimus, so confirm gains with `--sprt`.
First bank: `results/bank/bank.pkl.gz`, 646 positions from 48 games across every deck (teacher: 8 re-dealt hands, one
extra turn). Optimus loses 0.68 ± 0.21 win-% points per decision and picks the teacher's move 80% of the time; greedy
loses 1.09 ± 0.27 and matches 73%. Paired: Optimus better by 0.41 ± 0.20, so the bank separates a known gap.

**League (`tools/league.py`).** A pool of AI versions (current Optimus, round 0 Optimus, current and pre-fix Megatron,
greedy), paired games between every pair, and one Bradley-Terry rating each (Elo scale, greedy = 0, bootstrap
intervals over blocks). `add NAME CONFIG` then `play --player NAME` rates a new version against everything.
Games: `results/league/games.jsonl`.

**Faster evaluation.** `evaluate()` now hands the lore values, willpower and attacker lists it already computed to the
learned model's features instead of computing them again. Same games, move for move (checked on 4 seeded
games), about 9% less time per Optimus game (6 games: 84.8 s vs 93.4 s).

## Phases 2 to 4 (2026-12-08): built, measured, all off by default

Every option below is in the code and tested; none beat the current AI yet, so the defaults are unchanged.
Outputs: `results/phase-tests/`.

| Piece | Where | Result |
| --- | --- | --- |
| Whole-turn planner: beam search over this turn's action sequences, plans judged by rollouts, plan reused while the game goes as expected | `lorcana/planner.py`, `LookaheadPolicy(beam=6)` | Position bank: regret 0.97 vs Optimus 0.68 (worse by 0.29 ± 0.17). Not head-to-head tested. |
| Sequential-halving root for Megatron (the Gumbel AlphaZero root, without a prior) | `MCTSPolicy(root="halving")`, optional `prior` / `prior_file` | 150 playouts vs default Megatron: 47.5% ± 4.4 after 244 paired games, leaning worse (stopped before SPRT decided) |
| Metagame: matchup matrix, Nash deck mix, best deck vs an expected field | `analysis/metagame.py` | From the 600 Bo3 matches: Amber/Steel 65.9% vs an even field, the Nash mix is 100% Amber/Steel |
| Value net: numpy MLP over the learned model's features + race clocks + a learned weight per (zone, card) | `lorcana/encode.py`, `lorcana/nets.py`, `lorcana/value_net_cards.json`, `w: {value_blend}` | Held-out games: calls the winner **85.2%** vs 77.1% for the current logistic model (log loss 0.321 vs 0.475). Playing with it instead of the logistic model: **45.8% ± 4.6, SPRT rejected** after 144 games. Bank: no difference. |
| Policy net: linear softmax over legal moves (kind, card, target, greedy gain) | `lorcana/policy_net.json`, `LookaheadPolicy(policy_file=...)`; rules-only version for Megatron | Matches Optimus's move 61% of the time, below greedy's own pick (71%). Not used. |
| Data and training | `tools/gen_data.py` (resumable), `tools/train_nets.py` | 20,000 greedy games (2.5M positions, every 8th used) + 240 Optimus games (13k decisions) |
| Expert iteration loop: self-play with the champion, retrain both nets, SPRT gate, add winners to the league | `tools/expert_iter.py` | Built, not run yet (each generation is hours of compute) |

What this says: the value net is the round 5 lesson again, much stronger. It predicts the winner far better and
still plays worse, because it learns from final results of mostly greedy games: it judges positions the way they
turn out under greedy play, not under good play. The next step is search-backed targets (label positions with
deep-search values, as the position bank does, and include the positions search compares but doesn't choose),
then run `tools/expert_iter.py`. Not done yet: hand reading by policy likelihood (needs a better policy net), ISMCTS,
deck search, a faster engine core, league games (the tool works; a full run is ~2 CPU-hours).

Note for cloud runs: background jobs stop when the session goes idle, so long runs here are resumable:
`h2h_all.py --sprt ... --out f.jsonl` continues from `f.jsonl.partial`, and the bank build and data generation skip
finished parts.

## Combat upgrades (2026-12-08, default for both AIs)

From a study of 2,057 challenges in the series logs (`analysis/combat_logs.py`): questers got challenged off the
board the next turn 21-28% of the time, 70% of damaged-but-alive defenders died within 3 turns, and the player
with more clean kills won 69% of games (more trades: 48%).

- `lorcana/sanity.py` (both AIs): never quest for 0 lore; never challenge when the attacker dies and the defender takes no damage.
- `lorcana/combat.py` (Optimus, soft bonuses on the look-ahead scores, never bans): a charge for questing into a
  counter-attack (waived when the quest puts us on lethal), part credit for damage dealt, a bonus for clean kills
  over trades (doubled when the kill stops a quester that would win the opponent the game). 54.2% ± 2.4 vs without (400 paired).
  Off: `{"kw": {"combat": {}}}`.
- Megatron playouts take clean kills 3x more often (`kill_boost`), so its search sees exposed questers get punished. 53.8% ± 5.1 (240).
- Rules: a challenger must pick any challengeable Bodyguard (also ready ones, when it can challenge ready characters).

## AlphaZero-style self-play loop (2026-12-08)

`lorcana/ismcts.py` is Megatron with a real search tree over its own turn (ISMCTS; `ismcts` in `h2h_all.py`).
`tools/alphazero.py` makes it improve itself: each generation, the current best ISMCTS plays itself, every
decision is logged with the search's visit counts and the winner, a value net and a policy net
(`lorcana/policynet.py`, used as PUCT move priors) are trained on the last 3 generations of games, and the
new nets must beat the current best in paired games (`--accept`, default 52%) to replace it. Then it repeats.

```
python tools/alphazero.py --gens 10 --bench 120       # run folder az/ (resumes if stopped); LOG.md has one line per generation
python tools/alphazero.py --gens 1 --games 8 --gate 8 --iters 30 --out az-smoke   # 1-minute smoke test
```

Run 2 setup (card-level value net + human games): `python tools/alphazero.py --out az2 --start-value human-nets/value.json
--start-prior az/gen_4/policy.json --human human-nets/data --vlr 5e-4 --bench 120` (`tools/human_data.py` makes
`human-nets/data` from duels.ink replays). Run 1 results and the human-net tests: `results/az-run1/FINDINGS.md`.

First ISMCTS screens vs Megatron (288 paired games each): 4-turn playout leaf 51.0% ± 4.6, 1-turn 44.4%, value
net alone 31.9% (`results/ismcts/FINDINGS.md`). The loop's job is to make the value net good enough to lean on.
## TCG dynamics: what chess, go and poker don't have (2026-12-08)

From a comparison of Lorcana with chess, go and poker (hidden information, variance, metagame, tempo, bluffing,
search). Built without new head-to-head runs (Hayden's call). Speed: `tcg=True` costs about 1.4x the default AI per decision (`tools/decision_bench.py`; it was 2.2x before the reply search was limited to close calls). Default on: P1, P2, P3, P4, P9. The rest are opt-in;
`LookaheadPolicy(tcg=True)` turns them all on, `tcg=False` turns every one off.

| # | What | Where | Default |
| --- | --- | --- | --- |
| P1 | Cards inked from hand are public (CR 4.2.1.1: revealed before going face down) and count as seen for deck ID; cards inked by an effect stay hidden (4.2.3.2) | `engine.py` (`revealed_ink`), `opponent.py` | on |
| P2 | Megatron guesses the opponent's list from what it has seen instead of re-dealing from their real 60 cards | `mcts.py` `rehide` (`peek=True` = old) | on |
| P3 | Bayesian hand read for both AIs: unspent ink, a turn without inking, keeping all 7 | `opponent.py` `hand_weight` (`opp_model`, Megatron `read`) | on |
| P4 | Near the end, rank moves by chance to win (`endgame_winprob` 25); in a match, behind = look further and take variance | `ai.py` `match_mode` | on |
| P5 | Opponent style pool in rollouts (self, racer, control, holder, human), weighted by how the opponent has played | `lorcana/styles.py` (`styles="pool"`) | opt-in |
| P6 | Information cost of inking: a card that pins down our deck, or a copy of one we hold, is kept back | `ai.py` `info_cost` (`hide_info`) | opt-in |
| P7 | Best-response reply: on close calls (at most one per turn) the rollout opponent searches its top `reply_k` moves a few actions deep | `ai.py` `ReplyPolicy` (`reply_opts`) | opt-in |
| P8 | Metagame: matchup matrix, Nash mix over decks, meta-share prior, off-list ("open world") decks, card-swap deck tuning | `tools/meta.py`, `tools/deck_tune.py`, `opponent.py` | prior on if `data/meta_share.json` exists |
| P9 | Bo3: the loser of a game chooses play or draw by the going-first edge (`data/play_draw.json`) | `match.py` (`--loser-first` = old) | on |
| P10 | Tournament rounds: clock in turns, turn 0 + 5 turns, unfinished game = draw (Swiss), match points 3/1/0 | `match.py --swiss` / `--single-elim` | opt-in |
| P11 | Matchup-aware card values (win points with the card in the first 10 cards), used when picking what to ink | `lorcana/card_values.py`, `tools/card_values.py` (`card_values`) | opt-in |
| P12 | Human opponent model fitted from the overlay's duels.ink logs; adds a "human" style to P5 | `tools/human_model.py` | needs logs |
| P13 | League testing: a change vs today's Optimus, round 0 Optimus, Megatron and the style bots | `tools/league.py` | tool |
| P14 | Multi-turn combo planner: chance to assemble Circle of Life / Malicious lines from the deck that's left | `lorcana/planner.py` (`planner`) | opt-in |

```
python h2h_all.py '{"kw":{"tcg":true}}' optimus --games 400        # every addition on vs today's defaults
python tools/league.py '{"ai":"optimus","kw":{"tcg":true}}'          # P13
python tools/meta.py --games 40                                       # P8/P9: matrix, Nash mix, play/draw table
python tools/deck_tune.py --deck porfiry --rounds 5                   # P8: card swaps
python tools/human_model.py                                           # P12, after playing with the overlay
python match.py --pairs porfiry:amber-steel-worlds --matches 20 --swiss --out results/bo3/swiss.jsonl   # P10
```

## Beyond the human baseline, round 1 (2026-12-09): off by default

Two options on top of the human-style AI (PR 76), each tested against it on every deck pairing:
`human_k: 2` (the human policy net adds its top 2 moves to the search's candidates) scored 51.2% ± 1.6 over
606 games, and `human_roll: 3` (rollout opponents reply like people, `HumanGreedy` in `lorcana/ai.py`) 51.3% ± 2.3
over 536. Both about +1 point, neither a clear gain. `human_floor` clips the human prior (untested).
Details: [results/strength/RESULTS.md](results/strength/RESULTS.md).

## AlphaGo leaf mixing (2026-12-09): off by default

`LookaheadPolicy(roll_mix=0.5)` blends a longer rollout into Optimus's leaf score, as AlphaGo blended its value net
and rollouts. Fast Megatron playouts (`roll_n` 4, 3 more turns): 46.9% ± 3.5; Optimus's own greedy play for 2 more
turns (`roll_pol: "greedy"`, `roll_turns` 2): 48.3% ± 3.4. Both SPRT-rejected over 288 paired games: the limit is
the leaf value, not the horizon. Retest with a value net as the leaf. Details: [results/alphago/FINDINGS.md](results/alphago/FINDINGS.md).

## AI audit (2026-12-09): two fixes and a plan

Findings and the proposed plan: https://claude.ai/artifact/JNifypH1EJbVNFkNmMPKAr. Fixes on by default:

- `keep_play` (inking): the curve plan only protected cards costing exactly 1 to 4 more than current ink, so a cheaper
  character we could play this turn got inked (23 of 630 logged self-play turns inked a playable character and left
  that ink unspent). Now the best character castable this turn is kept when nothing else is planned for it.
  52.0% ± 2.3 vs without (400 paired games, `results/audit-2026-12-09/`). Off: `feat: ["no_keep_play"]`. Test: `tests/test_keep_play.py`.
- Lethal defense (`lorcana/hardrules.py`) now plays the opponent's quest turn out on a copy (`sim_threat`) when the
  plain lore sum is within 4 of 20, so end-of-turn and quest triggers count (Elinor - Renowned Diplomat's +1 lore
  made a "safe" 19 into 20). Test: `tests/test_hardrules.py`.
- `tests/test_exam.py`: positions with a known right answer. The first (quest with Mickey Mouse - Expedition Leader
  before the others) is a known Optimus failure, marked xfail.
- Quest risk judged at the end of the turn (`combat: {"q_end": true}`, default): `combat.py` charged a quester
  for being exposed right after its quest, so it couldn't see later plays that disarm the attacker (Mickey Mouse -
  Expedition Leader quests first, then each other quest gives -2 strength). The charge is now taken where each
  rollout's turn ends. 49.5% ± 1.4 vs the old charge (400 paired games): no loss, fixes a visible misplay.
- Human-play prior at half weight: with the v1 human net, `human_prior` 1.0 scored 51.5% ± 2.8 vs 2.0 (400 paired
  games) and fixed the Mickey line. Main has since moved to the v2 net with `human_cap` 1.0 at `human_prior` 2.0,
  which still flips the Mickey line (`tests/test_exam.py`, xfail), so 2.0 stays the default: 1.0 on the v2 net scored 49.2% ± 2.0 (400 paired games), no gain.

## Human move model v2 (2026-12-09)

`lorcana/humannet.py` (fit: `tools/human_policy2.py`): a small numpy net over 37 move features (cost and ink left,
challenge outcomes, questing into a counter-attack, ...), a card vocabulary from the human games and one hidden layer.
Picks the human's move in **58.0%** of held-out S14 positions (v1 net 53.4%, greedy 49.1%). Inside the look-ahead
(`human_policy: "data/human_policy2.json"`) agreement with people rises from 53.8% to 56.5% on the same 658 held-out
positions, with no loss of strength (50.7% ± 2.6 over 720 paired games vs the v1 net), so it is now the default.
`'{"ai": "human"}'` plays the net alone (no search). Details and next steps: [results/human-v2/README.md](results/human-v2/README.md).

## Self-play loop, run 3 options (2026-12-09): off by default

`tools/alphazero.py` gains the fixes for why run 1 stalled: value targets mixed with the search's own root value
(`--qmix`), playout cap randomization (`--full-iters`, `--full-frac`), root noise (`--dirichlet`), a sequential gate
(`--gate-sprt 0,3`) and Optimus as the benchmark (`--bench-vs optimus`). Runs 1-2 are unchanged. Plan, offline check
and the run 3 command: [results/az-run3/PLAN.md](results/az-run3/PLAN.md).

## Actions, songs and combo pieces (2026-12-09, default on)

When choosing what to ink or discard, the AI valued every action, song and item at 1 + 0.3 x cost against about
1.6 + 1.0 x cost for a character, so removal, card draw, songs and combo pieces went into the inkwell first. Now
(`ink_v2` in `lorcana/ai.py`): non-characters are valued like a character of their cost; combo pieces get a soft
bonus while a partner is in hand or play, split across copies (never a ban); the human-trained value net
(`results/baseline/value.json`, weight `ink_vnet`) scores each ink; Sing Together songs aren't priced as hard casts. Same 144 deals: Circle of
Life inked 35 → 13 times and cast 25 → 40; Strength of a Raging Fire inked 9 → 2. Head-to-head vs the old AI: 49.7% ± 2.6 over 576 paired games (same strength, better card use).
`python tools/card_fate.py CONFIG` counts what happens to each card. Details: [results/action-ink/FINDINGS.md](results/action-ink/FINDINGS.md).
Old AI: `{"kw": {"feat": ["no_ink_v2"]}}`.

## Megatron vs Optimus review fixes (2026-12-09, default on)

32 logged games with the rules audit found no rules violations and five logic flaws, now fixed: challenge before a
sweeper it sets up (To Wither a Flower; both AIs, `sanity.challenge_first`), Optimus plays out the banish its
Support-on-an-opponent was for, Retro Evolution Device and Taran's WEAKEN THE CAULDRON choices are the player's, and
Megatron only shuffles away with Chernabog when the opponent can't replay something better. Details, logs before and
after: [results/mvo-2026-12-09/FINDINGS.md](results/mvo-2026-12-09/FINDINGS.md). Not yet measured head to head.


## Playing like people: scorecard, human mulligan, Megatron human prior (2026-12-09, off by default)

`tools/style_card.py` prints the same play-style numbers for people (S14 replays) and the AIs. Biggest gaps: the
AIs quest 1.05 times per turn vs 0.64 (they keep fewer ready characters home: 10-13% vs 35%), challenge before
playing in about half of turns vs 22%, and Optimus inks on only 34% of its 6th turns vs people's 64%.
`mull="human"` (both AIs) keeps each card as often as duels.ink players do: per-card keep-rate gap 25-30 points
→ 5-9. `MCTSPolicy(human_prior=4, human_cap=2)` nudges Megatron's near-ties toward the human move net:
same move as people 42% → 52% on held-out positions. Strength vs the defaults: 48.3% ± 4.5 (Megatron prior, 288
games) and 48.0% ± 5.9 (Optimus human mulligan, 200 games), no clear loss, so both stay opt-in. Details: [results/human-style/README.md](results/human-style/README.md).

## Human-like bots: CODY, MOOO, MATT, ZACH (2026-12-09)

Four named bots on the human move model (`lorcana/bots.py`), usable wherever a config goes (`python h2h_all.py cody zach`):
CODY (casual, samples moves by real players' odds), MOOO (always the most common human move), MATT (human model leaning
toward questing) and ZACH (Optimus with a strong human tie-break). `python tools/bot_league.py` plays every bot against
every other and compares their per-turn habits with 1,031 real Set 14 games. First 960-game league: ZACH 73.7%,
MOOO 39.8%, MATT 38.0%, CODY 25.3%; CODY plays most like real players (8% off on habits vs 13% for Optimus).
Round 2 (smaller-search ZACH, milder MATT, CCQ and Glasgow decks): ZACH 57.8% (33% vs Optimus), MOOO 43.5%, MATT 42.4%,
CODY 31.5%. `python tools/bot_tournament.py` runs a double-elimination event between them.
Details: [results/bots/README.md](results/bots/README.md).

## Human ink timing, play before challenging, quest or stay home (2026-12-09, default on)

Three nudges fitted on Hayden's S14 replays: when to ink (`lorcana/ink_when.py`; Optimus `ink_when`, and Megatron's
`human_prior` now nudges ink vs no ink, which stops it over-inking), `play_first` (play a card before a challenge
when the order changes nothing, `sanity.play_before_challenge`) and `quest_home` (`lorcana/quest_home.py`, a
quest-or-stay-home model on 26,783 character-turns). With all on, both AIs keep 27-29% of ready characters home
(people 35%, before 10-14%) and challenge before playing 30-34% of the time (people 22%, before 45-56%). Strength vs
defaults: Optimus 52.0% ± 4.4 (200 games), Megatron 51.7% ± 5.6 (240). Optimus still inks too little late because
it runs out of inkable cards. Default on since Hayden's go-ahead (2026-12-09), with Megatron's `human_prior` 4 / `human_cap` 2;
old behaviour: `ink_when=0, play_first=False, quest_home=0` (Optimus), `human_prior=0, play_first=False, quest_home=0` (Megatron).
Details: [results/human-style3/README.md](results/human-style3/README.md).

## RL self-play for the human move model, AlphaGo step 2 (2026-12-09)

`tools/rl_policy.py` improves `human_policy4.json` by policy gradient, playing against its own earlier snapshots and
the four human bots (CODY, MOOO, MATT, ZACH). No search, so games are cheap (~0.3-1 core-second). A 15-minute cloud
run (1,280 games) already beats MOOO, its starting point: 57.5% ± 3.2 after 640 games, 55.0% ± 3.0 after 1,280
(400 paired games each). Snapshots are ordinary human-net files, usable as bots or ISMCTS priors. Full-run command
and details: [results/rl-policy/README.md](results/rl-policy/README.md).
Short runs looking for errors: one fixed (the advantage baseline was per snapshot, which shrank or zeroed the signal from pool
games), new options `--epochs` (PPO) and `--margin` (lore-difference reward), neither better; every setting plateaus
around 57% vs MOOO after 5 iterations, so the next lever is a value net as a per-decision baseline (step 3).

## Control-deck audit and turn lines (2026-12-10, opt-in)

An audit of how the bots pilot each deck (`rust/src/bin/control_audit.rs`): the three control decks win 3.5 to 24.5%
without search and 20.6% with it, payoff cards are inked instead of cast (Prince Phillip: inked 62%, cast 8%) and
sweepers fire without their set-up (Malicious: 0.77 characters per cast). `mooo+search:lines=true` adds a planner
for set-up-then-payoff lines (`rust/src/bot/lines.rs`, any deck, no card names) that the search plays out whole and
whose cards it keeps out of the inkwell: control decks 26.8% vs 20.6%, +6.2 ± 4.4 over 384 paired games.
The gap list, numbers and next steps: [results/control-audit/README.md](results/control-audit/README.md).

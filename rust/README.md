# lorcana (Rust port)

A Rust port of the lorcana-sim rules engine, every card and deck, the duels.ink game-data tools and the
human-style bots CODY, MATT and MOOO. Every part is checked against the Python code with a parity harness:
same seeds give the same shuffles, the same legal actions in the same order, the same choices and the same
results, decision by decision.

**Status (2026-12-10): Rust is the default engine** for the bot tools and the replay check (`lorcana/rust.py`,
see the top-level README). The Python package is frozen as the reference: rule or card changes go into both,
with the parity checks below passing.

Not ported on purpose: the Optimus (LookaheadPolicy) and Megatron (MCTS) AIs and the old Python ZACH. Instead
there is a native look-ahead search (`src/bot/search.rs`, below) that any bot can use; ZACH is now MOOO with it on.

## Layout

| Rust | Python it mirrors | What |
|---|---|---|
| `src/rng.rs` | `random.Random` | bit-exact CPython Mersenne Twister (seeding, `getrandbits`, `_randbelow`, `shuffle`, `random`) |
| `src/cards.rs`, `data/cards.json`, `src/ids.rs` | `lorcana/cards.py`, `decks.py` | every card (hand-written, Core, legacy) and named deck; `data/cards.json` and `ids.rs` are **generated** by `tools/gen_cards.py` |
| `src/game.rs`, `src/state.rs` | `lorcana/engine.py` | state, zone moves, legal actions, turn flow, challenges, locations, items, boost, shifts |
| `src/abilities.rs` | `lorcana/abilities.py` | the 68 hand-written cards and the keywords |
| `src/generic.rs`, `src/val.rs`, `data/abilities.json` | `lorcana/generic.py`, `textparse.py` | abilities parsed from card text (the parse is exported to JSON, the effects are ported) |
| `src/custom/` | `lorcana/custom.py`, `custom_cards*.py` | the ~500 hand-written replacements for text the parser can't read |
| `src/policy.rs` | policy objects | `Policy` trait the engine asks; `RandomPolicy` |
| `src/bot/` | `lorcana/ai.py` (GreedyPolicy and its models), `lorcana/bots.py` | CODY, MATT, MOOO: greedy choices, evaluation and learned model, human move model, ink and mulligan models, sanity filters, hard rules |
| `src/replay/` | `advisor/duels.py`, `advisor/state.py`, `tools/human_games.py` (replay half) | duels.ink replays: snapshot + JSON-patch reader, snapshot -> advisor state, building sim positions (with stand-ins for unknown cards), the per-move sim check, match-history.json |
| `src/value/`, `data/value_model.json`, `src/bin/valuedata.rs` | (new, Rust only; trained by `tools/value_train.py`) | the value model: a player's chance to win from what that player can see (`value::observe`, `value::win_prob`); the search's `leaf: "value"` |
| `src/learn/` | (new, Rust only) | the v5 human move model: visible-only features, network, trainer, replay extractor (`bin/policy_data`, `bin/policy_train`); weights in `data/policy_v5.json` and `data/policy_v5_fast.json`. See results/policy-v5 |
| `src/learn/distill.rs`, `src/bin/distill_data.rs`, `data/policy_d1.json` | (new, Rust only) | v5 retrained on the search's own choices (AlphaZero-style distillation); the `-d1` bots. See results/distill |
| `parity/` | | parity harnesses (Python side of each check) |

Function names follow the Python files so the two can be read side by side. `PY_QUIRK` marks Python behaviour
copied on purpose so parity holds (e.g. `ask(...) or opts[0]` treating uid 0 as "no pick").

## Look-ahead search (any bot)

`src/bot/search.rs` is a layer, not a bot: `SearchPolicy` wraps any policy that implements `Searchable` (all
three methods have defaults: move scores, the ink decision, a last look at the move). At each move with a real
choice it keeps the bot's top moves, plays each out on determinized copies (the opponent's unseen hand and deck
redealt, our deck reshuffled, a fresh RNG; same copies and seeds for every move), finishes our turn plus `depth`
more turns with human-style bots, scores the leaf as a chance to win (`leaf_value`, the one place a leaf is
judged) and picks the best, with a pull toward the bot's own move. With `hide` (default) the bot's own ranking,
inking, effect choices and the hard rules also see a redealt copy, so nothing reads hidden cards. The
opponent's decklist is taken as known unless `infer` is set. Every redeal goes through `SearchPolicy::guess`
(trait `HandGuess`), the hook for a model of the opponent's likely hand.

`algo=mcts` (`src/bot/mcts.rs`) swaps the playouts for a tree over both players' moves: the same root (sequential
halving over the bot's top moves), then PUCT below it with the bot's instincts as priors, a short playout and the
value model at each new leaf. It ties the flat search head to head so far, so it is opt-in
(results/rust/mcts.md).

`lines=true` (`src/bot/lines.rs`, opt-in) adds turn lines: a planner walks this turn's plays a few moves deep and
offers every line that swings the board by more than its moves do one at a time (a set-up move, then its payoff:
Malicious, Mean, and Scary before To Wither a Flower, a cheap character before GOT YOU NOW). The search plays the
whole line in that candidate's rollouts, keeps the line's cards out of the inkwell (`hold`: how many more ink ahead
it looks, default 2), and inks when the ink is what brings a line online. No card names are read. Control decks
with `mooo+search:lines=true`: 26.8% vs 20.6%, +6.2 ± 4.4 over 384 paired games (results/control-audit/README.md).
`src/bot/control.rs` holds the arithmetic it shares with the audit tool (`control_audit`): who banishes whom, the
lore a board threatens, what a character on the table is worth.

Who may search is set per bot in `src/bot/roster.rs`. A bot name can switch it:

| Name | Plays |
|---|---|
| `mooo`, `cody`, `matt` | the bot as before (no search; still identical to Python) |
| `mooo+search` | MOOO with the search, `roster::default_search` settings |
| `mooo+search:depth=3,sims=36,leaf=learned` or `mooo+search:{"depth":3}` | with these `SearchConfig` fields changed |
| `mooo+search:lines=true` | MOOO with the search and turn lines |
| `mooo+search:algo=mcts` | MOOO with the tree search (`iters=100,leaf_turns=2` by default) |
| `zach` | MOOO + search (`roster::zach_search`) |
| `zach-search` | ZACH without search (= MOOO) |

A bot with `allow_search: false` refuses `+search`. To give a new bot the search, implement `Searchable` for it
and add it to `roster::spec`. Every runner that builds bots through the roster (`games`, `league`,
`search_league`) takes these names.

```sh
rust/target/release/search_league --player 'mooo+search:depth=3' --opp cody,matt,mooo --games 192   # vs the bots
rust/target/release/league --games 504 --seed 110000 --zach '{"depth":3}'                             # random-deck league
```

## Turn planner (any bot)

(Not the plan-level search, `src/bot/plan.rs` / `+search:plan=...`, which picks goals for the next turns.)

`src/bot/turnplan.rs` finds a good order for the rest of the turn. Like the search it is a layer: `TurnPlanPolicy` wraps any
`Searchable` bot. At each move with a real choice (after the bot's own ink decision, the move filters and the hard
rules) it beam-searches sequences of our own moves this turn on a redealt copy, scores every prefix by the position
right after ending the turn there (`search::leaf_value`, the value model by default), and plays the first move of the
best line, unless it beats the bot's own first move by less than `margin` (0.03 chance to win). It never ends the turn
earlier than the bot would (`no_end`). About 5 ms a decision. Under the search, the planned move becomes the bot's top
instinct, which the rollouts then check.

**On by default (2026-12-10)** for every bot that doesn't search, except the `-v4` bots; off under the search, where
it added nothing. `mooo-turnplan` is MOOO without it.

| Name | Plays |
|---|---|
| `mooo` | MOOO with the planner (`TurnPlanConfig` defaults) |
| `mooo-turnplan` | MOOO without the planner |
| `mooo+turnplan:beam=16,margin=0.05` | with these `TurnPlanConfig` fields changed (or JSON) |
| `mooo+turnplan+search` | the planner, then the search on top |

Held-out results (seed 9001, 1,200 games against each of CODY, MATT, MOOO): MOOO 53.4% -> 61.4%, MATT 50.4% -> 60.3%,
CODY 46.1% -> 59.8%, for 0.14 s a game instead of 0.03. See results/turnplan.

## Lore race and lethal calculator (any bot, opt-in)

`src/bot/race.rs` answers three questions fast enough to ask on every move:

- `race::clock(g, p)`: each side's lore after its next questing turn with what is in play (played out on a copy),
  its lore per turn after that, the turns it needs to reach 20, and who gets there first counting the turn order
  (`Race::margin`, in half-turns). A feature for any model; at the start of a turn a margin of +1 won 63% of
  bot games and -1 won 43%.
- `race::find_lethal(g, p, cfg)`: a bounded search (400 positions, 4 moves before questing out, 0.5 ms a move on
  average) for a line that wins this turn with any moves: songs, actions, "when played" lore, shifting onto a dry
  character, abilities, moves, one ink, then questing with everything. A line is trusted only if it also wins on
  two copies with our deck reshuffled and the opponent's hand redealt. It finds every win the quest-only hard
  rule finds (tests/race.rs).
- `race::leaf_override(h, p)`: a search leaf where the player about to move quests to 20 with the board alone is
  scored 1 / 0 instead of the value model's guess.

Switches: bot names ending `-race` (or `-lethal`) use the lethal finder before the hard rules; with `+search`
they also set `SearchConfig::race` (root lethal + leaf override), which `mooo+search:race=true` sets alone.
`-race@W` adds the race nudge (`race::race_bonus`, quest harder when ahead, hit questers when behind) at weight W.
`race_probe` prints how often the finder beats the quest-only rule and how well the clock predicts the winner.
Results (results/race/README.md): no measurable win-rate change. Plain bots: finder +0.0, nudge -0.3 to -2.9 points; search with `race=true` 66.5% vs 66.5% over 576 paired games. Off by default.

## Deep principles (on by default)

`src/bot/deep.rs`: five soft pieces about time, a weight each, on at weight 1 for every roster bot except the
`-v4` Python-parity bots (Hayden's call, 2026-12-10): `hand` (answers and wipes the
opponent could hold, read from card text and their unseen cards as one pool), `safe` (full and safe lore rates:
pinned questers), `par` (the option value of a held answer), `role` (the long-game edge of the matchup) and `engine`
(what a character's text keeps doing, priced inside `evaluate`). `mooo-nodeep` turns them off,
`mooo-deep@hand;par` keeps only those, `mooo-deep@hand=4;engine=2` sets weights; with `+search` the leaves add
`leaf_deep` x `deep::position` (the rollout bots play without the pieces).

Results (results/deep-principles/README.md): no measurable win-rate change (54.4% vs 54.1% over 17,280 games, all
five on), and the position terms add nothing to the value model's prediction on 146,000 positions. On by default
anyway: the pieces are sound Lorcana and cost nothing, and the sim's bots may not yet punish what they prevent.

## Use

```sh
cd rust && cargo build --release
python tools/gen_cards.py                         # after card/deck changes in lorcana/
rust/target/release/bench porfiry amber-steel-worlds 20000 1
rust/target/release/bottrace cody matt porfiry amber-steel-worlds 1 10      # bot-vs-bot games, one trace line per decision
rust/target/release/replays data/replays --out data/human-rs [--queue S14] [--no-sim]
rust/target/release/games --threads 8 < jobs.jsonl > results.jsonl            # bot games for lorcana/rust.py
rust/target/release/circle --out data/circle --secs 300 --threads 4   # circle of life: MOOO vs CODY/MATT -> human-model training rows
rust/target/release/control_audit --hero mooo+search:lines=true --deck circle-of-life-worlds --games 40   # what a bot does with each card (results/control-audit)
rust/target/release/gamelog mooo+search mooo circle-of-life-worlds amber-steel-worlds 11 1                # a game log with card names
rust/target/release/advise < requests.jsonl       # the overlay's whole /advise answer (rust/src/overlay; advisor/advise.py keeps it running)
```

Bot names: `cody`, `matt`, `mooo` play on the v5 human move model (the default since 2026-12-10, results/policy-v5;
`-v5` names the same, `-v5fast` its no-simulation version); `cody-v4`, `matt-v4`, `mooo-v4` are the Python bots on
the v4 model, move for move; `mimic` samples straight from v5. Because of the default, the bot tools' Rust games no
longer equal `LORCANA_ENGINE=python`'s (which has only the v4 bots).

`replays` reads every `*.replay.gz` under the folder (and any `match-history.json` there) and writes
`games.jsonl` and `decisions.jsonl` in the same format as `python tools/human_games.py` (replays only: live
overlay logs and `report.md` are not ported). Without `--out` it prints one JSON line per replay.

## Parity checks (run from the repo root after `cargo build --release`)

`rust/parity/ci.sh` runs the rules fuzzer, the engine check on nine deck pairs and the bot check on five in about
two minutes; CI runs it on every pull request (`.github/workflows/tests.yml`, job `engine`).

| Check | Command | Compares |
|---|---|---|
| Engine + cards | `python rust/parity/check.py --games 200 --deck-a <deck> --deck-b <deck>` (any named deck, or a `pools.py` spec) | full state at every decision, legal actions in order, every ability choice, result |
| Card pools | `python rust/parity/pools.py handwritten\|generic\|custom\|core\|legacy` | prints 60-card decks that together hold every card of the pool, 4 copies each, for `check.py` |
| Bot evaluation | `python rust/parity/py_botprobe.py ...` vs `botprobe` | `evaluate`, learned model and combo value, to the last bit |
| Bots | `python rust/parity/py_bots.py <bot-a> <bot-b> <deck-a> <deck-b> <seed> <n>` vs `bottrace <bot-a>-v4 <bot-b>-v4 ...` | every decision of bot-vs-bot games (numpy kernels swapped for plain loops; `--numpy` keeps numpy) |
| Replays | `python rust/parity/py_replays.py data/replays > py.jsonl`, `rust/target/release/replays data/replays > rs.jsonl`, `python rust/parity/diff_replays.py py.jsonl rs.jsonl` | every game record and every decision: the state, the move and the sim check's status, detail and mapping problems |

## Rules invariants and move judge (`rulecheck`)

`src/bin/rulecheck.rs` plays games and re-derives, at every decision, what the rules demand of the state and of
the moves on offer (zones, lethal damage, drying, exerted-only challenges, Evasive, Bodyguard, Reckless, Ward on
choices, one ink a turn). Mode `plays` also flags moves nobody makes on purpose (an action card that changes
nothing, the winning quests left on the table). It prints each kind of violation with a count and the first
example, and exits 1 if there is any. Run it after a rule or card change; the findings of the first run are in
results/engine-audit.

```sh
rust/target/release/rulecheck random 1 40000                        # random piles of every Core card, random play (30 s)
rust/target/release/rulecheck plays 1000 900 proven mooo,matt,cody  # bots on the proven decks, moves judged (4 min)
```

## Results (2026-12-09, cloud container, CPython 3.13)

- **Engine and cards:** identical on all 361 pairings of the 19 named decks and on pools covering every
  hand-written, text-parsed, custom, Core and legacy card.
- **Bots:** CODY, MATT and MOOO identical on all 361 deck pairings (29,396 decisions); 20 of 20 games also
  identical with real numpy.
- **Replays:** 50 of 50 sample replays identical (4,111 moves; Python's checks: 2,920 ok, 168 diverged, 25
  illegal, 998 skipped), and the same `games.jsonl` / `decisions.jsonl` as `tools/human_games.py`.
- **Speed (1 core):** random full games ~43x faster (208/s vs 9,100/s, Porfiry vs Amber/Steel); bot games
  ~18x (10 CODY vs MATT games: 6.7 s vs 0.37 s); replays ~6x (50 replays with the sim check: 12.4 s vs
  2.0 s; about half of what's left is unzipping and parsing the JSON).

- **Full replay check (2026-12-10, Hayden's PC):** all of his duels.ink replays, 8,450 games and 668,020 moves.
  The first run found 22 games (28 moves) that differed, all Mulan cards; both engines were fixed (old
  printings that alias an alias now resolve fully in Python, and Triple Shot no longer damages a location).
  The re-check after the fix: 8,450 of 8,450 games and 668,020 of 668,020 moves identical (Python 1,702 s,
  Rust 196 s). The alias fix also lifted Python's sim-check "ok" moves from 471,134 to 476,631.
- **Tools switched (2026-12-10):** `bot_league`, `deck_league`, `random_league --no-reveal`, `bot_tournament` and
  `human_games` give byte-identical output with `LORCANA_ENGINE=python` and with Rust.

## Card-text roadmap in Rust (2026-12-11)

The Python roadmap steps that change play are ported, with parity holding:

- **Typed decisions** (`src/decision.rs`, `lorcana/decision.py`): `AskInfo` carries the decision's overrides
  (`effect`, `changes` of a stat change, `polarity`, `default`). The greedy bots use them as Python does: buff
  targets by what the change does (`buff_target`), a polarity-based answer for any kind without a handler
  (`choose_by_polarity`), forced bounces.
- **Hoisted choices**: the ~45 choices hand-written cards made by a fixed rule are asked (`kit::decide`,
  `decide_yes`, `decide_name`) with the rule's answer as `default`. Policies without `typed_decisions()` (random
  play, the quiet look-ahead stand-ins) get the default without being asked; `HumanPolicy` and `SimPolicy` answer
  them (`Greedy::hoisted`: the default, or Sulley's FEARSOME GLARE when Rush wins a challenge). Wrappers forward
  `typed_decisions`, `has_decide` and `has_prefer`.
- **The bag** (`generic::bagged`, `trigger`, `resolve_bag`): every trigger hook collects its triggers and resolves
  them when the outermost hook ends, the active player's first, in the order they choose (ask kind `order`, options
  the entries' ids, default the first raised), with a state check after each.
- **Parser triggers and riders**: `ev:` triggers with a "self" / "here" / "own" / "opp" filter (`ev_ok`),
  `unsupported` rider nodes (skipped), and the 24 overrides retired in `custom.RETIRED` all come through
  `data/abilities.json` (`python rust/tools/gen_abilities.py`).

DEVEN's features (roadmap steps 7-8) are ported too, see the next section.

Checked: the CI set (`parity/ci.sh`), engine parity on all 441 pairings of the 21 named decks (10 games each) and on
the 262 pools that hold every hand-written, text-parsed, custom, Core and legacy card (40 games each), all
identical. Bots (`mooo` vs `cody`, 2 games a pairing): 335 of 441 pairings identical; the other 106 already
differed before the roadmap merge (pre-merge Python vs pre-merge Rust diverge on the same pairings), nearly all with
one of the three Emerald/Ruby decks.

## DEVEN's card-text features (2026-12-11)

Python's DEVEN (`lorcana/bots.py` "deven") is Optimus plus the roadmap's bot features. Rust has no Optimus, so the
features are ported into the greedy core every Rust bot shares, and any bot can switch them on:

- **IR tags** (`src/bot/irtags.rs`, `data/ir_tags.json` from `python rust/tools/gen_ir_tags.py`): each card's
  `ir.tags(ir.card_ir(id))` in Python's order, so the sums below add the same floats in the same order. CI fails
  when the JSON is stale. `irtags::ir_dense` is `encode.ir_dense` (summed tag vectors of my hand, my board, their
  board), for a net that opts in.
- **Ability value** (`W["c_abil"]`, `BotConfig.c_abil`): `ability_value` added to a character's board value in
  `char_value`, `char_value_static` and `evaluate`. **IR keep value** (`W["tag_keep"]`, `BotConfig.tag_keep`):
  `tag_keep_value` as the keep bonus of a card that KEY_CARDS and COMBO_PARTNERS don't list. The weights are per
  thread and in force only while the bot decides (`irtags::with_w`, Python `_with_w`), so a copy's stand-in policy
  and the opponent still evaluate with 0.
- **search_targets** (`Greedy::search_decision`, `BotConfig.search_targets`): a single-card target pick of a generic
  effect is answered by replaying that effect on a copy once per candidate (best 4 by the polarity prior) with
  `Answer` stand-ins and keeping the best evaluation. Boost targets are left out. The engine records the effect
  being resolved (`Game::cur_call`) only in games where a policy says `tracks_calls()` (wrappers forward it), so
  other games pay nothing.
- **may_rollout** (`Greedy::may_choice`, `BotConfig.may_rollout`): inside a look-ahead copy a "you may" is tried both
  ways too, one level deep (`Greedy::in_may`).

Bot names: `<bot>-deven` is any bot with all four on (`human::deven`: c_abil 0.25, tag_keep 1, as Python's DEVEN on
main); `deven` is MOOO's instincts under the roster search (`default_search`) with them; `+cfg:c_abil=0` etc. change
them (PR #237 sets Python's DEVEN to c_abil 0). `mooo-deven-v4` is the parity check's DEVEN: Python
`HumanPolicy` with the MOOO settings plus DEVEN's `w` and `feat`.

Checked (bot parity, `py_bots.py` vs `bottrace`): `mooo-deven` mirrors on 21 named-deck pairings (4 games each),
`mooo-deven` vs CODY and MATT on 21 more (6 games each), and mirrors on the 87 Core and hand-written card pools (3
games each): all identical except 4 pools where plain MOOO differs the same way. Emerald/Ruby decks need
`bottrace "mooo-deven-v4+cfg:er_line=0" ...`: the Rust bots play the Emerald/Ruby combo line (`bot/erline.rs`) by
default and Python has no such line, which is also why plain MOOO vs CODY differs on those decks. A DEVEN game
answers the same effect choices by search as Python (18 in the `tests/deven.rs` games). Speed: `mooo-deven` plays a
game in well under 0.1 s, `deven` (with search) in about 13 s, against about 40 s per game for Python's DEVEN.

## Python quirks copied for parity

- `g.ask(...) or opts[0]` treats a pick of uid 0 as "no pick" (Elisa Maza, Mickey Expedition Leader, Goliath,
  Good Aim, ...).
- The replay check's retry of other choices logs each question's option list, and `generic.pick` later removes
  the pick from that same list, so the retries see one option fewer (`Policy::options_shrunk`).
- In `sim_check`, a card placed into a hidden hand rebinds `hidden`, so cards milled from an unknown deck stop
  counting as wildcards for that move.

Not ported: `matchup.adjust` (colour-revealed mulligan tweak, off by default), the live overlay logs half of
`tools/human_games.py` and its `report.md`.

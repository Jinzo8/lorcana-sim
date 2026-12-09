# lorcana (Rust port of the rules engine)

A Rust port of `lorcana/engine.py` + `lorcana/abilities.py`, started as a trial (2026-12-09) to measure
whether a full port is worth it. It plays **Porfiry vs Amber/Steel (Worlds #6)** exactly like the Python
engine: same seeds give the same shuffles, the same legal actions in the same order, the same ability
choices and the same final state.

## Layout

| Rust | Python it mirrors | What |
|---|---|---|
| `src/rng.rs` | `random.Random` | bit-exact CPython Mersenne Twister (seeding, `getrandbits`, `_randbelow`, `shuffle`, `random`) |
| `src/cards.rs`, `src/cards_gen.rs` | `lorcana/cards.py`, `decks.py` | card defs; `cards_gen.rs` is **generated** by `tools/gen_cards.py` |
| `src/game.rs` | `lorcana/engine.py` | state, zone moves, legal actions, turn flow, challenges |
| `src/abilities.rs` | `lorcana/abilities.py` | hand-written abilities and keywords (the 36 cards of the two decks) |
| `src/policy.rs` | policies in `ai.py` / `mcts.py` | `Policy` trait the engine asks; `RandomPolicy` |
| `src/trace.rs` | `parity/py_trace.py:dump` | state snapshot used by the parity check |
| `parity/` | | parity harness and Python-side benchmark |

Function names follow the Python files so the two can be read side by side. `NOT PORTED` marks engine
features whose cards are not in the pool yet (locations, items, boost, Duo/Combo/Temporary Shift, Sing
Together, auras, engine events, generic/parsed abilities). `PY_QUIRK` marks Python behaviour copied on
purpose so parity holds (e.g. `ask(...) or opts[0]` treating uid 0 as "no pick").

## Use

```sh
cd rust && cargo build --release
python tools/gen_cards.py porfiry amber-steel-worlds   # after card/deck changes (run from rust/ or repo root)
cd .. && python rust/parity/check.py --games 2000      # Rust vs Python, decision by decision
rust/target/release/bench porfiry amber-steel-worlds 20000 1
python rust/parity/py_bench.py porfiry amber-steel-worlds 2000
```

`check.py` plays seeded games with a uniform-random policy on both engines (its Python twin is
`parity/py_trace.py:ParityRandom`) and compares the full trace: state at every decision (zones in order,
exerted/damage, computed strength/willpower/lore, lore, ink drops, discounts), the legal action list,
every ability choice, and the result. It prints the first diverging line.

## Trial results (2026-12-09, 1 core of the cloud container, CPython 3.13)

- Parity: 5,100 games identical (3,000 + 2,000 Porfiry vs Amber/Steel, 500 with seats swapped, 300 each
  mirror), ~490k action decisions and ~70k ability choices. A one-character mutation (Gaston's 5 strength
  threshold to 4) is caught at game 48.
- Random full games: Python 208 games/s, Rust 9,100 games/s on one core (**~43x**), 35,000/s on 4 threads.
- `legal_actions` mid-game: Python 10.4 us, Rust 0.08 us (~125x). State copy: Python `clone()` ~6 us,
  Rust ~1 us (seeding a CPython-compatible RNG costs ~8 us, so playouts should use a cheaper RNG).

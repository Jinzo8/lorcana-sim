# PyPy vs CPython benchmark (2026-12-07)

120 games, Porfiry going second vs Amber/Steel, look-ahead AI defaults, seed 3, 4 worker processes.

| Run | Time | Porfiry wins |
| --- | --- | --- |
| CPython 3.13, old code | 131 s | 34 / 120 |
| CPython 3.13, new code | 123 s | 35 / 120 |
| PyPy 7.3.15 (Python 3.9), new code | 130 s | 35 / 120 |

- PyPy is not faster for this sim, so CPython stays the default. Before the copy fixes PyPy was about 35% slower.
- New code gives identical games on CPython and PyPy (120/120). It differs from the old code in 9/120 games
  because the old mulligan put cards on the bottom in set order, which is not stable across Python builds.
- Only PyPy 7.3.15 (Debian/Ubuntu apt) could be installed here; a newer PyPy may do somewhat better.

## Follow-up: faster look-ahead (same games)

The look-ahead copied every card it only looked at (copy-on-write triggered on reads). Read-only checks
(willpower, strength, lore, evaluation, state checks) now read cards without copying, and the hottest
checks skip work that can't apply. Same 120 seeds: **97 s** (was 125 s on PR code, 131 s on the original),
and all 120 games are identical, as are 40 Porfiry vs Circle of Life games (`feat: all`, both sides).
File: `cpython-fast-readpath.jsonl`.

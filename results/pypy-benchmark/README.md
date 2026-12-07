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

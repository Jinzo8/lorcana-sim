"""Random-playout throughput of the Python engine, same games as rust/src/bin/bench.rs.
Usage (from the repo root): python rust/parity/py_bench.py [deck-a] [deck-b] [n-games]"""
import os
import sys
import time

sys.path.insert(0, os.path.dirname(__file__))
from py_trace import play  # noqa: E402


def main():
    a = sys.argv[1] if len(sys.argv) > 1 else "porfiry"
    b = sys.argv[2] if len(sys.argv) > 2 else "amber-steel-worlds"
    n = int(sys.argv[3]) if len(sys.argv) > 3 else 2000
    t0 = time.perf_counter()
    turns, wins = 0, [0, 0, 0]
    for s in range(1, n + 1):
        g, w = play(a, b, s)
        turns += g.turn
        wins[2 if w is None else w] += 1
    dt = time.perf_counter() - t0
    print(f"python: {n} random games in {dt:.2f}s = {n / dt:.0f} games/s ({dt * 1e6 / n:.0f} us/game), "
          f"avg {turns / n:.1f} turns, wins {wins}")


if __name__ == "__main__":
    main()

"""Parity check: run the same seeded random games on the Python and Rust engines and compare the traces
(full state + legal actions at every decision, every ability choice, final state and result).

Usage (from the repo root, after `cargo build --release` in rust/):
    python rust/parity/check.py [--games 2000] [--seed 1] [--deck-a porfiry] [--deck-b amber-steel-worlds]
Exits 1 and prints the first diverging line if the engines disagree.
"""
import argparse
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
BIN = os.path.join(ROOT, "rust", "target", "release", "trace")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--games", type=int, default=2000)
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--deck-a", default="porfiry")
    ap.add_argument("--deck-b", default="amber-steel-worlds")
    args = ap.parse_args()
    cmd = [args.deck_a, args.deck_b, str(args.seed), str(args.games)]
    py = subprocess.run([sys.executable, os.path.join(HERE, "py_trace.py")] + cmd, capture_output=True, text=True,
                        cwd=ROOT, check=True).stdout.splitlines()
    rs = subprocess.run([BIN] + cmd, capture_output=True, text=True, check=True).stdout.splitlines()
    game = None
    for i, (a, b) in enumerate(zip(py, rs)):
        if a.startswith("GAME"):
            game = a
        if a != b:
            print(f"DIVERGED at line {i + 1} ({game}):\n  python: {a}\n  rust:   {b}")
            print("context (python):\n    " + "\n    ".join(py[max(0, i - 4):i]))
            sys.exit(1)
    if len(py) != len(rs):
        print(f"DIVERGED: python wrote {len(py)} lines, rust {len(rs)}")
        sys.exit(1)
    results = sum(1 for x in py if x.startswith("RESULT"))
    decisions = sum(1 for x in py if x.startswith("  acts"))
    asks = sum(1 for x in py if x.startswith("  ask"))
    print(f"IDENTICAL: {results} games, {decisions} action decisions, {asks} ability choices, {len(py)} trace lines")


if __name__ == "__main__":
    main()

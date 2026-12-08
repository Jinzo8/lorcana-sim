"""Paired comparison of two swap_sim.py runs on the same seeds (an Optimus variant vs the baseline).
python tools/swap_compare.py results/swap/screen-base.jsonl results/swap/screen-x.jsonl [more variants...]"""
import math, os, sys
from collections import defaultdict
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from swap_sim import load


def blocks(path):
    by = defaultdict(list)
    for r in load(path):
        by[r["seed"]].append(r)
    return {s: sum(r["winner"] == "optimus" for r in b) / 4 for s, b in by.items() if len(b) == 4}


base = blocks(sys.argv[1])
for path in sys.argv[2:]:
    var = blocks(path)
    common = sorted(set(base) & set(var))
    d = [var[s] - base[s] for s in common]
    n = len(d)
    m = sum(d) / n
    sd = math.sqrt(sum((x - m) ** 2 for x in d) / (n - 1))
    vb = sum(var[s] for s in common) / n
    bb = sum(base[s] for s in common) / n
    print(f"{os.path.basename(path)}: Optimus {100*vb:.1f}% vs baseline {100*bb:.1f}% on the same {n} blocks, "
          f"difference {100*m:+.1f} ± {100*1.96*sd/math.sqrt(n):.1f} points")

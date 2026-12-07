"""Paired comparison of AI arms from skills.py output: win points vs baseline, overall and per deck.
Usage: python analyze_predict.py results/predict/round2.jsonl"""
import json
import math
import sys
from collections import defaultdict

rs = [json.loads(l) for l in open(sys.argv[1])]
key = lambda r: (r["deck"], r["opp"], r["seed"], r["first"])
by = defaultdict(dict)
for r in rs:
    by[key(r)][r["arm"]] = 1.0 if r["winner"] == 0 else 0.0
arms = sorted({r["arm"] for r in rs} - {"baseline"})
print(f"{'arm':14s} {'deck':24s} {'n':>4s} {'arm %':>6s} {'base %':>6s} {'diff':>6s} {'95% ±':>6s}")
for arm in arms:
    rows = defaultdict(list)
    for k, d in by.items():
        if arm in d and "baseline" in d:
            rows[k[0]].append((d[arm], d["baseline"]))
            rows["ALL"].append((d[arm], d["baseline"]))
    for deck in sorted(rows, key=lambda x: (x != "ALL", x)):
        v = rows[deck]
        n = len(v)
        diffs = [a - b for a, b in v]
        m = sum(diffs) / n
        sd = math.sqrt(sum((x - m) ** 2 for x in diffs) / max(1, n - 1))
        print(f"{arm:14s} {deck:24s} {n:4d} {100*sum(a for a,_ in v)/n:6.1f} {100*sum(b for _,b in v)/n:6.1f} "
              f"{100*m:+6.1f} {196*sd/math.sqrt(n):6.1f}")

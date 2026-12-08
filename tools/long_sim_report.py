"""Summarize tools/long_sim.py results: python tools/long_sim_report.py results/long-sim-500/*.jsonl"""
import json, math, sys
from collections import defaultdict


def ci(xs):
    n = len(xs); m = sum(xs) / n
    v = sum((x - m) ** 2 for x in xs) / (n - 1) if n > 1 else float("nan")
    return m, 1.96 * math.sqrt(v / n)


for path in sys.argv[1:]:
    r = [json.loads(x) for x in open(path) if x.strip()]
    blocks = defaultdict(list)
    for x in r:
        blocks[x["block"]].append(x["score"])
    full = [sum(v) / 4 for v in blocks.values() if len(v) == 4]
    m, h = ci(full)
    w = sum(x["score"] == 1 for x in r); l = sum(x["score"] == 0 for x in r)
    print(f"## {path}\nNew AI scores {100*m:.1f}% +/- {100*h:.1f} (paired over {len(full)} blocks), {w} wins, {l} losses, "
          f"{len(r)-w-l} draws, {len(r)} games, avg {sum(x['turns'] for x in r)/len(r):.1f} turns, "
          f"{sum(x['secs'] for x in r)/len(r):.1f}s per game")
    sp = [x["score"] for x in r if x["new_first"]]; sd = [x["score"] for x in r if not x["new_first"]]
    print(f"  new on the play {100*sum(sp)/len(sp):.1f}% ({len(sp)}), on the draw {100*sum(sd)/len(sd):.1f}% ({len(sd)})")
    bw = sum(1 for v in full if v > .5); bl = sum(1 for v in full if v < .5)
    print(f"  blocks won by new {bw}, by old {bl}, split {len(full)-bw-bl}")
    by = defaultdict(list)
    for x in r:
        by[x["new_deck"]].append(x["score"])
    print("  by the new AI's deck: " + ", ".join(f"{d} {100*sum(v)/len(v):.0f}% ({len(v)})" for d, v in sorted(by.items())))
    print()

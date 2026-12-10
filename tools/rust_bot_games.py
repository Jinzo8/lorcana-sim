"""Bot games on the Rust engine with batch.py's seeds (seed*100000+i, first alternates, policy seeds seed*31+1/2).
usage: python tools/rust_bot_games.py botA botB deckA deckB n out.jsonl [principles-weight-A|- principles-weight-B|-]"""
import sys, json, time
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from lorcana import rust
a, b, da, db, n, out = sys.argv[1:7]; n = int(n)
w = [float(x) if x != "-" else None for x in sys.argv[7:9]] if len(sys.argv) > 7 else None
jobs = []
for i in range(n):
    s = 1209 * 100000 + i
    j = rust.job([a, b], [s * 31 + 1, s * 31 + 2], [da, db], s, i % 2)
    if w: j["principles"] = w
    jobs.append(j)
rows = [None] * n
t = time.time()
for i, r in rust.play(jobs, threads=4):
    rows[i] = {"seed": jobs[i]["seed"], "first": jobs[i]["first"], "winner": r["winner"], "turns": r["turn"],
               "lore": r["lore"], "turn_stats": r["turn_stats"], "mull": r["mull"]}
with open(out, "w") as f:
    for r in rows: f.write(json.dumps(r) + "\n")
wr = sum(r["winner"] == 0 for r in rows) / n
f0 = [r for r in rows if r["first"] == 0]; f1 = [r for r in rows if r["first"] == 1]
print(f"{a} ({da}) vs {b} ({db}) w={w}: {n} games {time.time()-t:.0f}s  A {100*wr:.1f}% ±{196*(wr*(1-wr)/n)**.5:.1f}  "
      f"A first {100*sum(r['winner']==0 for r in f0)/len(f0):.0f}% second {100*sum(r['winner']==0 for r in f1)/len(f1):.0f}%")

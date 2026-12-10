"""MATT vs MATT on the Rust engine with batch.py's seeds (seed*100000+i, first alternates, policy seeds seed*31+1/2).
Usage: python tools/matt_baseline_rust.py <deck-a> <deck-b> <n> <out.jsonl>"""
import sys, json
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from lorcana import rust
a, b, n, out = sys.argv[1], sys.argv[2], int(sys.argv[3]), sys.argv[4]
jobs = [rust.job(["matt","matt"], [s*31+1, s*31+2], [a,b], s, i%2) for i,s in ((i,1209*100000+i) for i in range(n))]
rows = [None]*n
for i, r in rust.play(jobs, threads=1):
    rows[i] = {"seed": jobs[i]["seed"], "first": jobs[i]["first"], "winner": r["winner"], "turns": r["turn"], "lore": r["lore"]}
with open(out, "w") as f:
    for r in rows: f.write(json.dumps(r)+"\n")
w = sum(r["winner"]==0 for r in rows)/n
print(a, "vs", b, "MATT vs MATT", n, f"A win {100*w:.1f}%")

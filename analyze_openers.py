"""Win rate by opening-hand card, from games where the player kept its first 7 cards.

python analyze_openers.py results/mulligan-keep7-porfiry-vs-amber-steel.jsonl
"""
import json, math, sys
from collections import defaultdict
from lorcana.cards import CARDS

rows = [json.loads(l) for l in open(sys.argv[1])]
n = len(rows)
base = sum(r["winner"] == 0 for r in rows) / n
print(f"{n} games, overall win rate {100*base:.1f}%")
# per card: win rate when at least one copy is in the opening 7 vs none
have = defaultdict(lambda: [0, 0]); without = defaultdict(lambda: [0, 0])
cards = {c for r in rows for c in r["opening"][0]["dealt"]}
for r in rows:
    w = r["winner"] == 0
    hand = set(r["opening"][0]["dealt"])
    for c in cards:
        t = have[c] if c in hand else without[c]
        t[0] += w; t[1] += 1
out = []
for c in cards:
    a, b = have[c], without[c]
    pa, pb = a[0] / a[1], b[0] / max(1, b[1])
    se = math.sqrt(pa * (1 - pa) / a[1] + pb * (1 - pb) / max(1, b[1]))
    out.append((pa - pb, c, pa, pb, a[1], se))
for d, c, pa, pb, k, se in sorted(out, reverse=True):
    print(f"{CARDS[c].full_name:42s} in opener {100*pa:5.1f}%  not {100*pb:5.1f}%  diff {100*d:+5.1f} +/- {196*se:.1f}  (n={k})")
# by inkable count and by number of cheap plays
def bucket(key):
    t = defaultdict(lambda: [0, 0])
    for r in rows:
        k = key(r["opening"][0]["dealt"]); t[k][0] += r["winner"] == 0; t[k][1] += 1
    return sorted(t.items())
print("\nby inkable cards in opening 7:")
for k, (w, m) in bucket(lambda h: sum(CARDS[c].inkable for c in h)):
    print(f"  {k}: {100*w/m:5.1f}% (n={m})")
print("\nby cards costing 1-2 in opening 7:")
for k, (w, m) in bucket(lambda h: sum(CARDS[c].cost <= 2 for c in h)):
    print(f"  {k}: {100*w/m:5.1f}% (n={m})")
print("\nby going first/second:")
for f in (0, 1):
    s = [r for r in rows if r["first"] == f]
    print(f"  {'first' if f == 0 else 'second'}: {100*sum(r['winner']==0 for r in s)/len(s):.1f}% (n={len(s)})")

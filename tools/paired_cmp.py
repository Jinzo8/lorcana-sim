import json, sys, collections, math
def load(f):
    return {r['game']: r for r in map(json.loads, open(f))}
a, b = load(sys.argv[1]), load(sys.argv[2])
common = sorted(set(a) & set(b))
win = lambda r: 1.0 if r['winner'] == r['seat'] else (0.5 if r['winner'] is None else 0.0)
d = [win(b[g]) - win(a[g]) for g in common]
m = sum(d) / len(d); sd = math.sqrt(sum((x - m) ** 2 for x in d) / (len(d) - 1)) / math.sqrt(len(d))
print(f"B - A: {100*m:+.1f} ± {100*sd:.1f} pts over {len(d)} paired games (A {100*sum(win(a[g]) for g in common)/len(common):.1f}%, B {100*sum(win(b[g]) for g in common)/len(common):.1f}%)")
by = collections.defaultdict(list)
for g in common: by[b[g]['deck']].append(win(b[g]) - win(a[g]))
for k, v in sorted(by.items()): print(f"   {k:24s} {100*sum(v)/len(v):+6.1f}  (n={len(v)})")

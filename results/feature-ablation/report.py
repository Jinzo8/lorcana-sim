"""Leave-one-out tally: FULL vs each NO-<feature> entrant, pooled over every deck file present (TAG.jsonl).
A NO-X score above 50% means the bot played better without X (X hurts); below 50% means X helps."""
import glob, json, math, os, collections
D = os.path.dirname(os.path.abspath(__file__))
tot = collections.defaultdict(lambda: [0, 0]); per = collections.defaultdict(dict)
for f in sorted(glob.glob(os.path.join(D, '*.jsonl'))):
    tag = os.path.basename(f)[:-6]
    c = collections.defaultdict(lambda: [0, 0])
    for l in open(f):
        r = json.loads(l)
        if not r.get('winner'): continue
        other = [p for p in r['players'] if p != 'FULL'][0]
        c[other][0] += r['winner'] == other; c[other][1] += 1
    for k, (w, n) in c.items():
        tot[k][0] += w; tot[k][1] += n; per[k][tag] = f"{w}/{n}"
tags = sorted({t for v in per.values() for t in v})
print("| feature off | games | score without it | 95% | " + " | ".join(tags) + " |")
print("|---|---|---|---|" + "---|" * len(tags))
for k, (w, n) in sorted(tot.items(), key=lambda x: -x[1][0] / max(x[1][1], 1)):
    p = w / n; e = 196 * math.sqrt(p * (1 - p) / n)
    print(f"| {k} | {n} | {100*p:.1f}% | ±{e:.1f} | " + " | ".join(per[k].get(t, '') for t in tags) + " |")

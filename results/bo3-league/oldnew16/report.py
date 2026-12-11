"""Tally new-vs-old games: the 16-bot bracket (de.jsonl) and the per-deck mirror series (mirror-*.jsonl)."""
import glob, json, math, os, sys
D = os.path.dirname(os.path.abspath(__file__))
def side(n): return 'NEW' if n.startswith('NEW-') else 'OLD'
def ci(w, n): return 100 * 1.96 * math.sqrt(max(w * (n - w), 1) / n) / n if n else 0
def load(f): return [json.loads(l) for l in open(f) if l.strip()]
g = load(os.path.join(D, 'de.jsonl'))
cross = [x for x in g if side(x['players'][0]) != side(x['players'][1])]
nw = sum(side(x['winner'] or '') == 'NEW' for x in cross if x['winner'])
print(f"bracket: {len(g)} games, {len(cross)} new-vs-old, new won {nw} ({100*nw/len(cross):.0f}%)")
ms = {}
for x in cross:
    k = (x['match'],); ms.setdefault(x['match'], []).append(x)
mw = sum(sum(side(y['winner'] or '') == 'NEW' for y in v) * 2 > len(v) for v in ms.values())
print(f"bracket new-vs-old matches: new won {mw} of {len(ms)}")
tw = tn = 0; mtw = mtn = 0
print("| deck | new bot | old bot | matches (new-old) | games (new-old) | new game win % | new on play / on draw |")
print("|---|---|---|---|---|---|---|")
for f in sorted(glob.glob(os.path.join(D, 'mirror-*.jsonl'))):
    rows = load(f)
    if not rows: continue
    deck = os.path.basename(f)[7:-6]
    names = rows[0]['players']; new = [n for n in names if side(n) == 'NEW'][0]; old = [n for n in names if side(n) == 'OLD'][0]
    w = sum(r['winner'] == new for r in rows); n = sum(r['winner'] is not None for r in rows)
    m = {}
    for r in rows: m.setdefault(r['match'], []).append(r['winner'] == new)
    mwn = sum(sum(v) * 2 > len(v) for v in m.values())
    p = [r for r in rows if r['first'] == new and r['winner']]; dr = [r for r in rows if r['first'] != new and r['winner']]
    pw = sum(r['winner'] == new for r in p); dw = sum(r['winner'] == new for r in dr)
    print(f"| {deck} | {new[4:]} | {old.split('@')[0][4:]} | {mwn}-{len(m)-mwn} | {w}-{n-w} | {100*w/n:.0f}% ± {ci(w,n):.0f} | {pw}/{len(p)} , {dw}/{len(dr)} |")
    tw += w; tn += n; mtw += mwn; mtn += len(m)
if tn: print(f"\nmirror total: matches {mtw}-{mtn-mtw}, games {tw}-{tn-tw}, new {100*tw/tn:.1f}% ± {ci(tw,tn):.1f}")

"""Deck notes test tally: games won by NOTES-x / NONOTES-x against the shared opponents (OPP*), and head to head."""
import glob, json, math, os
D = os.path.dirname(os.path.abspath(__file__))
def ci(w, n): p = w / n; return 196 * math.sqrt(p * (1 - p) / n)
for t in ('col', 'er'):
    for who in ('NOTES', 'NONOTES'):
        f = os.path.join(D, f'{who}-{t}.jsonl')
        if not os.path.exists(f): continue
        me = f'{who}-{t}'; w = n = hw = hn = 0
        for l in open(f):
            r = json.loads(l)
            if not r['winner']: continue
            opp = [p for p in r['players'] if p != me][0]
            if opp.startswith('OPP'):
                n += 1; w += r['winner'] == me
            else:
                hn += 1; hw += r['winner'] == me
        print(f"{me:12} vs opponents {w}/{n} = {100*w/n:.1f}% ±{ci(w,n):.1f}   head-to-head {hw}/{hn}")

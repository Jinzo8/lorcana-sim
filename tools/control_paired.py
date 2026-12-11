"""Paired comparison of two `games` result files made by the same job list (same deals and bot seeds), hero win
rate per hero deck with a 95% interval on the paired difference: python tools/control_paired.py BASE.jsonl NEW.jsonl
Job ids are [hero deck, opposing deck, game number, hero seat]."""
import json,sys,collections,math
def load(f):
    d={}
    for l in open(f):
        r=json.loads(l)
        if 'error' in r: continue
        c,o,k,seat=r['id']; d[(c,o,k)]=(1.0 if r['winner']==seat else 0.5 if r['winner'] is None else 0.0, r['turn'])
    return d
A,B=load(sys.argv[1]),load(sys.argv[2])
keys=sorted(set(A)&set(B))
by=collections.defaultdict(list)
for k in keys:
    by[k[0]].append((A[k][0],B[k][0])); by['ALL'].append((A[k][0],B[k][0]))
for c,v in by.items():
    n=len(v); a=sum(x for x,_ in v)/n; b=sum(y for _,y in v)/n
    d=[y-x for x,y in v]; m=sum(d)/n; sd=(sum((x-m)**2 for x in d)/max(n-1,1))**.5
    print(f"{c:24s} n={n:4d} base {100*a:5.1f}%  new {100*b:5.1f}%  diff {100*m:+5.1f} ± {196*sd/math.sqrt(n):.1f}")

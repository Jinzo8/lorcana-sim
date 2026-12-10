"""Paired comparison of two `circle` runs on the same seeds: win rate difference with 95% error bars, overall,
by opponent bot and by opposing deck.  python tools/circle_paired.py A/games.jsonl B/games.jsonl
"""
import json, sys, collections as C, math
def load(f):
    d={}
    for l in open(f):
        g=json.loads(l); d[g["seed"]]=(g["winner"]==g["hero"], g["decks"][1-g["hero"]], g["bots"][1-g["hero"]])
    return d
a=load(sys.argv[1]); b=load(sys.argv[2])
S=sorted(set(a)&set(b)); print("paired games",len(S))
def rep(keyf):
    by=C.defaultdict(list)
    for s in S: by[keyf(s)].append(s)
    for k in sorted(by):
        ss=by[k]; x=[b[s][0]-a[s][0] for s in ss]; n=len(x); m=sum(x)/n; sd=math.sqrt(sum((v-m)**2 for v in x)/max(1,n-1))
        print(f"{str(k):24} n={n:6} A {100*sum(a[s][0] for s in ss)/n:5.1f} B {100*sum(b[s][0] for s in ss)/n:5.1f}  diff {100*m:+5.1f} ± {196*sd/math.sqrt(n):.1f}")
rep(lambda s:"all"); rep(lambda s:a[s][2]); rep(lambda s:a[s][1])

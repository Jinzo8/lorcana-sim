"""Calibration of the search's win chance on full-hand replays (tools/spectate_vs_bot.py --full-hand --scores).
python results/spectate-2026-12-11b/calib.py turns.jsonl games.jsonl
Fits p' = sigmoid(a * logit(p) + b) by logistic regression on (best candidate's win chance, did the mover win)."""
import json,sys,math,collections
G={json.loads(l)['game_id']:json.loads(l) for l in open(sys.argv[2])}
X=[]
for l in open(sys.argv[1]):
    t=json.loads(l); g=G[t['gid']]
    if 'scores' not in t or not t['scores'] or g['winner'] is None: continue
    best=max(s[2] for s in t['scores']); X.append((min(.995,max(.005,best)),int(g['winner']==t['seat']),(t['turn']+1)//2,t['gid']))
print('turns',len(X),'games',len({x[3] for x in X}),'mover won',sum(x[1] for x in X)/len(X))
bk=collections.defaultdict(lambda:[0,0,0.0])
for p,y,_,_ in X:
    b=min(9,int(p*10)); bk[b][0]+=1; bk[b][1]+=y; bk[b][2]+=p
for b in sorted(bk): n,w,s=bk[b]; print(f'  {b*10:3}-{b*10+10}%  n={n:4}  said {100*s/n:5.1f}%  won {100*w/n:5.1f}%')
lg=lambda p:math.log(p/(1-p)); sg=lambda z:1/(1+math.exp(-z))
def fit(D):
    a,b=1.0,0.0
    for _ in range(4000):
        ga=gb=0
        for p,y,_,_ in D:
            e=sg(a*lg(p)+b)-y; ga+=e*lg(p); gb+=e
        a-=0.5*ga/len(D); b-=0.5*gb/len(D)
    return a,b
def ll(D,a,b): return -sum(math.log(sg(a*lg(p)+b) if y else 1-sg(a*lg(p)+b)) for p,y,_,_ in D)/len(D)
a,b=fit(X); print(f'fit all: a={a:.3f} b={b:.3f}  logloss raw {ll(X,1,0):.4f} -> fit {ll(X,a,b):.4f}')
for lab,f in (('player turns 1-3',lambda t:t<=3),('4-6',lambda t:4<=t<=6),('7+',lambda t:t>=7)):
    D=[x for x in X if f(x[2])]
    if len(D)>50: a2,b2=fit(D); print(f'  {lab}: n={len(D)} a={a2:.3f} b={b2:.3f}')
# held-out check by game
gs=sorted({x[3] for x in X}); tr=[x for x in X if gs.index(x[3])%2==0]; te=[x for x in X if gs.index(x[3])%2==1]
a3,b3=fit(tr); print(f'held-out: fit on half a={a3:.3f} b={b3:.3f}; other half logloss raw {ll(te,1,0):.4f} -> {ll(te,a3,b3):.4f}')
for p in (.05,.2,.35,.5,.65,.8,.95): print(f'  shown {100*p:.0f}% -> calibrated {100*sg(a*lg(p)+b):.0f}%')

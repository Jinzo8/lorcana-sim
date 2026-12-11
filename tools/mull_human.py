"""What people keep and what wins: tools/duels_openers.py output -> the numbers in results/mulligan-model/README.md.

    python tools/mull_human.py openers.jsonl
"""
import sys
import numpy as np
import json, collections
C = {c['id']: c for c in json.load(open('rust/data/cards.json'))['cards']}
_D = json.load(open('rust/data/cards.json'))
DECKS = _D['decks']
A = _D['aliases']
def canon(i):
    seen=0
    while i in A and seen<5: i=A[i]; seen+=1
    return i
def load():
    out = []
    for l in open(sys.argv[1]):
        x = json.loads(l)
        if 'hand' not in x or not x.get('deck') or x['winner'] not in (1, 2) or x['why'] == 'pregame_timeout': continue
        if len(x['hand']) != 7: continue
        for k in ('hand','back','drew','deck'): x[k]=[canon(c) for c in x[k]]
        x['ev']=[[t,w,ty,[canon(c) for c in refs],co] for t,w,ty,refs,co in x['ev']]
        x['win'] = int(x['winner'] == x['me']); x['play'] = int(x['first'] == x['me'])
        kept = list(x['hand'])
        for b in x['back']:
            if b in kept: kept.remove(b)
        x['kept'] = kept; x['final'] = kept + x['drew']
        cols = collections.Counter()
        for c in x['deck']:
            for k in (C.get(c) or {}).get('colors', []): cols[k] += 1
        x['cols'] = '/'.join(sorted(k for k, _ in cols.most_common(2)))
        oc = collections.Counter()
        for t, who, typ, refs, cost in x['ev']:
            if who == 2:
                for r in refs:
                    for k in (C.get(r) or {}).get('colors', []): oc[k] += 1
        x['ocols'] = '/'.join(sorted(k for k, _ in oc.most_common(2))) if sum(oc.values()) >= 3 else '?'
        out.append(x)
    return out
def cost(i): return (C.get(i) or {}).get('cost', 9)
def ink(i): return (C.get(i) or {}).get('inkable', True)
def fit(X, y, l2=1.0, pen=None, iters=50):
    n, d = X.shape
    w = np.zeros(d)
    P = np.full(d, l2) if pen is None else pen
    for _ in range(iters):
        z = X @ w; p = 1/(1+np.exp(-z))
        g = X.T @ (p - y) + P * w
        H = (X * (p*(1-p))[:, None]).T @ X + np.diag(P)
        step = np.linalg.solve(H, g); w -= step
        if np.abs(step).max() < 1e-7: break
    H = (X * (p*(1-p))[:, None]).T @ X + np.diag(P)
    se = np.sqrt(np.diag(np.linalg.inv(H)))
    return w, se
def ll(X, y, w):
    p = np.clip(1/(1+np.exp(-(X@w))), 1e-6, 1-1e-6); return -np.mean(y*np.log(p)+(1-y)*np.log(1-p))

if __name__ == '__main__':
    r = load()
    def pct(xs): return f"{100*sum(xs)/max(1,len(xs)):.1f}% (n={len(xs)})"
    print("== sent back, by play/draw")
    for pl in (1,0):
        s=[x for x in r if x['play']==pl]; c=collections.Counter(len(x['back']) for x in s)
        print('play' if pl else 'draw', 'mean back %.2f'%(sum(len(x['back']) for x in s)/len(s)), dict(sorted(c.items())))
    print("== win rate by number sent back (confounded by dealt hand)")
    for pl in (1,0):
        for k in range(8):
            s=[x['win'] for x in r if x['play']==pl and len(x['back'])==k]
            if len(s)>50: print('play' if pl else 'draw', k, pct(s))
    def feats(h):
        return dict(ink=sum(ink(c) for c in h), c1=sum(cost(c)<=1 for c in h), c2=sum(cost(c)==2 for c in h), c3=sum(cost(c)==3 for c in h), c4p=sum(cost(c)>=5 for c in h), unk_big=sum((not ink(c)) and cost(c)>=4 for c in h))
    print("== final hand inkables vs win")
    for pl in (1,0):
        for k in range(0,8):
            s=[x['win'] for x in r if x['play']==pl and feats(x['final'])['ink']==k]
            if len(s)>40: print('play' if pl else 'draw', 'inkables',k, pct(s))
    print("== final hand: has a 2-drop and a 3-drop")
    for pl in (1,0):
        for a in (0,1):
            for b in (0,1):
                s=[x['win'] for x in r if x['play']==pl and (feats(x['final'])['c2']>0)==a and (feats(x['final'])['c3']>0)==b]
                print('play' if pl else 'draw', '2drop',a,'3drop',b,pct(s))
    print("== final hand count of cost>=5 cards")
    for pl in (1,0):
        for k in range(5):
            s=[x['win'] for x in r if x['play']==pl and feats(x['final'])['c4p']==k]
            if len(s)>40: print('play' if pl else 'draw', '5+cost',k,pct(s))
    print("== opponent mulligan count vs our win")
    for k in range(8):
        s=[x['win'] for x in r if x.get('opp_mull')==k]
        if len(s)>40: print('opp sent back',k,pct(s))
    def gen(h, play):
        ink_n = sum(ink(c) for c in h); cs=[cost(c) for c in h]
        f = {'play': play,
             'ink<=3': ink_n<=3, 'ink4': ink_n==4, 'ink7': ink_n==7,
             'has1': any(c<=1 for c in cs), 'has2': any(c==2 for c in cs), 'has3': any(c==3 for c in cs), 'has4': any(c==4 for c in cs),
             'n5+': sum(c>=5 for c in cs), 'n2': sum(c==2 for c in cs),
             'uninkable': sum(not ink(c) for c in h)}
        return f
    players = sorted(set(x['names'][str(x['me'])] for x in r))
    cols = sorted(set(x['cols'] for x in r))
    keys = list(gen(r[0]['final'], 1).keys())
    def row(x, hand):
        f = gen(hand, x['play']); v=[1.0]+[float(f[k]) for k in keys]
        v += [float(x['names'][str(x['me'])]==p) for p in players[1:]]
        v += [float(x['cols']==c) for c in cols[1:]]
        return v
    X = np.array([row(x, x['final']) for x in r]); y = np.array([x['win'] for x in r], float)
    w, se = fit(X, y, l2=1.0)
    print('final hand, logistic (log-odds; x25 ~ win pts near 50%)')
    for i,k in enumerate(['const']+keys): print(f"  {k:10s} {w[i]:+.3f} ± {se[i]:.3f}  (~{25*w[i]:+.1f} pts)")
    # dealt hand + decision
    print('dealt hand + how many sent back')
    def row2(x):
        v=row(x, x['hand']); nb=len(x['back']); return v+[float(nb<=2), float(nb>=6)]
    X2=np.array([row2(x) for x in r]); w2,se2=fit(X2,y,1.0)
    for i,k in enumerate(['const']+keys): print(f"  {k:10s} {w2[i]:+.3f} ± {se2[i]:.3f}")
    print('  back<=2', f"{w2[-2]:+.3f} ± {se2[-2]:.3f}", ' back>=6', f"{w2[-1]:+.3f} ± {se2[-1]:.3f}")

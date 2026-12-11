"""Fit the learned mulligan's hand model (rust/src/bot/mullmodel.rs) on keep-7 games from `mull_data`.

    python tools/fit_mull.py hands.jsonl [more.jsonl ...] --out rust/data/mull_model.json [--cv]

One logistic model per hero deck: P(win | the 7-card hand, play/draw, opponent's deck).
Features (mullmodel.rs computes the same ones, in the same order):
  play; inkable-count buckets (<=3, 4, 7); has a 1-, 2-, 3-, 4-drop; number of 5+ cost cards; play x has 1/2-drop;
  then per distinct card of the deck: has one, has a second.
The opponent's deck enters as its own intercept, plus a per-opponent copy of the card features with a stronger
L2 penalty (the matchup model is the deck's model nudged toward that matchup's own data).
"""
import json, sys, math, collections
import numpy as np

CARDS = {c['id']: c for c in json.load(open('rust/data/cards.json'))['cards']}
ALIAS = json.load(open('rust/data/cards.json'))['aliases']

def canon(i):
    for _ in range(5):
        if i not in ALIAS: break
        i = ALIAS[i]
    return i

GEN = ['play', 'ink<=3', 'ink4', 'ink7', 'has1', 'has2', 'has3', 'has4', 'n5+', 'play*has1', 'play*has2']

def gen(hand, play):
    cs = [CARDS[c]['cost'] for c in hand]
    ink = sum(CARDS[c]['inkable'] for c in hand)
    h = [any(c <= 1 for c in cs), any(c == 2 for c in cs), any(c == 3 for c in cs), any(c == 4 for c in cs)]
    return [play, ink <= 3, ink == 4, ink == 7, *h, sum(c >= 5 for c in cs), play * h[0], play * h[1]]

def fit(X, y, P, iters=60):
    w = np.zeros(X.shape[1])
    for _ in range(iters):
        p = 1 / (1 + np.exp(-(X @ w)))
        g = X.T @ (p - y) + P * w
        H = (X * (p * (1 - p))[:, None]).T @ X + np.diag(P)
        s = np.linalg.solve(H, g); w -= s
        if np.abs(s).max() < 1e-8: break
    return w

def logloss(X, y, w):
    p = np.clip(1 / (1 + np.exp(-(X @ w))), 1e-6, 1 - 1e-6)
    return float(-np.mean(y * np.log(p) + (1 - y) * np.log(1 - p)))

def build(rows, cards, opps, with_hand=True, with_opp=True):
    nb = 1 + len(GEN) + 2 * len(cards)
    X = np.zeros((len(rows), nb + len(opps) * (1 + (2 * len(cards) if with_opp else 0))))
    for i, x in enumerate(rows):
        hand = [canon(c) for c in x['h']]
        cnt = collections.Counter(hand)
        v = [1.0] + [float(t) for t in gen(hand, x['f'])] if with_hand else [1.0, float(x['f'])] + [0.0] * (len(GEN) - 1)
        cv = []
        for c in cards:
            cv += [float(cnt[c] >= 1), float(cnt[c] >= 2)] if with_hand else [0.0, 0.0]
        X[i, :nb] = v + cv
        j = opps.index(x['o'])
        X[i, nb + j] = 1.0
        if with_opp:
            off = nb + len(opps) + j * 2 * len(cards)
            X[i, off:off + 2 * len(cards)] = cv
    return X, nb

PEN = 30.0

def main():
    args = sys.argv[1:]
    out = args[args.index('--out') + 1] if '--out' in args else None
    global PEN
    PEN = float(args[args.index('--pen') + 1]) if '--pen' in args else 30.0
    files = [a for a in args if a.endswith('.jsonl')]
    rows = [json.loads(l) for f in files for l in open(f)]
    rows = [x for x in rows if x['w'] is not None and not x['b']]
    by = collections.defaultdict(list)
    for x in rows: by[x['d']].append(x)
    opps = sorted(set(x['o'] for x in rows))
    model = {'gen': GEN, 'opps': opps, 'decks': {}}
    for d, rs in sorted(by.items()):
        deck = json.load(open('rust/data/cards.json'))['decks'][d]
        cards = sorted(set(canon(c) for c in deck))
        y = np.array([x['w'] for x in rs], float)
        X, nb = build(rs, cards, opps)
        P = np.full(X.shape[1], 1.0); P[0] = 0.0
        P[1 + len(GEN):nb] = 3.0                       # card terms
        P[nb:nb + len(opps)] = 0.1                     # opponent intercepts
        P[nb + len(opps):] = PEN                       # matchup card deviations
        if '--cv' in args:
            k = 5; idx = np.arange(len(rs)) % k; res = []
            for name, Xc, Pc in [('opp only', build(rs, cards, opps, False, False)[0], None), ('pooled hand', build(rs, cards, opps, True, False)[0], None), ('hand+matchup', X, P)]:
                if Pc is None:
                    Pc = np.full(Xc.shape[1], 1.0); Pc[0] = 0; Pc[1 + len(GEN):nb] = 3.0; Pc[nb:] = 0.1
                lls = [logloss(Xc[idx == f], y[idx == f], fit(Xc[idx != f], y[idx != f], Pc)) for f in range(k)]
                res.append(f"{name} {np.mean(lls):.4f}")
            print(d, len(rs), 'CV log loss:', ', '.join(res))
        w = fit(X, y, P)
        base = w[:nb]; opp_b = w[nb:nb + len(opps)]
        dev = w[nb + len(opps):].reshape(len(opps), 2 * len(cards))
        model['decks'][d] = {'cards': cards, 'w': [round(float(t), 5) for t in base],
                             'opp': [round(float(t), 5) for t in opp_b],
                             'dev': [[round(float(t), 5) for t in r] for r in dev], 'n': len(rs)}
        top = sorted(range(len(cards)), key=lambda i: -base[1 + len(GEN) + 2 * i])
        nm = lambda c: CARDS[c]['name'] + (' - ' + CARDS[c]['version'] if CARDS[c].get('version') else '')
        print(f"== {d}: {len(rs)} hands, win {y.mean():.3f}; generic " + ', '.join(f"{g} {base[1+i]:+.2f}" for i, g in enumerate(GEN)))
        print('   best:', '; '.join(f"{nm(cards[i])} {base[1+len(GEN)+2*i]:+.2f}" for i in top[:5]))
        print('   worst:', '; '.join(f"{nm(cards[i])} {base[1+len(GEN)+2*i]:+.2f}" for i in top[-5:]))
    if out:
        json.dump(model, open(out, 'w'))
        print('wrote', out)

if __name__ == '__main__':
    main()

"""Where does the value model misjudge human positions? (2026-12-11, results/human-principles)

    python tools/spectate_value.py --games G.jsonl --decisions D.jsonl [--games G2 --decisions D2 ...] --out DIR

Takes every spectated game with a result (files written by tools/human_games.py), and the position at the start of
each turn for the player to move. rust `humanvalue` (needs $HUMANVALUE, default /tmp/tgt/release/humanvalue) scores it
with the value model, averaged over 4 redeals of the hidden hands (both hands are hidden when spectating). Then:

  - calibration: the model's win chance against what happened;
  - recalibration: won ~ a + b * logit(V), by game-clustered bootstrap (b > 1: the model is underconfident);
  - residuals of the recalibrated model by card, board, ink and turn differences (where humans win more or less
    than the model's own judgement of the position).
Writes DIR/value_rows.json and prints the tables in results/human-principles/README.md.
"""
import argparse, collections, json, math, os, random, subprocess, sys
import numpy as np
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path[:0] = [os.path.join(ROOT, 'tools'), ROOT]
from human_games import canon

ap = argparse.ArgumentParser()
ap.add_argument('--games', action='append', required=True)
ap.add_argument('--decisions', action='append', required=True)
ap.add_argument('--out', required=True)
ap.add_argument('--boot', type=int, default=200)
A = ap.parse_args()
HV = os.environ.get('HUMANVALUE', '/tmp/tgt/release/humanvalue')

CARDS = {}
for c in json.load(open(os.path.join(ROOT, 'lorcana/data/core_cards.json')))['cards']:
    CARDS[c['id']] = c
    for a in c.get('alt') or []:
        CARDS.setdefault(a, c)
def card(cid):
    c = CARDS.get(cid)
    if c is None:
        try: c = CARDS.get(canon(cid))
        except Exception: c = None
    return c or {'type': '?', 'cost': 0, 's': 0, 'l': 0}

games = {}
dec = collections.defaultdict(list)
for gf, df in zip(A.games, A.decisions):
    for l in open(gf):
        g = json.loads(l)
        if g['pov'] == 'spectate' and g['winner'] is not None:
            games[g['game_id']] = g
    for l in open(df):
        d = json.loads(l)
        if d['game_id'] in games:
            dec[d['game_id']].append(d)

reqs, meta = [], []
for gid, ds in dec.items():
    seen = set()
    for d in ds:
        k = (d['turn'], d['seat'])
        if k in seen: continue
        seen.add(k)
        st = json.loads(json.dumps(d['state'])); s = d['seat']
        if st.get('active') != s: continue
        st['me'] = s
        for p in st['players']:
            if 'hand' in p and 'hand_count' not in p: p['hand_count'] = len(p['hand'])
            p.pop('hand', None)
        reqs.append(json.dumps({'state': st, 'p': s, 'seeds': 4}))
        meta.append((gid, d['turn'], s, games[gid]['winner'] == s, st))
out = subprocess.run([HV], input='\n'.join(reqs) + '\n', capture_output=True, text=True).stdout.splitlines()

rows = []
for (gid, t, s, won, st), o in zip(meta, out):
    v = json.loads(o)
    if 'v' not in v: continue
    me, op = st['players'][s], st['players'][1 - s]
    def bd(p):
        ch = [pc for pc in p['play'] if card(pc['id'])['type'] == 'character']
        return len(ch), sum(card(pc['id'])['l'] or 0 for pc in ch)
    (n1, l1), (n2, l2) = bd(me), bd(op)
    rows.append(dict(g=gid, t=t, won=won, v=min(max(v['v'], 1e-4), 1 - 1e-4), dhand=me.get('hand_count', 0) - op.get('hand_count', 0),
                     dn=n1 - n2, dbl=l1 - l2, dlore=me['lore'] - op['lore'], dink=me['inkwell_count'] - op['inkwell_count']))
os.makedirs(A.out, exist_ok=True)
json.dump(rows, open(os.path.join(A.out, 'value_rows.json'), 'w'))

y = np.array([r['won'] for r in rows], float)
z = np.array([math.log(r['v'] / (1 - r['v'])) for r in rows])
def fit(X, y):
    w = np.zeros(X.shape[1])
    for _ in range(40):
        p = 1 / (1 + np.exp(-X @ w)); w += np.linalg.solve((X.T * (p * (1 - p))) @ X + 1e-6 * np.eye(len(w)), X.T @ (y - p))
    return w
X = np.stack([np.ones(len(z)), z], 1)
w = fit(X, y)
by = collections.defaultdict(list)
for i, r in enumerate(rows): by[r['g']].append(i)
gl = list(by); rng = random.Random(0); bs = []
for _ in range(A.boot):
    idx = [i for g in rng.choices(gl, k=len(gl)) for i in by[g]]
    bs.append(fit(X[idx], y[idx])[1])
print(f'{len(rows)} positions from {len(gl)} games; model log loss {-np.mean(y*np.log(1/(1+np.exp(-z)))+(1-y)*np.log(1-1/(1+np.exp(-z)))):.4f}')
print(f'recalibration: won ~ {w[0]:+.2f} + {w[1]:.2f} * logit(V)   (slope 95% range {np.percentile(bs,2.5):.2f} to {np.percentile(bs,97.5):.2f})')
print('\n| model says | positions | humans won |\n|---|---|---|')
for b in range(10):
    idx = [i for i, r in enumerate(rows) if min(9, int(r['v'] * 10)) == b]
    if idx: print(f'| {b*10}-{b*10+10}% | {len(idx)} | {100*np.mean(y[idx]):.0f}% |')
pc = 1 / (1 + np.exp(-X @ w))
for f, cuts in [('dhand', [(-9, -2), (-2, -1), (-1, 0), (0, 1), (1, 3), (3, 20)]), ('dink', [(-9, -1), (-1, 0), (0, 1), (1, 2), (2, 9)]),
                ('dn', [(-9, -2), (-2, 0), (0, 1), (1, 2), (2, 20)]), ('t', [(0, 6), (6, 10), (10, 14), (14, 40)])]:
    print(f'\n| {f} | positions | recalibrated model | humans won | residual (game bootstrap 95%) |\n|---|---|---|---|---|')
    for lo, hi in cuts:
        idx = [i for i, r in enumerate(rows) if lo <= r[f] < hi]
        if len(idx) < 30: continue
        gi = collections.defaultdict(list)
        for i in idx: gi[rows[i]['g']].append(i)
        ks = list(gi); res = []
        for _ in range(A.boot):
            j = [i for g in rng.choices(ks, k=len(ks)) for i in gi[g]]
            res.append(np.mean(y[j] - pc[j]))
        print(f'| {lo} to {hi-1} | {len(idx)} | {100*np.mean(pc[idx]):.0f}% | {100*np.mean(y[idx]):.0f}% | {100*np.mean(y[idx]-pc[idx]):+.0f} ({100*np.percentile(res,2.5):+.0f} to {100*np.percentile(res,97.5):+.0f}) |')

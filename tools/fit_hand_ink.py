"""Fit the hand-aware ink model (rust/src/bot/handink.rs) on human ink decisions from tools/hand_ink_data.py.

    python tools/fit_hand_ink.py /tmp/hand/ink.jsonl --out rust/data/hand_ink.json [--compare]

A choice logit over the distinct inkable cards in hand (the player inks the card with the highest score):
    score(c | hand) = pref[c] + feat_w . features(c, hand, ink) + sum over other distinct cards h in hand of pair[c, h]
pref: how readily players ink card c on its own (as lorcana/data/human_ink.json).
features: the six position features of lorcana/human_ink.py, plus two hand-curve ones (c is the only card in hand at
  the next ink level / the one after: inking it leaves a hole in the curve).
pair[c, h]: how much more (> 0) or less (< 0) readily c is inked when h is also in hand; only for pairs seen together
  at least --min-pair times, with a stronger L2 penalty than pref so rare pairs stay near 0.
--compare fits card-only, +curve and +pairs on 4/5 of the games and prints held-out agreement and log loss
(including the old human_ink.json the bots use now).
"""
import argparse
import json
import math
import os
import zlib
from collections import Counter

import numpy as np
from scipy import sparse
from scipy.optimize import minimize

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DB = json.load(open(os.path.join(ROOT, "rust", "data", "cards.json")))
CARDS = {c["id"]: c for c in DB["cards"]}
FEATS = ["spare_copies", "cost_above_next", "cost_is_next", "cost_is_next2", "cost_below_next", "cost_7plus",
         "only_next", "only_next2"]


def feats(c, hand, ink):
    """The FEATS of option c (rust: handink.rs feats)."""
    cost = CARDS[c]["cost"]
    copies = hand.count(c)
    nxt = ink + 1
    at = lambda k: sum(1 for h in set(hand) if CARDS[h]["cost"] == k)
    return [min(copies - 1, 2), max(0, cost - nxt - 1), float(cost == nxt), float(cost == nxt + 1), float(cost < nxt),
            float(cost >= 7), float(cost == nxt and copies == 1 and at(nxt) == 1),
            float(cost == nxt + 1 and copies == 1 and at(nxt + 1) == 1)]


def options(d):
    return sorted({h for h in d["hand"] if CARDS[h]["inkable"]})


def held_out(gid, k=5):
    return zlib.crc32(gid.encode()) % k == 0


class Design:
    """Parameter layout: [pref per card] [FEATS] [pair per (c, h)]."""

    def __init__(self, rows, use_curve=True, use_pairs=True, min_pair=40, min_card=1):
        cc, pc = Counter(), Counter()
        for d in rows:
            hs = set(d["hand"])
            for c in options(d):
                cc[c] += 1
                if use_pairs:
                    for h in hs:
                        if h != c:
                            pc[(c, h)] += 1
        self.cards = sorted(c for c, n in cc.items() if n >= min_card)
        self.ci = {c: i for i, c in enumerate(self.cards)}
        self.nf = len(FEATS) if use_curve else 6
        self.pairs = sorted(p for p, n in pc.items() if n >= min_pair)
        self.pi = {p: i for i, p in enumerate(self.pairs)}
        self.n = len(self.cards) + self.nf + len(self.pairs)

    def matrix(self, rows):
        """(X sparse [options x params], group start offsets, chosen option index per group)."""
        data, ri, cj, starts, chosen = [], [], [], [], []
        r = 0
        nc = len(self.cards)
        for d in rows:
            opts = options(d)
            starts.append(r)
            chosen.append(r + opts.index(d["c"]))
            hs = set(d["hand"])
            for c in opts:
                if c in self.ci:
                    ri.append(r); cj.append(self.ci[c]); data.append(1.0)
                for k, x in enumerate(feats(c, d["hand"], d["ink"])[: self.nf]):
                    if x:
                        ri.append(r); cj.append(nc + k); data.append(x)
                for h in hs:
                    j = self.pi.get((c, h))
                    if j is not None:
                        ri.append(r); cj.append(nc + self.nf + j); data.append(1.0)
                r += 1
        starts.append(r)
        X = sparse.csr_matrix((data, (ri, cj)), shape=(r, self.n))
        return X, np.array(starts), np.array(chosen)

    def penalty(self, l2_pref, l2_pair):
        p = np.zeros(self.n)
        p[: len(self.cards)] = l2_pref
        p[len(self.cards): len(self.cards) + self.nf] = 0.01
        p[len(self.cards) + self.nf:] = l2_pair
        return p


def group_softmax(z, starts):
    """log-probabilities of each option within its group."""
    gid = np.repeat(np.arange(len(starts) - 1), np.diff(starts))
    mx = np.full(len(starts) - 1, -np.inf)
    np.maximum.at(mx, gid, z)
    e = np.exp(z - mx[gid])
    s = np.zeros(len(starts) - 1)
    np.add.at(s, gid, e)
    return z - mx[gid] - np.log(s[gid]), gid


def fit(X, starts, chosen, pen):
    def f(w):
        z = X @ w
        lp, gid = group_softmax(z, starts)
        nll = -lp[chosen].sum() + 0.5 * (pen * w * w).sum()
        p = np.exp(lp)
        y = np.zeros_like(p)
        y[chosen] = 1.0
        g = X.T @ (p - y) + pen * w
        return nll, g

    res = minimize(f, np.zeros(X.shape[1]), jac=True, method="L-BFGS-B", options={"maxiter": 3000})
    return res.x


def score(X, starts, chosen, w):
    lp, gid = group_softmax(X @ w, starts)
    n = len(starts) - 1
    best = np.full(n, -np.inf)
    np.maximum.at(best, gid, lp)
    agree = float(np.mean(lp[chosen] >= best - 1e-12))
    return agree, float(-lp[chosen].mean())


def old_model(rows):
    """Held-out agreement / log loss of lorcana/data/human_ink.json (what the bots use now)."""
    m = json.load(open(os.path.join(ROOT, "lorcana", "data", "human_ink.json")))
    agree, ll = [], []
    for d in rows:
        opts = options(d)
        z = np.array([m["pref"].get(c, 0.0) + sum(a * b for a, b in zip(m["feat_w"], feats(c, d["hand"], d["ink"])[:6]))
                      for c in opts])
        lp = z - z.max() - math.log(np.exp(z - z.max()).sum())
        i = opts.index(d["c"])
        agree.append(lp[i] >= lp.max() - 1e-12)
        ll.append(-lp[i])
    return float(np.mean(agree)), float(np.mean(ll))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("data")
    ap.add_argument("--out")
    ap.add_argument("--compare", action="store_true")
    ap.add_argument("--train-only", action="store_true", help="--out fit without the held-out games (1 in 5)")
    ap.add_argument("--min-pair", type=int, default=15)
    ap.add_argument("--l2-pref", type=float, default=2.0)
    ap.add_argument("--l2-pair", type=float, default=10.0)
    a = ap.parse_args()
    rows = [json.loads(l) for l in open(a.data)]
    rows = [d for d in rows if d["c"] in options(d)]
    if a.compare:
        tr = [d for d in rows if not held_out(d["g"])]
        te = [d for d in rows if held_out(d["g"])]
        print(f"train {len(tr)} test {len(te)} decisions; uniform pick agreement "
              f"{np.mean([1 / len(options(d)) for d in te]):.3f}")
        print("old human_ink.json        agree %.3f  logloss %.4f" % old_model(te))
        for name, kw in [("card only", dict(use_curve=False, use_pairs=False)),
                         ("+ curve", dict(use_pairs=False)),
                         ("+ curve + pairs", dict(min_pair=a.min_pair))]:
            D = Design(tr, **kw)
            w = fit(*D.matrix(tr), D.penalty(a.l2_pref, a.l2_pair))
            ag, ll = score(*D.matrix(te), w)
            print(f"{name:25s} agree {ag:.3f}  logloss {ll:.4f}  params {D.n} (pairs {len(D.pairs)})")
    if a.out:
        if a.train_only:
            rows = [d for d in rows if not held_out(d["g"])]
        D = Design(rows, min_pair=a.min_pair)
        w = fit(*D.matrix(rows), D.penalty(a.l2_pref, a.l2_pair))
        nc = len(D.cards)
        out = {
            "_note": "tools/fit_hand_ink.py: hand-aware human ink model (choice logit; higher = inked more readily)",
            "source": os.path.basename(a.data), "decisions": len(rows), "min_pair": a.min_pair,
            "l2_pref": a.l2_pref, "l2_pair": a.l2_pair, "features": FEATS,
            "feat_w": [round(x, 4) for x in w[nc: nc + D.nf]],
            "pref": {c: round(float(w[i]), 4) for i, c in enumerate(D.cards)},
            "pair": [[c, h, round(float(w[nc + D.nf + i]), 4)] for i, (c, h) in enumerate(D.pairs)
                     if abs(w[nc + D.nf + i]) >= 0.005],
        }
        json.dump(out, open(a.out, "w"), indent=0)
        print("wrote", a.out, len(out["pref"]), "cards", len(out["pair"]), "pairs")


if __name__ == "__main__":
    main()

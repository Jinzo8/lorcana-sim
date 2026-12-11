"""Fit the hand-aware human mulligan model (rust/src/bot/handink.rs keep_logit) on opening hands from
tools/hand_ink_data.py (mull.jsonl: the dealt 7, the cards sent back, play/draw).

    python tools/fit_hand_mull.py /tmp/hand/mull.jsonl --out rust/data/hand_mull.json [--compare]

One logistic decision per card of the dealt hand (kept = 1):
    logit P(keep c | hand) = b + pref[c] + feat_w . features(c, hand, play) + sum over other distinct h of pair[c, h]
pref: how readily players keep card c. features (FEATS): the card's cost and inkability, spare copies, play/draw,
and the rest of the hand's shape (other cheap cards, other inkable cards, other cards at the same cost).
pair[c, h]: how much more (> 0) or less (< 0) readily c is kept when h was dealt with it; only for pairs dealt
together at least --min-pair times, with a stronger L2 penalty than pref.
--compare fits card-only, +hand shape and +pairs on 4/5 of the games and prints held-out log loss / accuracy.
"""
import argparse
import json
import os
import zlib
from collections import Counter

import numpy as np
from scipy import sparse
from scipy.optimize import minimize

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DB = json.load(open(os.path.join(ROOT, "rust", "data", "cards.json")))
CARDS = {c["id"]: c for c in DB["cards"]}
CARD_FEATS = ["play", "cost1", "cost2", "cost3", "cost4", "cost5", "cost6plus", "uninkable", "play_cost1",
              "play_cost2"]
HAND_FEATS = ["spare_copies", "others_cost_le2", "others_cost_3_4", "others_cost_5plus", "others_uninkable",
              "others_same_cost", "cheap_and_no_other_cheap", "big_and_others_big"]
FEATS = CARD_FEATS + HAND_FEATS


def feats(c, hand, play):
    """FEATS of card c in the dealt hand (rust: handink.rs mull_feats)."""
    cost = CARDS[c]["cost"]
    others = list(hand)
    others.remove(c)
    oc = [CARDS[h]["cost"] for h in others]
    le2 = sum(x <= 2 for x in oc)
    big = sum(x >= 5 for x in oc)
    p = float(play)
    return [p, float(cost <= 1), float(cost == 2), float(cost == 3), float(cost == 4), float(cost == 5),
            float(cost >= 6), float(not CARDS[c]["inkable"]), p * float(cost <= 1), p * float(cost == 2),
            min(hand.count(c) - 1, 2), le2, sum(3 <= x <= 4 for x in oc), big,
            sum(not CARDS[h]["inkable"] for h in others), sum(x == cost for x in oc),
            float(cost <= 2 and le2 == 0), float(cost >= 5) * big]


def held_out(gid, k=5):
    return zlib.crc32(gid.encode()) % k == 0


def examples(rows):
    """(card, hand, play, kept) per dealt card; copies sent back are matched off one by one."""
    out = []
    for d in rows:
        back = Counter(d["back"])
        for c in d["hand"]:
            kept = 1
            if back[c] > 0:
                back[c] -= 1
                kept = 0
            out.append((c, d["hand"], d["play"], kept))
    return out


class Design:
    def __init__(self, ex, nfeat, use_pairs=True, min_pair=15):
        cc, pc = Counter(), Counter()
        for c, hand, _, _ in ex:
            cc[c] += 1
            if use_pairs:
                for h in set(hand):
                    if h != c:
                        pc[(c, h)] += 1
        self.cards = sorted(cc)
        self.ci = {c: i for i, c in enumerate(self.cards)}
        self.nf = nfeat
        self.pairs = sorted(p for p, n in pc.items() if n >= min_pair)
        self.pi = {p: i for i, p in enumerate(self.pairs)}
        self.n = 1 + len(self.cards) + self.nf + len(self.pairs)

    def matrix(self, ex):
        data, ri, cj = [], [], []
        nc = len(self.cards)
        for r, (c, hand, play, _) in enumerate(ex):
            ri.append(r); cj.append(0); data.append(1.0)
            if c in self.ci:
                ri.append(r); cj.append(1 + self.ci[c]); data.append(1.0)
            for k, x in enumerate(feats(c, hand, play)[: self.nf]):
                if x:
                    ri.append(r); cj.append(1 + nc + k); data.append(float(x))
            for h in set(hand):
                j = self.pi.get((c, h))
                if j is not None:
                    ri.append(r); cj.append(1 + nc + self.nf + j); data.append(1.0)
        X = sparse.csr_matrix((data, (ri, cj)), shape=(len(ex), self.n))
        return X, np.array([e[3] for e in ex], dtype=float)

    def penalty(self, l2_pref, l2_pair):
        p = np.full(self.n, 0.01)
        p[1: 1 + len(self.cards)] = l2_pref
        p[1 + len(self.cards) + self.nf:] = l2_pair
        return p


def fit(X, y, pen):
    def f(w):
        z = X @ w
        p = 1 / (1 + np.exp(-z))
        nll = np.sum(np.logaddexp(0, z) - y * z) + 0.5 * (pen * w * w).sum()
        return nll, X.T @ (p - y) + pen * w

    return minimize(f, np.zeros(X.shape[1]), jac=True, method="L-BFGS-B", options={"maxiter": 3000}).x


def score(X, y, w):
    z = X @ w
    return float(np.mean(np.logaddexp(0, z) - y * z)), float(np.mean((z > 0) == (y > 0.5)))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("data")
    ap.add_argument("--out")
    ap.add_argument("--compare", action="store_true")
    ap.add_argument("--train-only", action="store_true")
    ap.add_argument("--min-pair", type=int, default=15)
    ap.add_argument("--l2-pref", type=float, default=2.0)
    ap.add_argument("--l2-pair", type=float, default=10.0)
    a = ap.parse_args()
    rows = [json.loads(l) for l in open(a.data)]
    if a.compare:
        tr = examples([d for d in rows if not held_out(d["g"])])
        te = examples([d for d in rows if held_out(d["g"])])
        base = np.mean([e[3] for e in tr])
        yt = np.array([e[3] for e in te])
        print(f"train {len(tr)} test {len(te)} card decisions; keep rate {base:.3f}; "
              f"constant logloss {-np.mean(yt * np.log(base) + (1 - yt) * np.log(1 - base)):.4f}")
        for name, nf, up in [("card + cost/play", len(CARD_FEATS), False), ("+ hand shape", len(FEATS), False),
                             ("+ hand shape + pairs", len(FEATS), True)]:
            D = Design(tr, nf, up, a.min_pair)
            w = fit(*D.matrix(tr), D.penalty(a.l2_pref, a.l2_pair))
            ll, acc = score(*D.matrix(te), w)
            print(f"{name:24s} logloss {ll:.4f}  accuracy {acc:.3f}  params {D.n} (pairs {len(D.pairs)})")
    if a.out:
        if a.train_only:
            rows = [d for d in rows if not held_out(d["g"])]
        ex = examples(rows)
        D = Design(ex, len(FEATS), True, a.min_pair)
        w = fit(*D.matrix(ex), D.penalty(a.l2_pref, a.l2_pair))
        nc = len(D.cards)
        out = {
            "_note": "tools/fit_hand_mull.py: hand-aware human mulligan model (logit of keeping a dealt card)",
            "hands": len(rows), "min_pair": a.min_pair, "l2_pref": a.l2_pref, "l2_pair": a.l2_pair,
            "features": FEATS, "bias": round(float(w[0]), 4),
            "feat_w": [round(float(x), 4) for x in w[1 + nc: 1 + nc + D.nf]],
            "pref": {c: round(float(w[1 + i]), 4) for i, c in enumerate(D.cards)},
            "pair": [[c, h, round(float(w[1 + nc + D.nf + i]), 4)] for i, (c, h) in enumerate(D.pairs)
                     if abs(w[1 + nc + D.nf + i]) >= 0.005],
        }
        json.dump(out, open(a.out, "w"), indent=0)
        print("wrote", a.out, len(out["pref"]), "cards", len(out["pair"]), "pairs")


if __name__ == "__main__":
    main()

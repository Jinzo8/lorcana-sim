"""Fit the value network (lorcana/valuenet.py) on logged positions (tools/value_data.py). numpy only.

  python tools/value_train.py data/value/greedy.jsonl data/value/opt.jsonl --out lorcana/value_net.json

A fifth of the games (whole games, never single positions) are held out. Prints held-out log loss and
accuracy for the net, the logistic baseline and Megatron's old lore formula, per data source and by turn.
--weight ai=x weighs one source's positions (e.g. opt=3: Optimus games are better played than greedy ones).
"""
import argparse, json, math, os, random, sys
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from lorcana.valuenet import NAMES


def load(paths):
    rows = []
    for p in paths:
        with open(p) as fh:
            rows += [json.loads(l) for l in fh]
    return rows


def old_formula(X):
    """Megatron's playout score: 0.5 + 0.5 tanh((lore lead + board lore lead) / 6)."""
    i = NAMES.index
    lead = (X[:, i("me_lore")] - X[:, i("op_lore")]) + (X[:, i("me_board_lore")] - X[:, i("op_board_lore")])
    return 0.5 + 0.5 * np.tanh(lead / 6.0)


def metrics(p, y):
    p = np.clip(p, 1e-6, 1 - 1e-6)
    return float(-np.mean(y * np.log(p) + (1 - y) * np.log(1 - p))), float(np.mean((p > 0.5) == (y > 0.5)))


def init(sizes, rng):
    return [[rng.normal(0, 1 / math.sqrt(a), (a, b)), np.zeros(b)] for a, b in zip(sizes[:-1], sizes[1:])]


def forward(L, Z):
    hs = [Z]
    h = Z
    for W, b in L[:-1]:
        h = np.tanh(h @ W + b)
        hs.append(h)
    W, b = L[-1]
    return (h @ W + b)[:, 0], hs


def train(Z, y, w, sizes, epochs, lr, l2, seed, Zv=None, yv=None):
    rng = np.random.default_rng(seed)
    L = init(sizes, rng)
    m = [[np.zeros_like(W), np.zeros_like(b)] for W, b in L]
    v = [[np.zeros_like(W), np.zeros_like(b)] for W, b in L]
    t = 0
    bs = 512
    best = (1e9, None)
    for ep in range(epochs):
        idx = rng.permutation(len(y))
        for s in range(0, len(y), bs):
            j = idx[s:s + bs]
            z, hs = forward(L, Z[j])
            p = 1 / (1 + np.exp(-z))
            g = ((p - y[j]) * w[j] / w[j].sum())[:, None]
            t += 1
            for k in range(len(L) - 1, -1, -1):
                W, b = L[k]
                gW = hs[k].T @ g + l2 * W
                gb = g.sum(0)
                if k:
                    g = (g @ W.T) * (1 - hs[k] ** 2)
                for P, G, M, V in ((L[k], (gW, gb), m[k], v[k]),):
                    for q in range(2):
                        M[q] = 0.9 * M[q] + 0.1 * G[q]
                        V[q] = 0.999 * V[q] + 0.001 * G[q] ** 2
                        P[q] = P[q] - lr * (M[q] / (1 - 0.9 ** t)) / (np.sqrt(V[q] / (1 - 0.999 ** t)) + 1e-8)
        if Zv is not None:
            ll, acc = metrics(1 / (1 + np.exp(-forward(L, Zv)[0])), yv)
            print(f"  epoch {ep + 1}: held-out log loss {ll:.4f} acc {100 * acc:.1f}%", flush=True)
            if ll < best[0]:
                best = (ll, [[W.copy(), b.copy()] for W, b in L])
    return best[1] if best[1] is not None else L


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("paths", nargs="+")
    ap.add_argument("--out", default="lorcana/value_net.json")
    ap.add_argument("--hidden", default="64,32")
    ap.add_argument("--epochs", type=int, default=12)
    ap.add_argument("--lr", type=float, default=2e-3)
    ap.add_argument("--l2", type=float, default=1e-5)
    ap.add_argument("--weight", action="append", default=[], help="ai=x, e.g. opt=3")
    ap.add_argument("--seed", type=int, default=0)
    a = ap.parse_args()
    rows = load(a.paths)
    wmap = {k: float(x) for k, x in (s.split("=") for s in a.weight)}
    games = sorted({(r["ai"], r["game"]) for r in rows})
    random.Random(a.seed).shuffle(games)
    test = set(games[: len(games) // 5])
    tr = [r for r in rows if (r["ai"], r["game"]) not in test]
    te = [r for r in rows if (r["ai"], r["game"]) in test]
    X = np.array([r["f"] for r in tr], float); y = np.array([r["y"] for r in tr], float)
    w = np.array([wmap.get(r["ai"], 1.0) for r in tr])
    Xt = np.array([r["f"] for r in te], float); yt = np.array([r["y"] for r in te], float)
    mean, std = X.mean(0), X.std(0) + 1e-6
    Z, Zt = (X - mean) / std, (Xt - mean) / std
    print(f"{len(tr)} training positions, {len(te)} held out ({len(games)} games)")
    sizes = [Z.shape[1]] + [int(x) for x in a.hidden.split(",") if x] + [1]
    L = train(Z, y, w, sizes, a.epochs, a.lr, a.l2, a.seed, Zt, yt)
    lin = train(Z, y, w, [Z.shape[1], 1], 6, a.lr * 2, a.l2, a.seed)
    pn = 1 / (1 + np.exp(-forward(L, Zt)[0]))
    pl = 1 / (1 + np.exp(-forward(lin, Zt)[0]))
    po = old_formula(Xt)
    print("held out                      log loss / accuracy")
    groups = [("all", np.ones(len(te), bool))]
    for src in sorted({r["ai"] for r in te}):
        groups.append((src, np.array([r["ai"] == src for r in te])))
    T = np.array([r["t"] for r in te])
    for lo, hi in ((1, 4), (5, 8), (9, 12), (13, 99)):
        groups.append((f"turns {lo}-{hi if hi < 99 else '+'}", (T >= lo) & (T <= hi)))
    report = {}
    for name, msk in groups:
        r = {k: metrics(pp[msk], yt[msk]) for k, pp in (("net", pn), ("linear", pl), ("old", po))}
        report[name] = r
        print(f"  {name:12s} n={msk.sum():6d}  net {r['net'][0]:.3f}/{100*r['net'][1]:.1f}%  "
              f"linear {r['linear'][0]:.3f}/{100*r['linear'][1]:.1f}%  old formula {r['old'][0]:.3f}/{100*r['old'][1]:.1f}%")
    json.dump({"names": NAMES, "mean": mean.tolist(), "std": std.tolist(),
               "layers": [[W.tolist(), b.tolist()] for W, b in L], "hidden": a.hidden,
               "positions": len(rows), "games": len(games), "sources": sorted({r["ai"] for r in rows}),
               "weights": wmap, "held_out": report}, open(a.out, "w"))
    print("wrote", a.out)


if __name__ == "__main__":
    main()

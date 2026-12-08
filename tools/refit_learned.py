"""Sim-and-improve loop, training step: refit the learned win-chance model on positions from the current AI's own
games, starting from the existing model and pulled toward it (so a few hundred games nudge it rather than replace it).

python tools/refit_learned.py results/loop/r0*-positions.jsonl --out lorcana/learned_weights_loop.json --prior 1.0
Keeps the old model's feature scaling (mean/std). Prints held-out log loss and accuracy, old model vs refit,
split by game so no game is in both sets.
"""
import argparse, json, os, random, sys
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from lorcana.learned import NAMES, WEIGHTS_PATH


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("paths", nargs="+")
    ap.add_argument("--base", default=WEIGHTS_PATH)
    ap.add_argument("--out", required=True)
    ap.add_argument("--prior", type=float, default=1.0, help="L2 pull toward the base weights (per position, x1e-3)")
    ap.add_argument("--test", type=float, default=0.2)
    a = ap.parse_args()
    base = json.load(open(a.base))
    w0, b0 = np.array(base["w"]), base["bias"]
    mean, std = np.array(base["mean"]), np.array(base["std"])
    rows = []
    for p in a.paths:
        for l in open(p):
            r = json.loads(l)
            r["game"] = f"{os.path.basename(p)}:{r['game']}"   # rounds reuse seeds: a game is (file, seed)
            rows.append(r)
    live = std > 1e-6   # features that never varied in the base data (e.g. deck_low) stay off
    games = sorted({r["game"] for r in rows})
    # hold out by deal (seed), not by file: rounds replay the same seeds, so their early positions match
    seeds = sorted({g.split(":")[1] for g in games})
    random.Random(0).shuffle(seeds)
    test_seeds = set(seeds[:int(len(seeds) * a.test)])
    test = {g for g in games if g.split(":")[1] in test_seeds}

    def xy(rs):
        X = (np.array([r["f"] for r in rs], float) - mean) / std
        X[:, ~live] = 0.0
        return X, np.array([r["y"] for r in rs], float)

    def fit(X, y):
        w, b = w0.copy(), b0
        lam = a.prior * 1e-3
        for _ in range(4000):
            p = 1 / (1 + np.exp(-(X @ w + b)))
            w -= 0.3 * (X.T @ (p - y) / len(y) + lam * (w - w0))
            b -= 0.3 * (p - y).mean()
        return w, b

    def score(X, y, w, b):
        p = np.clip(1 / (1 + np.exp(-(X @ w + b))), 1e-9, 1 - 1e-9)
        return -np.mean(y * np.log(p) + (1 - y) * np.log(1 - p)), np.mean((p > 0.5) == (y > 0.5))

    Xtr, ytr = xy([r for r in rows if r["game"] not in test])
    Xte, yte = xy([r for r in rows if r["game"] in test])
    w, b = fit(Xtr, ytr)
    lo, ao = score(Xte, yte, w0, b0)
    ln, an = score(Xte, yte, w, b)
    print(f"{len(rows)} positions from {len(games)} games; held-out {len(yte)} positions ({len(test)} games)")
    print(f"  old model: log loss {lo:.4f}, accuracy {100*ao:.1f}%")
    print(f"  refit:     log loss {ln:.4f}, accuracy {100*an:.1f}%")
    # final model on every position
    Xall, yall = xy(rows)
    w, b = fit(Xall, yall)
    for n, x, x0 in sorted(zip(NAMES, w, w0), key=lambda t: -abs(t[1] - t[2]))[:8]:
        print(f"  {n:16s} {x0:+.3f} -> {x:+.3f}")
    json.dump({"bias": float(b), "w": [float(x) for x in w], "mean": base["mean"], "std": base["std"], "names": NAMES,
               "positions": len(rows), "base": os.path.basename(a.base), "prior": a.prior,
               "heldout": {"old_logloss": round(lo, 4), "new_logloss": round(ln, 4),
                           "old_acc": round(ao, 4), "new_acc": round(an, 4)}}, open(a.out, "w"), indent=1)


if __name__ == "__main__":
    main()

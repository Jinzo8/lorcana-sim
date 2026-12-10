"""Do the deep principles' position terms add to the value model? (rust/src/bin/deepcheck.rs writes the rows.)

    python tools/deep_check.py rows0.csv rows1.csv ...

Fits win ~ a * value_logit + b (+ terms) by logistic regression on 80% of the games and reports the log loss and
accuracy on the other 20%, for the value model alone, with each term, and with all of them. Also by deck group.
"""
import csv
import sys

import numpy as np

CONTROL = {"circle-of-life-worlds", "emerald-ruby-worlds", "emerald-amethyst-red"}
TERMS = ["hand", "safe", "par"]


def load(paths):
    rows = []
    for k, path in enumerate(paths):
        with open(path) as f:
            for r in csv.DictReader(f):
                rows.append((f"{k}:{r['game']}", r["deck"], float(r["value_logit"]),
                             [float(r[t]) for t in TERMS], int(r["won"])))
    return rows


def fit(X, y, iters=50):
    w = np.zeros(X.shape[1])
    for _ in range(iters):
        p = 1 / (1 + np.exp(-X @ w))
        g = X.T @ (p - y)
        H = (X * (p * (1 - p))[:, None]).T @ X + 1e-6 * np.eye(X.shape[1])
        w -= np.linalg.solve(H, g)
    return w


def loss(X, y, w):
    p = np.clip(1 / (1 + np.exp(-X @ w)), 1e-9, 1 - 1e-9)
    return -np.mean(y * np.log(p) + (1 - y) * np.log(1 - p)), np.mean((p > 0.5) == (y > 0.5))


def main():
    rows = load(sys.argv[1:])
    games = sorted({r[0] for r in rows})
    rng = np.random.default_rng(0)
    test = set(rng.choice(games, size=len(games) // 5, replace=False))
    v = np.array([r[2] for r in rows])
    T = np.array([r[3] for r in rows])
    y = np.array([r[4] for r in rows], float)
    te = np.array([r[0] in test for r in rows])
    ctl = np.array([r[1] in CONTROL for r in rows])
    one = np.ones(len(rows))
    print(f"{len(rows)} positions, {len(games)} games ({te.sum()} positions held out)")
    print(f"{'model':<22}{'log loss':>10}{'accuracy':>10}   weights of the terms (logit per lore)")
    for name, cols in [("value model", []), ("+ hand", [0]), ("+ safe", [1]), ("+ par", [2]), ("+ all three", [0, 1, 2])]:
        X = np.column_stack([v, one] + [T[:, c] for c in cols])
        w = fit(X[~te], y[~te])
        ll, acc = loss(X[te], y[te], w)
        llc, _ = loss(X[te & ctl], y[te & ctl], w)
        ws = "  ".join(f"{TERMS[c]} {w[2 + i]:+.3f}" for i, c in enumerate(cols))
        print(f"{name:<22}{ll:>10.4f}{100 * acc:>9.1f}%   {ws}   (control decks: {llc:.4f})")
    print("how often each term is not zero:", "  ".join(f"{t} {100 * np.mean(T[:, i] != 0):.0f}%" for i, t in enumerate(TERMS)))


if __name__ == "__main__":
    main()

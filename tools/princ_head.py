"""Fit the principles head of the search leaf (rust leaf "value+princ"): logistic regression of "p won" on the
principles features (rust/src/bot/principles.rs features), with the value model's logit as a fixed offset.
Rows from rust/target/release/princdata. The last file given is the test set (separate games).

python tools/princ_head.py train1.jsonl train2.jsonl test.jsonl --out rust/data/princ_head.json
"""
import argparse, json
import numpy as np

ap = argparse.ArgumentParser()
ap.add_argument("files", nargs="+")
ap.add_argument("--out")
ap.add_argument("--l2", type=float, default=1e-3)
a = ap.parse_args()

def load(fs):
    V, F, Y = [], [], []
    for f in fs:
        for l in open(f):
            r = json.loads(l); V.append(r["v"]); F.append(r["f"]); Y.append(r["win"])
    return np.array(V), np.array(F, float), np.array(Y, float)

v, F, y = load(a.files[:-1]); vt, Ft, yt = load(a.files[-1:])
mean, std = F.mean(0), F.std(0) + 1e-9
X, Xt = (F - mean) / std, (Ft - mean) / std
w, b = np.zeros(X.shape[1]), 0.0
ll = lambda z, y: float(np.mean(np.logaddexp(0, z) - y * z))
for it in range(3000):   # gradient descent with Adam
    z = v + b + X @ w
    p = 1 / (1 + np.exp(-z))
    gw = X.T @ (p - y) / len(y) + a.l2 * w; gb = float(np.mean(p - y))
    if it == 0:
        m = np.zeros_like(w); s = np.zeros_like(w); mb = sb = 0.0
    m = 0.9 * m + 0.1 * gw; s = 0.999 * s + 0.001 * gw ** 2
    mb = 0.9 * mb + 0.1 * gb; sb = 0.999 * sb + 0.001 * gb ** 2
    t = it + 1
    w -= 0.05 * (m / (1 - 0.9 ** t)) / (np.sqrt(s / (1 - 0.999 ** t)) + 1e-8)
    b -= 0.05 * (mb / (1 - 0.9 ** t)) / (np.sqrt(sb / (1 - 0.999 ** t)) + 1e-8)
names = ["clock_gap", "rate_gap", "init", "race", "flip", "safe_share", "killers", "threat_them", "threat_us", "to_move"]
print("test log loss: value alone %.4f, value + principles head %.4f (n=%d)" % (ll(vt, yt), ll(vt + b + Xt @ w, yt), len(yt)))
acc = lambda z: float(np.mean((z > 0) == (yt > 0.5)))
print("test accuracy: %.4f -> %.4f" % (acc(vt), acc(vt + b + Xt @ w)))
print("bias %.3f" % b); [print(f"  {n:12s} {x:+.3f}") for n, x in zip(names, w)]
if a.out:
    json.dump({"bias": b, "w": w.tolist(), "mean": mean.tolist(), "std": std.tolist(), "names": names}, open(a.out, "w"), indent=1)

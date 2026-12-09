"""Train the shared card-level value net (lorcana/cardnet.py) on tools/cardnet_data.py output.

    python tools/cardnet_train.py data/cardnet/greedy data/cardnet/search --mc 0.5 --out lorcana/cardnet.json

Target per position = (1 - mc) * game result + mc * Monte Carlo value (positions without one use the result).
--weight DIR=W weights a data folder (e.g. search games over greedy ones). Held out: the last 10% of games in
every folder. Reported on held-out positions: log loss and accuracy against the real result, for the new net and
for Megatron's current 52-input net (lorcana/value_net.json) on the same positions.
"""
import argparse, gzip, os, pickle, sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
import numpy as np   # noqa: E402
from lorcana import cardnet, valuenet   # noqa: E402


def load(d):
    rows = []
    for n in sorted(os.listdir(d)):
        if n.endswith(".pkl.gz"):
            with gzip.open(os.path.join(d, n)) as f:
                rows += pickle.load(f)["rows"]
    return rows


def ll_acc(z, y):
    pr = np.clip(1 / (1 + np.exp(-np.clip(z, -30, 30))), 1e-7, 1 - 1e-7)
    y = np.asarray(y, float)
    keep = y != 0.5
    return float(-(y * np.log(pr) + (1 - y) * np.log(1 - pr)).mean()), float(((z[keep] > 0) == (y[keep] > 0.5)).mean())


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("dirs", nargs="+")
    ap.add_argument("--mc", type=float, default=0.5, help="share of the Monte Carlo value in the target")
    ap.add_argument("--weight", action="append", default=[], help="DIR=W")
    ap.add_argument("--epochs", type=int, default=10)
    ap.add_argument("--lr", type=float, default=2e-3)
    ap.add_argument("--h1", type=int, default=128)
    ap.add_argument("--h2", type=int, default=64)
    ap.add_argument("--out", default="lorcana/cardnet.json")
    A = ap.parse_args()
    wmap = dict((k, float(v)) for k, v in (x.split("=") for x in A.weight))
    tr, va = [], []
    for d in A.dirs:
        rows = load(d)
        games = sorted({r["game"] for r in rows})
        cut = set(games[int(len(games) * 0.9):])
        w = wmap.get(d, 1.0)
        for r in rows:
            r["w"] = w
            (va if r["game"] in cut else tr).append(r)
        print(f"{d}: {len(rows)} positions from {len(games)} games, weight {w}")

    def target(r):
        return r["y"] if r.get("mc") is None else (1 - A.mc) * r["y"] + A.mc * r["mc"]

    net = cardnet.CardNet(h1=A.h1, h2=A.h2)
    D = [r["d"] for r in tr]; S = [r["s"] for r in tr]
    y = [target(r) for r in tr]; wts = [r["w"] for r in tr]
    Dv = [r["d"] for r in va]; Sv = [r["s"] for r in va]; yv = [r["y"] for r in va]
    print(f"train {len(tr)}, held out {len(va)} positions; target = {1 - A.mc:.2f} result + {A.mc:.2f} MC value")
    net.fit(D, S, y, wts=wts, val=(Dv, Sv, [target(r) for r in va]), epochs=A.epochs, lr=A.lr)
    z = net.predict(Dv, Sv)
    old = valuenet.get().logit_batch(Dv)
    rep = {}
    for name, zz in (("cardnet", z), ("value_net.json", old)):
        rep[name] = ll_acc(np.asarray(zz), yv)
        print(f"  held-out vs real result, {name}: log loss {rep[name][0]:.4f}, accuracy {100 * rep[name][1]:.1f}%")
    mcs = [(i, r["mc"]) for i, r in enumerate(va) if r.get("mc") is not None]
    if mcs:
        i, m = zip(*mcs)
        mm = np.asarray(m)
        ll, acc = ll_acc(np.log(np.clip(mm, 1e-3, 1 - 1e-3) / np.clip(1 - mm, 1e-3, 1)), [yv[k] for k in i])
        print(f"  held-out vs real result, MC value alone: log loss {ll:.4f}, accuracy {100 * acc:.1f}%")
    net.meta = {"dirs": A.dirs, "mc": A.mc, "weights": wmap, "train": len(tr), "held_out": len(va),
                "held_out_report": rep}
    net.save(A.out)
    print(f"-> {A.out}")


if __name__ == "__main__":
    main()

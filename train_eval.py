"""Log positions from many games and fit the learned win-probability model (lorcana/learned.py).

  python train_eval.py gen --games 20000 --ai greedy --out data/positions-greedy.jsonl
  python train_eval.py fit data/positions-*.jsonl --out lorcana/learned_weights.json
  python train_eval.py compare data/positions-test.jsonl   # learned model vs the hand-written formula
"""
import argparse
import json
import math
import multiprocessing as mp
import os
import random

from lorcana.ai import GreedyPolicy, LookaheadPolicy, evaluate
from lorcana.decks import DECKS
from lorcana.engine import Game, GameOver
from lorcana.learned import NAMES, features

POOL = ["porfiry", "porfiry-v1", "amber-steel-worlds", "circle-of-life-worlds", "detectives-worlds",
        "princess-aggro-worlds", "emerald-ruby-worlds", "emerald-amethyst-red"]
LA = {"all_challenges": True, "top_k": 6, "samples": 4, "feat": "all"}


def gen_one(args):
    i, ai, seed = args
    rng = random.Random(seed)
    da, db = rng.choice(POOL), rng.choice(POOL)
    if ai == "greedy":
        pols = [GreedyPolicy(seed * 3 + 1, feat="all"), GreedyPolicy(seed * 3 + 2, feat="all")]
    else:
        pols = [LookaheadPolicy(seed * 3 + 1, **LA), LookaheadPolicy(seed * 3 + 2, **LA)]
    g = Game([DECKS[da], DECKS[db]], pols, seed=seed, first=i % 2)
    rows = []
    try:
        g.setup()
        while not g.ended:
            g.take_turn()
            if not g.ended:
                # position at the end of a turn, from both sides (old formula score kept for comparison)
                for p in (0, 1):
                    rows.append([p, features(g, p), evaluate(g, p), g.turn])
    except GameOver:
        pass
    if g.winner is None:
        return []
    return [{"f": f, "y": int(g.winner == p), "old": old, "t": t, "decks": [da, db][p:] + [da, db][:p], "game": seed}
            for p, f, old, t in rows]


def gen(a):
    os.makedirs(os.path.dirname(a.out) or ".", exist_ok=True)
    jobs = [(i, a.ai, a.seed * 1000003 + i) for i in range(a.games)]
    with open(a.out, "w") as fh, mp.Pool(os.cpu_count()) as pool:
        for rows in pool.imap_unordered(gen_one, jobs, chunksize=8):
            for r in rows:
                fh.write(json.dumps(r) + "\n")


def load_rows(paths):
    rows = []
    for p in paths:
        rows += [json.loads(l) for l in open(p)]
    return rows


def fit(a):
    import numpy as np
    rows = load_rows(a.paths)
    games = sorted({r["game"] for r in rows})
    random.Random(0).shuffle(games)
    test_games = set(games[: len(games) // 5])
    tr = [r for r in rows if r["game"] not in test_games]
    te = [r for r in rows if r["game"] in test_games]
    X = np.array([r["f"] for r in tr], float); y = np.array([r["y"] for r in tr], float)
    mean, std = X.mean(0), X.std(0) + 1e-9
    Z = (X - mean) / std
    w = np.zeros(Z.shape[1]); b = 0.0
    lr, l2 = 0.5, 1e-4
    for it in range(3000):
        p = 1 / (1 + np.exp(-(Z @ w + b)))
        gw = Z.T @ (p - y) / len(y) + l2 * w
        gb = (p - y).mean()
        w -= lr * gw; b -= lr * gb
    def score(rs):
        Xt = (np.array([r["f"] for r in rs], float) - mean) / std
        yt = np.array([r["y"] for r in rs], float)
        pt = 1 / (1 + np.exp(-(Xt @ w + b)))
        ll = -np.mean(yt * np.log(pt + 1e-9) + (1 - yt) * np.log(1 - pt + 1e-9))
        acc = np.mean((pt > 0.5) == (yt > 0.5))
        old = np.array([r["old"] for r in rs]); acc_old = np.mean((old > 0) == (yt > 0.5))
        return ll, acc, acc_old
    ll, acc, acc_old = score(te)
    print(f"train {len(tr)} positions, test {len(te)} (held-out games)")
    print(f"held-out log loss {ll:.3f}; accuracy: learned {100*acc:.1f}%  vs hand-written formula {100*acc_old:.1f}%")
    by_turn = {}
    for r in te:
        by_turn.setdefault(min(r["t"] // 4, 6), []).append(r)
    for k in sorted(by_turn):
        _, ac, ao = score(by_turn[k])
        print(f"  turns {4*k}-{4*k+3}{'+' if k == 6 else ''}: learned {100*ac:.1f}%  formula {100*ao:.1f}%  (n={len(by_turn[k])})")
    for n, wi in sorted(zip(NAMES, w), key=lambda x: -abs(x[1])):
        print(f"  {n:16s} {wi:+.3f}")
    json.dump({"bias": float(b), "w": [float(x) for x in w], "mean": [float(x) for x in mean],
               "std": [float(x) for x in std], "names": NAMES, "positions": len(rows)}, open(a.out, "w"), indent=1)


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd")
    g = sub.add_parser("gen"); g.add_argument("--games", type=int, default=20000); g.add_argument("--ai", default="greedy")
    g.add_argument("--seed", type=int, default=1); g.add_argument("--out", required=True)
    f = sub.add_parser("fit"); f.add_argument("paths", nargs="+"); f.add_argument("--out", default="lorcana/learned_weights.json")
    a = ap.parse_args()
    {"gen": gen, "fit": fit}[a.cmd](a)


if __name__ == "__main__":
    main()

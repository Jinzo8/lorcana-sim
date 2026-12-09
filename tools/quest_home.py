"""Fit the quest-or-stay-home model (lorcana/quest_home.py) on S14 replays: every character that could quest at
the start of its owner's turn (dry, ready, not Reckless), labelled by whether the player quested with it that turn.
Writes lorcana/data/quest_home.json. Held-out check on 10% of games (log loss vs the base rate).

python tools/quest_home.py --data data/human-s14
"""
import argparse
import collections
import gzip
import json
import math
import os
import sys

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from lorcana.cards import CARDS, REPRINTS  # noqa: E402
from lorcana.quest_home import features, NAMES, PATH  # noqa: E402

D = lambda i: CARDS.get(REPRINTS.get(i, i))


def _c(c, opp=False):
    d = D(c["id"])
    out = {"lore": d.lore or 0, "strength": (d.strength or 0) + c.get("str_mod", 0), "willpower": d.willpower or 0,
           "damage": c.get("damage", 0), "evasive": d.evasive, "bodyguard": d.bodyguard}
    if opp:
        out["exerted"] = c.get("exerted", False)
        out["alert"] = d.alert
    return out


def rows(folder):
    games = {}
    for line in open(os.path.join(folder, "games.jsonl")):
        g = json.loads(line)
        if (g.get("quality") or {}).get("from_start"):
            games[g["game_id"]] = g
    path = os.path.join(folder, "decisions.jsonl.gz")
    f = gzip.open(path, "rt") if os.path.exists(path) else open(os.path.join(folder, "decisions.jsonl"))
    first, quested, own = {}, collections.defaultdict(collections.Counter), collections.Counter()
    order = []
    for line in f:
        d = json.loads(line)
        a = d["action"]
        if d["game_id"] not in games or a["kind"] in ("mulligan", "choose_starting_player"):
            continue
        seat = a.get("seat", d.get("seat"))
        k = (d["game_id"], d["turn"], seat)
        if k not in first:
            first[k] = d["state"]
            own[(d["game_id"], seat)] += 1
            order.append((k, own[(d["game_id"], seat)]))
        if a["kind"] == "quest" and a.get("cards"):
            quested[k][a["cards"][0]] += 1
    X, y, gid = [], [], []
    for k, own_turn in order:
        st = first[k]
        me, op = st["players"][k[2]], st["players"][1 - k[2]]
        is_char = lambda c: isinstance(c, dict) and D(c.get("id")) is not None and D(c["id"]).type == "character"
        opp = [_c(c, True) for c in op.get("play") or [] if is_char(c)]
        ready = [c for c in me.get("play") or [] if is_char(c) and c.get("dry") and not c.get("exerted")
                 and not D(c["id"]).reckless]
        q = quested[k].copy()
        for c in ready:
            x = features(_c(c), len(ready), opp, me.get("lore", 0), op.get("lore", 0), own_turn)
            did = q[c["id"]] > 0
            if did:
                q[c["id"]] -= 1
            X.append(x)
            y.append(1.0 if did else 0.0)
            gid.append(k[0])
    return np.array(X, float), np.array(y), gid


def fit(X, y, l2=1e-3, iters=3000, lr=0.5):
    mu, sd = X.mean(0), X.std(0) + 1e-6
    Z = (X - mu) / sd
    w, b = np.zeros(Z.shape[1]), math.log(y.mean() / (1 - y.mean()))
    for _ in range(iters):
        p = 1 / (1 + np.exp(-(Z @ w + b)))
        gw = Z.T @ (p - y) / len(y) + l2 * w
        gb = (p - y).mean()
        w -= lr * gw
        b -= lr * gb
    return {"w": w.tolist(), "b": float(b), "mean": mu.tolist(), "std": sd.tolist()}


def logloss(m, X, y):
    Z = (X - np.array(m["mean"])) / np.array(m["std"])
    p = np.clip(1 / (1 + np.exp(-(Z @ np.array(m["w"]) + m["b"]))), 1e-6, 1 - 1e-6)
    return float(-(y * np.log(p) + (1 - y) * np.log(1 - p)).mean()), float(((p > 0.5) == (y > 0.5)).mean())


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", default="data/human-s14")
    a = ap.parse_args()
    X, y, gid = rows(a.data)
    test = np.array([hash(g) % 10 == 0 for g in gid])
    m = fit(X[~test], y[~test])
    base = y[~test].mean()
    ll0 = float(-(y[test] * math.log(base) + (1 - y[test]) * math.log(1 - base)).mean())
    ll, acc = logloss(m, X[test], y[test])
    print(f"{len(y)} character-turns, quest rate {y.mean():.3f}; held-out log loss {ll:.3f} (base rate {ll0:.3f}), "
          f"accuracy {acc:.3f} (base {max(base, 1 - base):.3f})")
    m = fit(X, y)
    m.update({"_note": "quest or stay home, S14 replays (tools/quest_home.py); logistic on standardised features",
              "names": NAMES, "rows": int(len(y))})
    json.dump(m, open(PATH, "w"), indent=0)
    for n, w in sorted(zip(NAMES, m["w"]), key=lambda t: -abs(t[1])):
        print(f"  {n:10s} {w:+.3f}")


if __name__ == "__main__":
    main()

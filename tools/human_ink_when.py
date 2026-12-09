"""Fit when people ink: P(ink this turn | cards in the inkwell, cards in hand at the start of the turn), from the
S14 replays (tools/human_games.py output). Writes lorcana/data/human_ink_when.json, read by lorcana/ink_when.py.

The table is smoothed toward the inkwell row's rate (SMOOTH pseudo-turns), so thin cells borrow from their row.
Turns are counted from the first logged move of each player's turn: the inkwell before any ink that turn and the
hand after the draw. Only games logged from the start.

python tools/human_ink_when.py --data data/human-s14
"""
import argparse
import collections
import gzip
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
OUT = os.path.join(ROOT, "lorcana", "data", "human_ink_when.json")
MAX_INK, MAX_HAND, SMOOTH = 10, 7, 20.0


def turns(folder, holdout=0):
    games = set()
    for line in open(os.path.join(folder, "games.jsonl")):
        g = json.loads(line)
        if (g.get("quality") or {}).get("from_start"):
            games.add(g["game_id"])
    path = os.path.join(folder, "decisions.jsonl.gz")
    f = gzip.open(path, "rt") if os.path.exists(path) else open(os.path.join(folder, "decisions.jsonl"))
    first, inked = {}, collections.defaultdict(bool)
    for line in f:
        d = json.loads(line)
        a = d["action"]
        if d["game_id"] not in games or a["kind"] in ("mulligan", "choose_starting_player"):
            continue
        k = (d["game_id"], d["turn"], a.get("seat", d.get("seat")))
        if k not in first:
            st = d["state"]["players"][k[2]]
            hand = st["hand_count"] if "hand_count" in st else len(st.get("hand") or [])
            first[k] = (st.get("inkwell_count", 0), hand)
        if a["kind"] == "ink":
            inked[k] = True
    return [(ink, hand, inked[k], k[0]) for k, (ink, hand) in first.items()]


def fit(rows):
    cell = collections.defaultdict(lambda: [0, 0])
    row = collections.defaultdict(lambda: [0, 0])
    for ink, hand, y, _ in rows:
        i, h = min(ink, MAX_INK), min(hand, MAX_HAND)
        cell[(i, h)][0] += y
        cell[(i, h)][1] += 1
        row[i][0] += y
        row[i][1] += 1
    table = {}
    for i in range(MAX_INK + 1):
        r = (row[i][0] + 1) / (row[i][1] + 2)
        for h in range(MAX_HAND + 1):
            k, n = cell[(i, h)]
            p = 0.0 if h == 0 else (k + SMOOTH * r) / (n + SMOOTH)
            table[f"{i},{h}"] = round(p, 4)
    return table


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", default="data/human-s14")
    ap.add_argument("--out", default=OUT)
    a = ap.parse_args()
    rows = turns(a.data)
    # held-out check: fit on 90% of games, log loss on the rest vs the inkwell-only rate
    import math
    test = [r for r in rows if hash(r[3]) % 10 == 0]
    train = [r for r in rows if hash(r[3]) % 10 != 0]
    t = fit(train)
    base = collections.Counter()
    nb = collections.Counter()
    for ink, _, y, _ in train:
        base[min(ink, MAX_INK)] += y
        nb[min(ink, MAX_INK)] += 1
    ll = lambda p, y: -math.log(max(1e-6, p if y else 1 - p))
    l1 = sum(ll(t[f"{min(i, MAX_INK)},{min(h, MAX_HAND)}"], y) for i, h, y, _ in test) / len(test)
    l0 = sum(ll((base[min(i, MAX_INK)] + 1) / (nb[min(i, MAX_INK)] + 2), y) for i, h, y, _ in test) / len(test)
    print(f"{len(rows)} turns; held-out log loss {l1:.3f} (inkwell only: {l0:.3f})")
    table = fit(rows)
    json.dump({"_note": "P(ink this turn | inkwell, hand at turn start), S14 replays, tools/human_ink_when.py",
               "turns": len(rows), "max_ink": MAX_INK, "max_hand": MAX_HAND, "p": table},
              open(a.out, "w"), indent=0)
    print("wrote", a.out)


if __name__ == "__main__":
    main()

"""Fit the v2 human move model (lorcana/humannet.py) and compare it with the v1 net on the same held-out games.

Same positions and the same 90/10 split by game id as tools/human_policy.py (main-phase, non-ink, mover's hand
known, human move legal in the sim, 2+ choices). Each position is featurized once for both models and cached.

python tools/human_policy2.py --data data/human --rows data/human/rows2.pkl.gz          # featurize + train + report
python tools/human_policy2.py --rows data/human/rows2.pkl.gz --hidden 0                  # linear v2 (ablation)

Writes lorcana/data/human_policy2.json and prints one JSON line of held-out results.
"""
import argparse
import gzip
import json
import multiprocessing as mp
import os
import pickle
import sys
from collections import Counter

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tools"))

from ai_agreement import human_key, sim_key, usable  # noqa: E402
from human_games import queue_ok  # noqa: E402
from human_policy import held_out  # noqa: E402

OUT = os.path.join(ROOT, "lorcana", "data", "human_policy2.json")


def featurize(d):
    """(game_id, v1 (dense, rows), v2 (dense, rows), target, turn) for one decision, or None."""
    from advisor.state import build_game
    from lorcana import encode as E
    from lorcana.ai import GreedyPolicy
    from lorcana.humannet import raw_rows
    from gen_data import action_rows
    hk = human_key(d["action"])
    if hk[0] == "ink":
        return None
    seat = d["seat"]
    pols = [GreedyPolicy(1), GreedyPolicy(2)]
    try:
        g, _, _ = build_game(dict(d["state"]), pols, seed=1)
        g.state_check()
        acts = [a for a in g.legal_actions() if a[0] != "ink"]
    except Exception:
        return None
    keys = [sim_key(g, a) for a in acts]
    if hk not in keys or len(set(keys)) < 2:
        return None
    try:
        rows = action_rows(pols[seat], g, seat, acts)
        dense, _ = E.encode(g, seat)
        v2 = raw_rows(g, seat, acts, [r[3] for r in rows])
    except Exception:
        return None
    return d["game_id"], (dense, rows), v2, keys.index(hk), g.turn


def _job(line):
    return featurize(json.loads(line))


def load_rows(args):
    if args.rows and os.path.exists(args.rows):
        with gzip.open(args.rows) as f:
            return pickle.load(f)
    keep = set()
    with open(os.path.join(args.data, "games.jsonl"), encoding="utf-8") as f:
        for line in f:
            g = json.loads(line)
            if queue_ok(g.get("queue"), args.queue):
                keep.add(g["game_id"])
    lines = []
    with open(os.path.join(args.data, "decisions.jsonl"), encoding="utf-8") as f:
        for line in f:
            d = json.loads(line)
            if d["game_id"] in keep and usable(d) and d["action"]["kind"] != "ink":
                lines.append(line)
    if args.limit:
        lines = lines[:args.limit]
    print(f"{len(lines)} usable non-ink positions in {len(keep)} games; featurizing", file=sys.stderr)
    with mp.Pool(args.jobs) as pool:
        rows = [r for r in pool.imap(_job, lines, chunksize=64) if r is not None]
    if args.rows:
        with gzip.open(args.rows, "wb") as f:
            pickle.dump(rows, f)
    return rows


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--data", default="data/human")
    ap.add_argument("--queue", default="S14", help="formats to featurize and train on ('' = every game)")
    ap.add_argument("--eval-queue", default="S14", help="formats the validation and held-out scores use")
    ap.add_argument("--rows", default=None)
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--jobs", type=int, default=os.cpu_count())
    ap.add_argument("--epochs", type=int, default=12)
    ap.add_argument("--hidden", type=int, default=32)
    ap.add_argument("--lr", type=float, default=3e-3)
    ap.add_argument("--l2", type=float, default=1e-5)
    ap.add_argument("--min-count", type=int, default=3, help="cards seen fewer times share the 'unknown' slot")
    ap.add_argument("--v1", action="store_true", help="also refit the v1 net on the same rows for comparison")
    ap.add_argument("--no-gain", action="store_true",
                    help="zero the greedy-gain features (a rules-only net that search AIs without ai.py's evaluation can use)")
    ap.add_argument("--rating-input", action="store_true", help="give the net the mover's rating as an input")
    ap.add_argument("--min-rating", type=float, default=None, help="train only on moves by players rated at least this")
    ap.add_argument("--eval-min-rating", type=float, default=None,
                    help="validation and held-out scores only on moves by players rated at least this")
    ap.add_argument("--out", default=OUT)
    args = ap.parse_args()
    import numpy as np
    from lorcana.humannet import HumanNet
    rows = load_rows(args)
    qof, rof = {}, {}   # game -> format, game -> rating of the player whose moves we have (the replay owner)
    with open(os.path.join(args.data, "games.jsonl"), encoding="utf-8") as f:
        for line in f:
            g = json.loads(line)
            qof[g["game_id"]] = g.get("queue")
            rof[g["game_id"]] = next((pl.get("rating") for pl in g["players"] if pl.get("me")), None)
    def rated(gid, lo):
        r = rof.get(gid)
        return lo is None or (isinstance(r, (int, float)) and r >= lo)
    ev = lambda gid: queue_ok(qof.get(gid), args.eval_queue) and rated(gid, args.eval_min_rating)
    rows = [r for r in rows if queue_ok(qof.get(r[0]), args.queue)]   # a cached rows file may hold more formats
    te = [r for r in rows if held_out(r[0]) and ev(r[0])]
    # epochs are picked on a separate 10% of games, so the held-out score is untouched by training choices
    va = [r for r in rows if held_out(r[0], 0.2) and not held_out(r[0]) and ev(r[0])]
    tr = [r for r in rows if not held_out(r[0], 0.2) and rated(r[0], args.min_rating)]
    print(f"{len(rows)} positions: {len(tr)} train, {len(va)} validation, {len(te)} held out", file=sys.stderr)
    res = {"positions": len(rows), "train": len(tr), "validation": len(va), "held_out": len(te),
           "avg_moves": round(sum(len(r[2][1]) for r in rows) / max(1, len(rows)), 1)}
    res["greedy_top1"] = round(sum(int(np.argmax([x[3] for x in r[1][1]])) == r[3] for r in te) / max(1, len(te)), 3)
    if args.v1:
        from lorcana.nets import PolicyNet
        v1 = PolicyNet()
        v1.fit([(r[1][0], r[1][1], r[3]) for r in tr], val=[(r[1][0], r[1][1], r[3]) for r in va],
               log=lambda m: print("v1" + m, file=sys.stderr))
        res["v1_top1"] = round(v1.top1([(r[1][0], r[1][1], r[3]) for r in te]), 3)
    else:
        from lorcana import nets
        v1 = nets.load(os.path.join(ROOT, "lorcana", "data", "human_policy.json"))
        res["v1_shipped_top1"] = round(v1.top1([(r[1][0], r[1][1], r[3]) for r in te]), 3)
        res["v1_shipped_top3"] = round(v1.topk([(r[1][0], r[1][1], r[3]) for r in te], 3), 3)
    if args.no_gain:
        def strip(v2):
            return v2[0], [(k, c, t, [0.0] * 4 + list(phi[4:])) for k, c, t, phi in v2[1]]
        rows = [(r[0], r[1], strip(r[2]), r[3], r[4]) for r in rows]
        tr = [r for r in rows if not held_out(r[0], 0.2) and rated(r[0], args.min_rating)]
        va = [r for r in rows if held_out(r[0], 0.2) and not held_out(r[0]) and ev(r[0])]
        te = [r for r in rows if held_out(r[0])]
        res["no_gain"] = True
    cnt = Counter(c for r in tr for _, c, t, _ in r[2][1] for c in (c, t) if c)
    vocab = sorted(c for c, n in cnt.items() if n >= args.min_count)
    net = HumanNet(vocab, hidden=args.hidden, no_gain=args.no_gain, rating_input=args.rating_input)
    from lorcana.humannet import rating_ctx
    ctx = (lambda gid: rating_ctx(rof.get(gid))) if args.rating_input else (lambda gid: [])
    dtr = [(r[2][0] + ctx(r[0]), r[2][1], r[3]) for r in tr]
    dte = [(r[2][0] + ctx(r[0]), r[2][1], r[3]) for r in te]
    dva = [(r[2][0] + ctx(r[0]), r[2][1], r[3]) for r in va]
    net.fit(dtr, epochs=args.epochs, lr=args.lr, l2=args.l2, val=dva, log=lambda m: print(m, file=sys.stderr))
    res.update({"v2_top1": round(net.topk(dte, 1), 3), "v2_top3": round(net.topk(dte, 3), 3),
                "v2_nll": round(net.nll(dte), 3), "vocab": len(vocab), "hidden": args.hidden,
                "rating_input": args.rating_input, "min_rating": args.min_rating, "eval_min_rating": args.eval_min_rating})
    by = {}
    zs = net._logits_all(dte)
    for (gid, a, b, t, turn), z in zip(te, zs):
        k = b[1][t][0]
        by.setdefault(k, [0, 0])
        by[k][0] += 1
        by[k][1] += int(np.argmax(z)) == t
    from lorcana.encode import KINDS
    res["v2_by_kind"] = {KINDS[k]: f"{h}/{n}" for k, (n, h) in sorted(by.items())}
    print(json.dumps(res))
    with open(args.out, "w") as f:
        json.dump(net.to_json(), f)


if __name__ == "__main__":
    main()

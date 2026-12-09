"""Fit a policy net to real players' moves (behaviour cloning) and see how often it picks the human's move.

Reads tools/human_games.py's output (games.jsonl + decisions.jsonl). Every usable main-phase decision (the
mover's hand is known, the human's move is legal in the sim, 2+ choices; same filter as tools/ai_agreement.py)
becomes a policy row in tools/gen_data.py's format: the position's dense features and, per legal non-ink move,
its kind, card, challenged card and one-step greedy score gain; the target is the human's move. Inking is
left to the ink model (lorcana/human_ink.py).

Games are split 90/10 by game id, so no game sits on both sides. The report compares, on the held-out
positions, the net's top-1 / top-3 with the greedy AI's pick (highest one-step score).

python tools/human_policy.py --data data/human                    # featurize + train, writes lorcana/data/human_policy.json
python tools/human_policy.py --data data/human --rows rows.pkl.gz # cache the featurized rows (reused if present)
"""
import argparse
import gzip
import hashlib
import json
import multiprocessing as mp
import os
import pickle
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tools"))

from ai_agreement import human_key, sim_key, usable  # noqa: E402
from human_games import queue_ok  # noqa: E402

OUT = os.path.join(ROOT, "lorcana", "data", "human_policy.json")


def held_out(game_id, frac=0.1):
    return int(hashlib.md5(game_id.encode()).hexdigest()[:8], 16) / 0xFFFFFFFF < frac


def featurize(d):
    """(game_id, dense, rows, target index, n moves) for one decision, or None."""
    from advisor.state import build_game
    from lorcana import encode as E
    from lorcana.ai import GreedyPolicy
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
    except Exception:
        return None
    return d["game_id"], dense, rows, keys.index(hk), len(acts)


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
    ap.add_argument("--queue", default="S14")
    ap.add_argument("--rows", default=None, help="cache file for the featurized rows (.pkl.gz)")
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--jobs", type=int, default=os.cpu_count())
    ap.add_argument("--epochs", type=int, default=6)
    ap.add_argument("--no-gain", action="store_true", help="leave the greedy score gain out of the net's input")
    ap.add_argument("--out", default=OUT)
    args = ap.parse_args()
    import numpy as np
    from lorcana.nets import PolicyNet
    rows = load_rows(args)
    tr = [(d, r, t) for gid, d, r, t, _ in rows if not held_out(gid)]
    te = [(d, r, t) for gid, d, r, t, _ in rows if held_out(gid)]
    print(f"{len(rows)} positions: {len(tr)} train, {len(te)} held out", file=sys.stderr)
    greedy = sum(int(np.argmax([x[3] for x in r])) == t for _, r, t in te) / max(1, len(te))
    net = PolicyNet(use_gain=not args.no_gain)
    net.fit(tr, epochs=args.epochs, val=te, log=lambda m: print(m, file=sys.stderr))
    top1, top3 = net.top1(te), net.topk(te, 3)
    print(json.dumps({"positions": len(rows), "train": len(tr), "held_out": len(te), "greedy_top1": round(greedy, 3),
                      "net_top1": round(top1, 3), "net_top3": round(top3, 3),
                      "avg_moves": round(sum(n for *_, n in rows) / max(1, len(rows)), 1)}))
    with open(args.out, "w") as f:
        json.dump(net.to_json(), f)


if __name__ == "__main__":
    main()

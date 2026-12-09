"""Human games -> training data for the learned nets (lorcana/nets.py), in tools/gen_data.py's format.

    python tools/human_data.py --replays data/replays --out data/human-nets            # every replay
    python tools/human_data.py --queue S14 --min-rating 1600 --out data/human-s14-1600
    python tools/train_nets.py value  data/human-nets --out results/human-nets/value.json
    python tools/train_nets.py policy data/human-nets --no-gain --out results/human-nets/policy.json

AlphaGo learned from human games before self-play; this is that step. Each duels.ink replay (tools/human_games.py
reads them, with match-history.json for format and ratings) is replayed move by move in the sim. For every move made
by the replay's own player (the seat whose hand is visible; the opponent's hand is hidden in a replay, so their
legal moves can't be rebuilt), it saves:
- a value row: (dense, card bag, result) from lorcana/encode.py, result 1 if that player won the game, else 0;
- a policy row: (dense, one (kind, card, target, 0.0) row per legal sim move, index of the move the human made,
  result). The greedy-gain column is 0, so train the policy net with --no-gain (a rules-only net, which ISMCTS
  and Megatron can use without ai.py).
- an opponent-side value row ("value_opp", kept apart so training can use or drop them: train_nets.py --opp):
  the same position from the other seat, with that seat's hand left out of the card bag (only its size is known),
  result 1 if the other seat won.
Moves the sim can't reproduce (illegal, unknown cards, unmatched) are skipped; "diverged" moves (legal, but the
result differs a little, usually a choice inside an ability) are kept. Turn ends are included.

Saved per part of --chunk replays (part0000.pkl.gz, ...; existing parts are skipped, so a stopped run resumes),
each with "meta": one line per game (id, queue, ratings, decisions kept / skipped). tools/train_nets.py holds out
the last 10% of parts. Replays are sorted by file name, so the held-out games are a fixed set.
"""
import argparse
import glob
import gzip
import multiprocessing as mp
import os
import pickle
import re
import sys
from collections import Counter

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tools"))

A = None
PATHS = []
HISTORY = {}


def _init(args, paths, history):
    global A, PATHS, HISTORY
    A, PATHS, HISTORY = args, paths, history


def opp_value_row(g, p, res):
    """The position seen from the other seat (not p), labelled with its result. Its hand isn't visible in the
    replay (the sim fills it with guesses), so its hand cards are left out of the bag; only the hand size is kept
    (in the dense part), as for the hidden side everywhere else."""
    from lorcana import encode as E
    dense, sparse = E.encode(g, 1 - p)
    nc = len(E.vocab()) + 1   # zone 0 ("my_hand") is indices [0, nc)
    return dense, [i for i in sparse if i >= nc], 1.0 - res


def rows_for_game(path):
    import human_games as H
    from advisor.state import build_game
    from lorcana import encode as E
    h = H.history_for(HISTORY, path)
    if A.queue and not H.queue_ok(h and H.history_queue(h), A.queue):
        return None, Counter({"skipped: queue": 1})
    rec, ds = H.build_replay_game(path, sim=True, capture=True)
    if h:
        H.apply_history(rec, h)
    if rec.get("winner") not in (0, 1):
        return None, Counter({"skipped: no result": 1})
    ratings = [p.get("rating") for p in rec["players"]]
    val, pol, opp_val, st = [], [], [], Counter()
    for d in ds:
        if not d.get("focus") or d["seat"] not in (0, 1):
            continue
        r = ratings[d["seat"]]
        if A.min_rating and not (isinstance(r, (int, float)) and r >= A.min_rating):
            st["skipped: rating"] += 1
            continue
        kind = d["action"]["kind"]
        res = 1.0 if rec["winner"] == d["seat"] else 0.0
        if kind == "mulligan":
            continue
        if kind == "end":
            st_ = d["state"]
            if st_.get("phase") not in (None, "main") or st_.get("prompt") or st_.get("active") != d["seat"]:
                st["skipped: end not in main phase"] += 1
                continue
            try:
                g, _, _ = build_game(st_, H._policies(d["i"]), seed=d["i"])
                legal = g.legal_actions()
            except Exception:
                st["skipped: end position not built"] += 1
                continue
            if ("end",) not in legal:
                st["skipped: end not legal"] += 1
                continue
            cap = {"game": g, "seat": d["seat"], "legal": legal, "action": ("end",)}
        else:
            cap = d.get("_sim")
            if not cap:
                det = str(d.get("sim_detail") or "")
                det = det if d.get("sim_check") == "skipped" else det.split(" ")[0]
                st[f"skipped: {d.get('sim_check')} ({kind}: {det[:70]})"] += 1
                continue
        g, p, legal, a = cap["game"], cap["seat"], cap["legal"], cap["action"]
        try:
            dense, sparse = E.encode(g, p)
        except Exception:
            st["skipped: encode failed"] += 1
            continue
        val.append((dense, sparse, res))
        if A.opp:
            try:
                opp_val.append(opp_value_row(g, p, res))
            except Exception:
                st["opp row: encode failed"] += 1
        if len(legal) >= 2 and a in legal:
            rows = [(E.action_kind(x), *E.action_cards(g, x), 0.0) for x in legal]
            pol.append((dense, rows, legal.index(a), res))
        st[f"kept: {d.get('sim_check', 'end')}"] += 1
    meta = {"game_id": rec["game_id"], "file": os.path.basename(path), "queue": rec.get("queue"),
            "ratings": ratings, "winner": rec["winner"], "value_rows": len(val), "policy_rows": len(pol), "opp_value_rows": len(opp_val)}
    return (val, pol, opp_val, meta), st


def part(k):
    path = os.path.join(A.out, f"part{k:04d}.pkl.gz")
    if os.path.exists(path):
        return k, None, Counter()
    val, pol, opp, meta, st = [], [], [], [], Counter()
    for p in PATHS[k * A.chunk:(k + 1) * A.chunk]:
        try:
            r, s = rows_for_game(p)
        except Exception as e:
            r, s = None, Counter({f"skipped: {type(e).__name__}": 1})
        st.update(s)
        if r:
            val += r[0]
            pol += r[1]
            opp += r[2]
            meta.append(r[3])
    with gzip.open(path + ".tmp", "wb") as f:
        pickle.dump({"value": val, "policy": pol, "value_opp": opp, "ai": "human", "meta": meta}, f)
    os.replace(path + ".tmp", path)
    return k, (len(meta), len(val), len(pol), len(opp)), st


def main():
    global A
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--replays", default="data/replays")
    ap.add_argument("--out", default="data/human-nets")
    ap.add_argument("--queue", default="", help="only games whose queue starts with this (e.g. S14); default all")
    ap.add_argument("--min-rating", type=float, default=0, help="only moves by players rated at least this")
    ap.add_argument("--chunk", type=int, default=25, help="replays per saved part")
    ap.add_argument("--limit", type=int, default=0, help="first N replays only (testing)")
    ap.add_argument("--procs", type=int, default=0)
    ap.add_argument("--no-opp", dest="opp", action="store_false",
                    help="don't save opponent-side value rows (value_opp: each kept position seen from the other "
                         "seat, its hand left out, labelled with that seat's result)")
    A = ap.parse_args()
    import human_games as H
    paths = sorted(set(glob.glob(os.path.join(A.replays, "**", "*.replay.gz"), recursive=True) +
                       glob.glob(os.path.join(A.replays, "*.json"))))
    paths = [p for p in paths if os.path.basename(p) != "match-history.json"
             and not re.search(r"_p[3-9]\.replay\.gz$", os.path.basename(p))]
    if A.limit:
        paths = paths[:A.limit]
    history = H.load_history(A.replays)
    os.makedirs(A.out, exist_ok=True)
    n = (len(paths) + A.chunk - 1) // A.chunk
    print(f"{len(paths)} replays, {n} parts of {A.chunk}", flush=True)
    tot, games, nv, npol, nopp = Counter(), 0, 0, 0, 0
    with mp.Pool(A.procs or None, initializer=_init, initargs=(A, paths, history)) as pool:
        for k, r, st in pool.imap_unordered(part, range(n)):
            tot.update(st)
            if r is None:
                print(f"  part {k}: already done", flush=True)
                continue
            games += r[0]; nv += r[1]; npol += r[2]; nopp += r[3]
            print(f"  part {k}: {r[0]} games, {r[1]} positions, {r[2]} decisions, {r[3]} opponent-side", flush=True)
    print(f"done: {games} games, {nv} value rows, {npol} policy rows, {nopp} opponent-side value rows (new parts only)")
    for k, v in sorted(tot.items()):
        print(f"  {k}: {v}")


if __name__ == "__main__":
    main()

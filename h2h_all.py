"""Head-to-head of two AI configs across every deck pairing (incl. mirrors), both seats, both play orders.

python h2h_all.py NEW OLD --games 200
Each config: {"ai": "lookahead"|"greedy", "kw": {policy options}, "w": {evaluation weights} | "base" | "path.json"}.
(Default weights come from lorcana/eval_weights.json; "base" = the PR #2 hand-picked set.)
Games come in blocks of 4 on one seed: new AI as P0/P1 x going first/second, so luck mostly cancels.
"""
import argparse, itertools, json, math, multiprocessing as mp
from collections import defaultdict
from lorcana.ai import BASE_W, GreedyPolicy, LookaheadPolicy, load_weights
from lorcana.decks import DECKS
from lorcana.engine import Game

AIS = {"greedy": GreedyPolicy, "lookahead": LookaheadPolicy}
A = None
NAMES = list(DECKS)
PAIRS = list(itertools.combinations(NAMES, 2)) + [(n, n) for n in NAMES]


def weights(w):
    """w: dict of overrides, "base" (PR #2 hand-picked values), or a path to a weights JSON file."""
    if w == "base":
        return dict(BASE_W)
    if isinstance(w, str):
        return load_weights(w)
    return w


def make(cfg, seed):
    return AIS[cfg.get("ai", "lookahead")](seed, w=weights(cfg.get("w")), **cfg.get("kw", {}))


def one(i):
    new, old = json.loads(A.new), json.loads(A.old)
    block, k = divmod(i, 4)
    da, db = PAIRS[block % len(PAIRS)]
    new_seat, first = k % 2, k // 2
    pols = [make(new, i * 13 + 1), make(old, i * 13 + 2)]
    if new_seat == 1:
        pols = pols[::-1]
    g = Game([DECKS[da], DECKS[db]], pols, seed=A.seed + block, first=first)
    w = g.play_game()
    sc = 1.0 if w == new_seat else 0.0 if w is not None else 0.5
    new_deck = da if new_seat == 0 else db
    return sc, new_deck, (da, db), g.turn


def main():
    global A
    ap = argparse.ArgumentParser()
    ap.add_argument("new"); ap.add_argument("old")
    ap.add_argument("--games", type=int, default=200)
    ap.add_argument("--seed", type=int, default=777000)
    A = ap.parse_args()
    with mp.Pool() as p:
        r = p.map(one, range(A.games), chunksize=2)
    sc = sum(x[0] for x in r) / len(r)
    print(f"new {A.new} vs old {A.old}: new scores {100*sc:.1f}% +/- {196*math.sqrt(0.25/len(r)):.1f} over {len(r)} games"
          f", avg {sum(x[3] for x in r)/len(r):.1f} turns", flush=True)
    by = defaultdict(list)
    for s, d, pair, _ in r:
        by[d].append(s)
    print("  by new AI's deck: " + ", ".join(f"{d} {100*sum(v)/len(v):.0f}% ({len(v)})" for d, v in by.items()))


if __name__ == "__main__":
    main()

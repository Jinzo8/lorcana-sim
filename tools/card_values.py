"""P11: build lorcana/data/card_values.json, matchup-aware card values.

Plays fast greedy games for every ordered deck pairing (both play orders) and records, per player, the first
10 cards (kept opening 7 + the next 3 in the deck after the mulligan) and the winner. For each deck, opposing
deck and card: value = win rate with the card among the first 10 - win rate without, in points, shrunk by
n / (n + shrink) where n is the smaller of the two game counts.

python tools/card_values.py --games 60            # games per ordered pairing and play order
python tools/card_values.py --games 60 --decks porfiry amber-steel-worlds detectives-worlds circle-of-life-worlds
"""
import argparse
import json
import multiprocessing as mp
import os
import sys
from collections import defaultdict

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

OUT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "lorcana", "data", "card_values.json")


def one(job):
    from lorcana.ai import GreedyPolicy
    from lorcana.decks import DECKS
    from lorcana.engine import Game, GameOver
    a, b, first, seed = job
    g = Game([DECKS[a], DECKS[b]], [GreedyPolicy(seed * 2 + 1), GreedyPolicy(seed * 2 + 2)], seed=seed, first=first)
    try:
        g.setup()
        first10 = [sorted({g.c(u).def_id for u in g.players[q].hand + g.players[q].deck[:3]}) for q in (0, 1)]
        while not g.ended:
            g.take_turn()
    except GameOver:
        pass
    return a, b, first10, g.winner


def main():
    from lorcana.decks import DECKS
    ap = argparse.ArgumentParser()
    ap.add_argument("--games", type=int, default=60)
    ap.add_argument("--decks", nargs="*", default=None)
    ap.add_argument("--shrink", type=float, default=40.0)
    ap.add_argument("--seed", type=int, default=31000)
    ap.add_argument("--workers", type=int, default=os.cpu_count())
    ap.add_argument("--out", default=OUT)
    args = ap.parse_args()
    decks = args.decks or list(DECKS)
    jobs = []
    s = args.seed
    for a in decks:
        for b in decks:
            for first in (0, 1):
                for _ in range(args.games):
                    s += 1
                    jobs.append((a, b, first, s))
    # stats[deck][opp][card] = [wins_with, n_with]; base[deck][opp] = [wins, n]
    stats = defaultdict(lambda: defaultdict(lambda: defaultdict(lambda: [0, 0])))
    base = defaultdict(lambda: defaultdict(lambda: [0, 0]))
    with mp.Pool(args.workers) as pool:
        for k, (a, b, first10, w) in enumerate(pool.imap_unordered(one, jobs, chunksize=8)):
            for q, (me, op) in enumerate(((a, b), (b, a))):
                won = 1 if w == q else 0
                base[me][op][0] += won
                base[me][op][1] += 1
                for c in first10[q]:
                    st = stats[me][op][c]
                    st[0] += won
                    st[1] += 1
            if (k + 1) % 500 == 0:
                print(f"{k + 1}/{len(jobs)} games", flush=True)
    out = {"_note": f"tools/card_values.py --games {args.games}: win points with the card in the first 10 cards "
                    f"minus without, shrunk by n/(n+{args.shrink}). Read by lorcana/card_values.py (P11)."}
    for me in stats:
        out[me] = {}
        for op in stats[me]:
            W, N = base[me][op]
            row = {}
            for c, (wc, nc) in stats[me][op].items():
                n_wo = N - nc
                if nc == 0 or n_wo == 0:
                    continue
                gap = 100.0 * (wc / nc - (W - wc) / n_wo)
                n = min(nc, n_wo)
                row[c] = round(gap * n / (n + args.shrink), 2)
            out[me][op] = row
    with open(args.out, "w") as f:
        json.dump(out, f, indent=0, sort_keys=True)
    print("wrote", args.out)


if __name__ == "__main__":
    main()

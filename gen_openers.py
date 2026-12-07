"""Keep-7 games over every deck pairing (both seats, both play orders) to learn opening-hand values.

python gen_openers.py --games 3000 --out results/round4/keep7-all-decks.jsonl
Both players keep their first 7 cards, so each card's effect on winning can be measured (build_mull_tables.py).
"""
import argparse, itertools, json, multiprocessing as mp
from lorcana.ai import LookaheadPolicy
from lorcana.decks import DECKS
from lorcana.engine import Game

NAMES = list(DECKS)
PAIRS = list(itertools.combinations(NAMES, 2)) + [(n, n) for n in NAMES]
SEED = 5200000


def one(i):
    block, first = divmod(i, 2)
    da, db = PAIRS[block % len(PAIRS)]
    g = Game([DECKS[da], DECKS[db]], [LookaheadPolicy(i * 7 + 1, mull="keep7"), LookaheadPolicy(i * 7 + 2, mull="keep7")],
             seed=SEED + block, first=first)
    w = g.play_game()
    return {"i": i, "decks": [da, db], "first": first, "winner": w, "turns": g.turn,
            "dealt": [g.opening[0]["dealt"], g.opening[1]["dealt"]]}


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--games", type=int, default=3000); ap.add_argument("--out", required=True)
    ap.add_argument("--resume", action="store_true")
    a = ap.parse_args()
    import os
    done = {json.loads(l)["i"] for l in open(a.out)} if a.resume and os.path.exists(a.out) else set()
    todo = [i for i in range(a.games) if i not in done]
    with open(a.out, "a") as f, mp.Pool() as p:
        for r in p.imap_unordered(one, todo, chunksize=2):
            f.write(json.dumps(r) + "\n"); f.flush()

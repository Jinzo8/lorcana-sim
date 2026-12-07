"""Generate keep-7 games for the mulligan model: both players keep their first 7 cards.

python -m mulligan.gen_openers --games 6000 --out results/mulligan/keep7-all.jsonl
Every game gives two labelled opening hands (one per deck). Pairings cycle through every deck pair
(mirrors included) with play order alternating, so each deck sees each opponent on the play and draw.
"""
import argparse, itertools, json, multiprocessing as mp, os, time
from lorcana.ai import LookaheadPolicy
from lorcana.decks import DECKS
from lorcana.engine import Game

NAMES = list(DECKS)
PAIRS = list(itertools.combinations(NAMES, 2)) + [(n, n) for n in NAMES]


def one(args):
    i, seed0 = args
    da, db = PAIRS[(i // 2) % len(PAIRS)]
    first = i % 2
    seed = seed0 + i
    pols = [LookaheadPolicy(seed * 31 + 1, mull="keep7"), LookaheadPolicy(seed * 31 + 2, mull="keep7")]
    g = Game([DECKS[da], DECKS[db]], pols, seed=seed, first=first)
    w = g.play_game()
    return {"i": i, "decks": [da, db], "first": first, "winner": w, "turns": g.turn,
            "lore": [g.players[0].lore, g.players[1].lore],
            "hands": [g.opening[0]["dealt"], g.opening[1]["dealt"]]}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--games", type=int, default=1000)
    ap.add_argument("--start", type=int, default=0)
    ap.add_argument("--seed", type=int, default=5_000_000)
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    os.makedirs(os.path.dirname(a.out), exist_ok=True)
    t0 = time.time()
    with open(a.out, "a") as f, mp.Pool() as pool:
        for k, r in enumerate(pool.imap_unordered(one, [(i, a.seed) for i in range(a.start, a.start + a.games)], chunksize=4)):
            f.write(json.dumps(r) + "\n"); f.flush()
            if (k + 1) % 500 == 0:
                print(f"{k+1} games, {time.time()-t0:.0f}s", flush=True)


if __name__ == "__main__":
    main()

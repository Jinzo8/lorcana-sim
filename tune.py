"""Self-play tuning: Porfiry's evaluation weights, going second vs a fixed opponent.

python tune.py '{"opp_mult":1.3}' --games 3000 [--ai greedy] [--first 1]
Prints Porfiry's win rate for the variant. Same seeds for every variant (common random numbers).
"""
import argparse, json, multiprocessing as mp, math
from lorcana.ai import GreedyPolicy, LookaheadPolicy
from lorcana.decks import DECKS
from lorcana.engine import Game

AIS = {"greedy": GreedyPolicy, "lookahead": LookaheadPolicy}
ARGS = None


def one(i):
    a = ARGS
    w = json.loads(a.w)
    kw = json.loads(a.kw)
    pa = AIS[a.ai](i * 7 + 1, w=w, **kw)
    pb = AIS[a.ai](i * 7 + 2, w=json.loads(a.opp_w))
    g = Game([DECKS[a.deck_a], DECKS[a.deck_b]], [pa, pb], seed=a.seed + i, first=a.first)
    return 1 if g.play_game() == 0 else 0


def main():
    global ARGS
    ap = argparse.ArgumentParser()
    ap.add_argument("w")
    ap.add_argument("--opp-w", default="{}")
    ap.add_argument("--kw", default="{}", help="extra policy options for Porfiry, e.g. {\"top_k\":6}")
    ap.add_argument("--games", type=int, default=3000)
    ap.add_argument("--ai", default="greedy")
    ap.add_argument("--first", type=int, default=1)   # 1 = Porfiry (seat 0) goes second
    ap.add_argument("--deck-a", default="porfiry")
    ap.add_argument("--deck-b", default="amber-steel-worlds")
    ap.add_argument("--seed", type=int, default=500000)
    ARGS = ap.parse_args()
    with mp.Pool() as p:
        r = p.map(one, range(ARGS.games), chunksize=16)
    wr = sum(r) / len(r)
    print(f"{ARGS.w} {ARGS.kw:40s} win {100*wr:5.1f}% +/- {196*math.sqrt(wr*(1-wr)/len(r)):.1f}")


if __name__ == "__main__":
    main()

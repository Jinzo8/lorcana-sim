"""Fit P(win) = sigmoid(eval / T) from greedy self-play positions (start of each turn, mover's view).
python analysis/calibrate_eval.py 200"""
import sys, math, multiprocessing as mp, itertools
sys.path.insert(0, ".")
from lorcana.ai import GreedyPolicy, evaluate
from lorcana.decks import DECKS
from lorcana.engine import Game, GameOver
NAMES = list(DECKS); PAIRS = list(itertools.combinations_with_replacement(NAMES, 2))

def one(i):
    da, db = PAIRS[i % len(PAIRS)]
    g = Game([DECKS[da], DECKS[db]], [GreedyPolicy(i), GreedyPolicy(i + 1)], seed=900000 + i)
    pts = []
    try:
        g.setup()
        while not g.ended:
            g.begin_turn()
            p = g.active
            pts.append((p, g.turn, evaluate(g, p, mover=p)))
            pol = g.policies[p]
            while True:
                a = pol.choose_action(g, p, g.legal_actions())
                if a[0] == "end": break
                g.do(a)
            g.end_turn()
    except GameOver:
        pass
    return [(e, t, 1.0 if g.winner == p else 0.0 if g.winner is not None else 0.5) for p, t, e in pts]

if __name__ == "__main__":
    n = int(sys.argv[1]) if len(sys.argv) > 1 else 200
    with mp.Pool() as pool:
        data = [x for r in pool.map(one, range(n)) for x in r]
    def nll(T, b=0.0):
        s = 0
        for e, _, y in data:
            q = min(max(1 / (1 + math.exp(-max(-50, min(50, e / T + b)))), 1e-6), 1 - 1e-6)
            s -= y * math.log(q) + (1 - y) * math.log(1 - q)
        return s / len(data)
    best, bb = min(((T, b) for T in [5, 8, 10, 12, 15, 20, 25, 30, 40, 60] for b in [x / 10 for x in range(-5, 11)]),
                   key=lambda tb: nll(*tb))
    print(len(data), "positions; best T", best, "bias", bb, "nll", round(nll(best, bb), 4))
    for lo, hi in [(-999, -30), (-30, -15), (-15, -5), (-5, 5), (5, 15), (15, 30), (30, 999)]:
        b = [y for e, _, y in data if lo <= e < hi]
        if b: print(f"eval [{lo},{hi}): n={len(b)} win={sum(b)/len(b):.2f} model={1/(1+math.exp(-((lo+hi)/2 if abs(lo)<999 and abs(hi)<999 else (lo if hi==999 else hi))/best-bb)):.2f}")

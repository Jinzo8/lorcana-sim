"""Who's the beatdown? Per deck pairing, which deck wins the long games (has "inevitability").

python tools/role_table.py --games 400            # greedy self-play, every pairing, both seats
Writes lorcana/data/role_table.json: {deck: {opp: edge}}, edge = deck's win rate in the longest quarter
of games minus its win rate in the shorter games, in [-1, 1]. Positive = the longer the game, the better
this deck does (it has inevitability: play control). Negative = it is the beatdown and must race.
Measured as a shift, not a level, so a deck that loses every game still has a role. Also prints win rates.
Caveat: long games are partly selected (games go long when the faster deck stumbled), so the table
is a guide to role, not a pure measure of deck strength.
"""
import argparse, itertools, json, multiprocessing as mp, os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from lorcana.ai import GreedyPolicy
from lorcana.decks import DECKS
from lorcana.engine import Game

NAMES = list(DECKS)
PAIRS = list(itertools.combinations(NAMES, 2))


def one(job):
    a, b, i = job
    g = Game([DECKS[a], DECKS[b]], [GreedyPolicy(i * 7 + 1), GreedyPolicy(i * 7 + 2)], seed=31000 + i, first=i % 2)
    w = g.play_game()
    return a, b, w, g.turn


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--games", type=int, default=400)
    ap.add_argument("--q", type=float, default=0.75, help="long game = turns at or above this quantile")
    ap.add_argument("--out", default=os.path.join("lorcana", "data", "role_table.json"))
    A = ap.parse_args()
    jobs = [(a, b, i) for a, b in PAIRS for i in range(A.games)]
    with mp.Pool() as p:
        res = p.map(one, jobs, chunksize=20)
    table = {n: {} for n in NAMES}
    rows = []
    for a, b in PAIRS:
        rs = [(w, t) for x, y, w, t in res if (x, y) == (a, b)]
        ts = sorted(t for _, t in rs)
        cut = ts[int(A.q * (len(ts) - 1))]
        long = [w for w, t in rs if t >= cut]
        short = [w for w, t in rs if t < cut]
        wl = sum(1.0 if w == 0 else 0.5 if w is None else 0.0 for w in long) / max(1, len(long))
        ws = sum(1.0 if w == 0 else 0.5 if w is None else 0.0 for w in short) / max(1, len(short))
        wa = sum(1.0 if w == 0 else 0.5 if w is None else 0.0 for w, _ in rs) / len(rs)
        table[a][b] = round(wl - ws, 3)
        table[b][a] = round(ws - wl, 3)
        rows.append((a, b, wa, ws, wl, cut, len(long)))
    os.makedirs(os.path.dirname(A.out), exist_ok=True)
    with open(A.out, "w") as f:
        json.dump({"_note": "edge = deck's win rate in long games (turns >= %.0f%% quantile of the pairing) minus in shorter games; "
                            "positive = has inevitability (play control), negative = the beatdown. tools/role_table.py, "
                            "greedy self-play, %d games per pairing." % (100 * A.q, A.games), **table}, f, indent=1)
    print(f"{'deck A':24} {'deck B':24} {'A all':>6} {'A short':>7} {'A long':>6} {'long>=':>6}")
    for a, b, wa, ws, wl, cut, n in rows:
        print(f"{a:24} {b:24} {100*wa:6.1f} {100*ws:7.1f} {100*wl:6.1f} {cut:6d}  (n={n})")


if __name__ == "__main__":
    main()

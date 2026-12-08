"""Metagame: which deck to bring, from the sim's own matchup results.

Choosing a deck for an event is a game between players over a matchup matrix. This builds the matrix from
logged games, then reports (1) each deck's average win rate against an even field, (2) the Nash mix: the
mixture of decks no opponent mix can beat (the deck-choice strategy that can't be exploited), and (3) the
best deck against a field you expect (--field deck=share,...).

    python analysis/metagame.py results/bo3/*.jsonl results/sim100-new-ai.jsonl
    python analysis/metagame.py results/bo3/*.jsonl --field amber-steel-worlds=0.4,porfiry=0.3,detectives-worlds=0.3
    python analysis/metagame.py --sim 40 --ai optimus --out results/metagame/optimus-40.jsonl   # play fresh games

Reads any JSON-lines file whose records have deck_a, deck_b and winner (0 = deck_a, 1 = deck_b, null = draw),
and best-of-3 records (results/bo3) whose "games" list holds one record per game. Mirrors count 50%.
Matchups with fewer than --min games are left out of the Nash mix (shown as "?").
The Nash mix is found by regret matching (no extra packages); --iters sets its accuracy.
"""
import argparse, itertools, json, math, multiprocessing as mp, os, sys
from collections import defaultdict

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)


def read_games(paths):
    out = []
    for path in paths:
        with open(path) as f:
            for line in f:
                if not line.strip():
                    continue
                r = json.loads(line)
                if "deck_a" not in r:
                    continue
                for gm in r.get("games") or [r]:
                    if "winner" in gm:
                        out.append((r["deck_a"], r["deck_b"], gm["winner"]))
    return out


def matrix(games):
    win = defaultdict(float)
    n = defaultdict(int)
    for a, b, w in games:
        if a == b:
            continue
        s = 0.5 if w is None else 1.0 if w == 0 else 0.0
        win[(a, b)] += s
        win[(b, a)] += 1 - s
        n[(a, b)] += 1
        n[(b, a)] += 1
    decks = sorted({a for a, _, _ in games} | {b for _, b, _ in games})
    return decks, win, n


def nash(decks, M, iters):
    """Symmetric zero-sum game with payoff M[i][j] - 0.5: regret matching, average strategy."""
    k = len(decks)
    reg = [0.0] * k
    avg = [0.0] * k
    for _ in range(iters):
        pos = [max(r, 0.0) for r in reg]
        z = sum(pos)
        x = [v / z for v in pos] if z > 0 else [1.0 / k] * k
        for i in range(k):
            avg[i] += x[i]
        u = [sum(M[i][j] * x[j] for j in range(k)) for i in range(k)]
        ev = sum(x[i] * u[i] for i in range(k))
        for i in range(k):
            reg[i] += u[i] - ev
    z = sum(avg)
    return [v / z for v in avg]


def sim_one(job):
    from lorcana.decks import DECKS
    from lorcana.engine import Game
    import h2h_all
    da, db, cfg, seed, first = job
    pols = [h2h_all.make(h2h_all.config(cfg), seed * 2 + 1), h2h_all.make(h2h_all.config(cfg), seed * 2 + 2)]
    g = Game([DECKS[da], DECKS[db]], pols, seed=seed, first=first)
    w = g.play_game()
    return {"deck_a": da, "deck_b": db, "first": first, "winner": w, "turns": g.turn, "seed": seed}


def simulate(A):
    from lorcana.decks import DECKS
    names = A.decks.split(",") if A.decks else list(DECKS)
    jobs = []
    for k, (da, db) in enumerate(itertools.combinations(names, 2)):
        for i in range(A.sim):
            jobs.append((da, db, A.ai, 880000 + 1000 * k + i // 2, i % 2))
    os.makedirs(os.path.dirname(A.out) or ".", exist_ok=True)
    with mp.Pool() as pool, open(A.out, "a") as f:
        for n, r in enumerate(pool.imap_unordered(sim_one, jobs), 1):
            f.write(json.dumps(r) + "\n")
            f.flush()
            if n % 50 == 0:
                print(f"  ...{n}/{len(jobs)} games", flush=True)
    return [A.out]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("files", nargs="*")
    ap.add_argument("--field", help="expected field, e.g. amber-steel-worlds=0.4,porfiry=0.6")
    ap.add_argument("--min", type=int, default=20, help="games a matchup needs to be used")
    ap.add_argument("--iters", type=int, default=20000)
    ap.add_argument("--sim", type=int, default=0, help="play this many games per deck pairing first (alternating who goes first)")
    ap.add_argument("--ai", default="optimus", help="AI for --sim (h2h_all.py config syntax)")
    ap.add_argument("--decks", help="comma-separated decks for --sim (default: every deck)")
    ap.add_argument("--out", default="results/metagame/games.jsonl")
    A = ap.parse_args()
    files = list(A.files)
    if A.sim:
        files += simulate(A)
    games = read_games(files)
    decks, win, n = matrix(games)
    ok = [d for d in decks if all(n[(d, e)] >= A.min for e in decks if e != d)]
    print(f"{len(games)} games, {len(decks)} decks\n")
    print("Row deck's win rate against column deck (games):")
    print(" " * 24 + "".join(f"{d[:12]:>13s}" for d in decks))
    for a in decks:
        cells = []
        for b in decks:
            if a == b:
                cells.append(f"{'50%':>13s}")
            elif n[(a, b)]:
                cells.append(f"{100 * win[(a, b)] / n[(a, b)]:6.0f}% ({n[(a, b)]:3d})")
            else:
                cells.append(f"{'?':>13s}")
        print(f"{a:24s}" + "".join(f"{c:>13s}" for c in cells))
    print("\nAverage against an even field of the other decks:")
    for a in sorted(decks, key=lambda a: -sum(win[(a, b)] / n[(a, b)] for b in decks if b != a and n[(a, b)])):
        rates = [win[(a, b)] / n[(a, b)] for b in decks if b != a and n[(a, b)]]
        print(f"  {a:24s} {100 * sum(rates) / len(rates):5.1f}%  ({len(rates)} matchups)")
    if len(ok) >= 2:
        M = [[0.0 if a == b else win[(a, b)] / n[(a, b)] - 0.5 for b in ok] for a in ok]
        x = nash(ok, M, A.iters)
        print(f"\nNash deck mix (decks with {A.min}+ games in every matchup; no opposing mix beats it):")
        for d, v in sorted(zip(ok, x), key=lambda t: -t[1]):
            if v >= 0.005:
                print(f"  {d:24s} {100 * v:5.1f}%")
        worst = min(sum(M[i][j] * x[i] for i in range(len(ok))) for j in range(len(ok)))
        print(f"  worst case for the mix: {100 * (0.5 + worst):.1f}% against the best single deck (50% = exact equilibrium)")
    else:
        print(f"\nNash mix needs 2+ decks with {A.min}+ games in every matchup (lower --min or play more with --sim)")
    if A.field:
        field = {k: float(v) for k, v in (x.split("=") for x in A.field.split(","))}
        z = sum(field.values())
        print("\nWin rate against your expected field (mirrors 50%):")
        res = []
        for a in decks:
            tot, wsum = 0.0, 0.0
            for b, share in field.items():
                if a == b:
                    wsum += 0.5 * share; tot += share
                elif n[(a, b)]:
                    wsum += win[(a, b)] / n[(a, b)] * share; tot += share
            if tot >= 0.999 * z:
                res.append((wsum / tot, a))
        for v, a in sorted(res, reverse=True):
            print(f"  {a:24s} {100 * v:5.1f}%")


if __name__ == "__main__":
    main()

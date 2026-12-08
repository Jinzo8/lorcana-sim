"""P8 + P9: the metagame layer.

Plays every ordered deck pairing in both play orders and writes:
- results/meta/matrix.json   win rate of each deck vs each deck (both orders pooled) and the going-first edge
- lorcana/data/play_draw.json going-first edge per pairing (win points), read by strategy.play_or_draw (P9)
- a Nash mix over decks: the deck choice nobody can beat on average (fictitious play on the zero-sum
  matrix win% - 50). Printed with each deck's expected win rate against the field.
- with --write-prior: lorcana/data/meta_share.json, the opponent-deck prior used by lorcana/opponent.py before
  any card is seen. Give --shares deck=0.3,... for the real meta (e.g. from tournament results), else the Nash mix.

python tools/meta.py --games 40                          # greedy AI, fast
python tools/meta.py --games 20 --ai '{"ai":"lookahead"}'   # stronger, much slower
python tools/meta.py --from results/meta/matrix.json --write-prior --shares amber-steel-worlds=0.3,porfiry=0.2
"""
import argparse
import json
import multiprocessing as mp
import os
import sys
from collections import defaultdict

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)


def make(cfg, seed):
    from h2h_all import AIS, weights
    return AIS[cfg.get("ai", "greedy")](seed, w=weights(cfg.get("w")), **cfg.get("kw", {}))


def one(job):
    from lorcana.decks import DECKS
    from lorcana.engine import Game
    a, b, first, seed, cfg = job
    g = Game([DECKS[a], DECKS[b]], [make(cfg, seed * 2 + 1), make(cfg, seed * 2 + 2)], seed=seed, first=first)
    return a, b, first, g.play_game()


def nash(decks, M, iters=20000):
    """Fictitious play on the symmetric zero-sum game with payoff M[a][b] - 0.5."""
    n = len(decks)
    counts = [1.0] * n
    for _ in range(iters):
        tot = sum(counts)
        mix = [c / tot for c in counts]
        best = max(range(n), key=lambda i: sum(mix[j] * (M[decks[i]][decks[j]] - 0.5) for j in range(n)))
        counts[best] += 1.0
    tot = sum(counts)
    return {d: counts[i] / tot for i, d in enumerate(decks)}


def build(args):
    from lorcana.decks import DECKS
    decks = args.decks or list(DECKS)
    cfg = json.loads(args.ai)
    jobs, s = [], args.seed
    for a in decks:
        for b in decks:
            if a == b:
                continue
            for first in (0, 1):
                for _ in range(args.games):
                    s += 1
                    jobs.append((a, b, first, s, cfg))
    res = defaultdict(lambda: [0, 0, 0, 0])   # (a, b) -> [wins first, games first, wins second, games second]
    with mp.Pool(args.workers) as pool:
        for k, (a, b, first, w) in enumerate(pool.imap_unordered(one, jobs, chunksize=4)):
            if w is None:
                continue
            for me, op, seat in ((a, b, 0), (b, a, 1)):
                r = res[(me, op)]
                won = 1 if w == seat else 0
                if first == seat:
                    r[0] += won; r[1] += 1
                else:
                    r[2] += won; r[3] += 1
            if (k + 1) % 200 == 0:
                print(f"{k + 1}/{len(jobs)} games", flush=True)
    M, edge = {}, {}
    for a in decks:
        M[a], edge[a] = {a: 0.5}, {}
        for b in decks:
            if a == b:
                continue
            wf, nf, ws, ns = res[(a, b)]
            M[a][b] = (wf + ws) / max(1, nf + ns)
            edge[a][b] = round(100.0 * (wf / max(1, nf) - ws / max(1, ns)), 1)
    return decks, M, edge


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--games", type=int, default=40, help="games per ordered pairing and play order")
    ap.add_argument("--decks", nargs="*")
    ap.add_argument("--ai", default='{"ai":"greedy"}')
    ap.add_argument("--seed", type=int, default=52000)
    ap.add_argument("--workers", type=int, default=os.cpu_count())
    ap.add_argument("--from", dest="src", help="reuse a saved matrix.json instead of playing")
    ap.add_argument("--out", default=os.path.join(ROOT, "results", "meta", "matrix.json"))
    ap.add_argument("--no-play-draw", action="store_true", help="don't write lorcana/data/play_draw.json")
    ap.add_argument("--write-prior", action="store_true", help="write lorcana/data/meta_share.json")
    ap.add_argument("--shares", default=None, help="real meta shares, deck=share,... (default: the Nash mix)")
    args = ap.parse_args()
    if args.src:
        d = json.load(open(args.src))
        decks, M, edge = d["decks"], d["win"], d["first_edge"]
    else:
        decks, M, edge = build(args)
        os.makedirs(os.path.dirname(args.out), exist_ok=True)
        json.dump({"decks": decks, "win": M, "first_edge": edge, "games": args.games, "ai": args.ai},
                  open(args.out, "w"), indent=1)
        print("wrote", args.out)
        if not args.no_play_draw:
            # per-pairing edges from a few dozen games are noisy (+/- 15 points at 40 games): shrink each toward
            # the deck's average edge over all opponents, n / (n + 80) with n = games per seat
            k = args.games / (args.games + 80.0)
            shrunk = {}
            for a in edge:
                mean = sum(edge[a].values()) / max(1, len(edge[a]))
                shrunk[a] = {b: round(k * v + (1 - k) * mean, 1) for b, v in edge[a].items()}
            pd = dict(shrunk, _note=f"tools/meta.py --games {args.games} --ai {args.ai}: win points from going "
                                    f"first vs second, per deck and opposing deck, shrunk toward the deck's "
                                    f"average (P9)")
            path = os.path.join(ROOT, "lorcana", "data", "play_draw.json")
            json.dump(pd, open(path, "w"), indent=1, sort_keys=True)
            print("wrote", path)
    mix = nash(decks, M)
    print("\nNash mix over decks (deck choice no single deck beats on average):")
    for d, w in sorted(mix.items(), key=lambda x: -x[1]):
        field = sum(mix[o] * M[d][o] for o in decks)
        print(f"  {d:28s} {100 * w:5.1f}%   vs the Nash field {100 * field:5.1f}%")
    print("\nWin rate vs a uniform field:")
    for d in sorted(decks, key=lambda d: -sum(M[d][o] for o in decks if o != d)):
        print(f"  {d:28s} {100 * sum(M[d][o] for o in decks if o != d) / (len(decks) - 1):5.1f}%")
    if args.write_prior:
        if args.shares:
            shares = {k: float(v) for k, v in (x.split("=") for x in args.shares.split(","))}
        else:
            shares = mix
        z = sum(shares.values())
        out = {k: round(v / z, 4) for k, v in shares.items()}
        out["_note"] = "Opponent-deck prior before any card is seen (lorcana/opponent.py meta_prior). " + \
                       ("Real meta shares." if args.shares else "Nash mix from tools/meta.py.")
        path = os.path.join(ROOT, "lorcana", "data", "meta_share.json")
        json.dump(out, open(path, "w"), indent=1, sort_keys=True)
        print("wrote", path)


if __name__ == "__main__":
    main()

"""Self-play tuning of the evaluation weights with CMA-ES (pip install cma).

python tune_cma.py --gens 40 --games 600 [--ai greedy] [--out results/tuning/run1]

Each candidate weight set plays --games games against a fixed reference AI (default: the PR #2
hand-picked weights, BASE_W) over every deck pairing incl. mirrors, both seats and both play
orders (blocks of 4 games on one seed, like h2h_all.py). All candidates of a generation share
the same seeds (common random numbers); seeds change every generation so it can't overfit them.
Search space: positive weights are tuned as base * exp(x * scale), so x=0 is the reference set.
Writes <out>.pkl (full CMA-ES state; rerun with --resume to continue from the last generation), <out>.log (one line per generation) and <out>.json (CMA mean = best estimate so far,
in eval_weights.json format). Greedy self-play is ~60 games/s on 4 cores; lookahead is ~0.7.
"""
import argparse, itertools, json, math, multiprocessing as mp, os, pickle, time
import numpy as np
import cma
from lorcana.ai import BASE_W, GreedyPolicy, LookaheadPolicy
from lorcana.decks import DECKS
from lorcana.engine import Game

AIS = {"greedy": GreedyPolicy, "lookahead": LookaheadPolicy}
NAMES = list(DECKS)
PAIRS = list(itertools.combinations(NAMES, 2)) + [(n, n) for n in NAMES]

# name: (kind, scale, lo, hi). "log": base*exp(scale*x); "add": base + scale*x. Then clipped to [lo, hi].
SPACE = {
    "lore_lin": ("log", 0.4, 0.5, 10), "lore_sq": ("log", 0.6, 0.0, 0.5),
    "race": ("log", 0.5, 0.0, 20), "race_cap": ("log", 0.3, 1.0, 10), "race_future": ("log", 0.5, 0.0, 3),
    "lore_h": ("log", 0.5, 0.0, 6), "c_lore": ("log", 0.4, 0.2, 5), "c_str": ("log", 0.5, 0.0, 2),
    "c_wp": ("log", 0.5, 0.0, 2), "c_cost": ("log", 0.5, 0.0, 2), "opp_mult": ("log", 0.25, 0.3, 3),
    "threat_ahead": ("add", 0.2, 0.0, 1.0), "threat_behind": ("add", 0.2, 0.0, 1.0),
    "opp_threat": ("add", 0.2, 0.0, 1.0), "hand": ("log", 0.5, 0.0, 4), "ink": ("log", 0.5, 0.0, 4),
    "ink_over7": ("log", 0.6, 0.0, 2), "ink_drop": ("log", 0.5, 0.0, 3), "shield": ("add", 1.0, -1.0, 5),
}
KEYS = list(SPACE)
A = None


def decode(x, ref):
    w = {}
    for k, xi in zip(KEYS, x):
        kind, sc, lo, hi = SPACE[k]
        v = ref[k] * math.exp(sc * xi) if kind == "log" else ref[k] + sc * xi
        w[k] = round(float(min(hi, max(lo, v))), 4)
    return w


def one(job):
    w_new, w_ref, seed, i = job
    block, k = divmod(i, 4)
    da, db = PAIRS[block % len(PAIRS)]
    new_seat, first = k % 2, k // 2
    pols = [AIS[A.ai](seed * 31 + i * 13 + 1, w=w_new), AIS[A.ai](seed * 31 + i * 13 + 2, w=w_ref)]
    if new_seat == 1:
        pols = pols[::-1]
    g = Game([DECKS[da], DECKS[db]], pols, seed=seed + block, first=first)
    win = g.play_game()
    return 1.0 if win == new_seat else 0.0 if win is not None else 0.5


def score_all(pool, ws, ref, seed, games):
    jobs = [(w, ref, seed, i) for w in ws for i in range(games)]
    r = pool.map(one, jobs, chunksize=8)
    return [sum(r[j * games:(j + 1) * games]) / games for j in range(len(ws))]


def main():
    global A
    ap = argparse.ArgumentParser()
    ap.add_argument("--gens", type=int, default=40)
    ap.add_argument("--games", type=int, default=600)
    ap.add_argument("--ai", default="greedy")
    ap.add_argument("--sigma", type=float, default=0.6)
    ap.add_argument("--popsize", type=int, default=0)
    ap.add_argument("--seed", type=int, default=9100000)
    ap.add_argument("--ref", default=None, help="reference weights JSON (default: BASE_W)")
    ap.add_argument("--start", default=None, help="start from this weights JSON instead of the reference")
    ap.add_argument("--out", default="results/tuning/cma")
    ap.add_argument("--resume", action="store_true", help="continue from <out>.pkl")
    A = ap.parse_args()
    ref = dict(BASE_W)
    if A.ref:
        ref.update({k: v for k, v in json.load(open(A.ref)).items() if not k.startswith("_")})
    x0 = [0.0] * len(KEYS)
    if A.start:
        st = json.load(open(A.start))
        for j, k in enumerate(KEYS):
            kind, sc, lo, hi = SPACE[k]
            if k in st:
                x0[j] = (math.log(max(st[k], 1e-3) / ref[k]) / sc if kind == "log" and ref[k] > 0
                         else (st[k] - ref[k]) / sc)
    opts = {"seed": 1, "verbose": -9, "bounds": [-4, 4]}
    if A.popsize:
        opts["popsize"] = A.popsize
    es, start_gen = cma.CMAEvolutionStrategy(x0, A.sigma, opts), 0
    if A.resume and os.path.exists(A.out + ".pkl"):
        es, start_gen = pickle.load(open(A.out + ".pkl", "rb"))
        print(f"resumed at gen {start_gen}", flush=True)
    log = open(A.out + ".log", "a")
    with mp.Pool() as pool:
        for gen in range(start_gen, A.gens):
            t = time.time()
            xs = es.ask()
            ws = [dict(ref, **decode(x, ref)) for x in xs]
            sc = score_all(pool, ws, ref, A.seed + gen * 1000, A.games)
            es.tell(xs, [-s for s in sc])
            mean_w = decode(es.mean, ref)
            line = (f"gen {gen:3d}  best {100*max(sc):5.1f}%  avg {100*np.mean(sc):5.1f}%  "
                    f"sigma {es.sigma:.3f}  {time.time()-t:5.0f}s  mean {json.dumps(mean_w)}")
            print(line, flush=True); log.write(line + "\n"); log.flush()
            json.dump(dict(_note=f"CMA-ES mean after gen {gen}, {A.ai} self-play vs reference", **mean_w),
                      open(A.out + ".json", "w"), indent=1)
            pickle.dump((es, gen + 1), open(A.out + ".pkl.tmp", "wb"))
            os.replace(A.out + ".pkl.tmp", A.out + ".pkl")


if __name__ == "__main__":
    main()

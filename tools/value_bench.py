"""Benchmark Megatron with the value network against old Megatron and Optimus.

  python tools/value_bench.py --a '{"value": true}' --b megatron --games 240 --out results/value/new_vs_old
  python tools/value_bench.py --a '{"value": true}' --b optimus --games 240 --out results/value/new_vs_opt

--a: MCTSPolicy options for the tested player (JSON). --b: "megatron" (the original, value=None), "optimus", or JSON
options for a second Megatron. Blocks of 4 games share a seed: both AIs play both decks of a pairing, in
both play orders, so luck and deck strength cancel out. Deck pairings include mirrors.
Writes <out>.jsonl (one line per game) and prints A's win rate with a 95% interval.
"""
import argparse, itertools, json, math, multiprocessing as mp, os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from lorcana.ai import LookaheadPolicy
from lorcana.decks import DECKS
from lorcana.engine import Game
from lorcana.mcts import MCTSPolicy

A = None


def make(spec, seed):
    if spec == "optimus":
        return LookaheadPolicy(seed)
    if spec == "megatron":   # the original Megatron, without the value net
        return MCTSPolicy(seed, value=None)
    return MCTSPolicy(seed, **json.loads(spec))


def one(i):
    names = A.decks.split(",")
    pairs = list(itertools.combinations(names, 2)) + [(n, n) for n in names]
    block, k = divmod(i, 4)
    da, db = pairs[block % len(pairs)]
    a_seat, first = k % 2, k // 2
    seed = A.seed + block
    pols = [make(A.a, seed * 13 + 1 + a_seat), make(A.b, seed * 13 + 2 - a_seat)]
    if a_seat == 1:
        pols = pols[::-1]
    g = Game([DECKS[da], DECKS[db]], pols, seed=seed, first=first)
    w = g.play_game()
    return {"i": i, "seed": seed, "decks": [da, db], "a_seat": a_seat, "first": first, "winner": w,
            "a_deck": [da, db][a_seat], "b_deck": [da, db][1 - a_seat],
            "a_won": None if w is None else int(w == a_seat), "turns": g.turn}


def summary(rs):
    d = [r for r in rs if r["a_won"] is not None]
    n = len(d)
    if not n:
        return "no games"
    p = sum(r["a_won"] for r in d) / n
    se = math.sqrt(max(p * (1 - p), 1e-9) / n)
    return f"A wins {100 * p:.1f}% of {n} (95% CI {100 * (p - 1.96 * se):.1f}-{100 * (p + 1.96 * se):.1f}), draws {len(rs) - n}"


def main():
    global A
    ap = argparse.ArgumentParser()
    ap.add_argument("--a", default='{"value": true}')
    ap.add_argument("--b", default="megatron")
    ap.add_argument("--decks", default="princess-aggro-worlds,emerald-ruby-worlds,emerald-amethyst-red")
    ap.add_argument("--games", type=int, default=240)
    ap.add_argument("--seed", type=int, default=770000)
    ap.add_argument("--procs", type=int, default=os.cpu_count())
    ap.add_argument("--out", required=True)
    A = ap.parse_args()
    os.makedirs(os.path.dirname(A.out) or ".", exist_ok=True)
    rs = []
    with mp.Pool(A.procs) as pool, open(A.out + ".jsonl", "w") as fh:
        for r in pool.imap_unordered(one, range(A.games), chunksize=1):
            rs.append(r)
            fh.write(json.dumps(r) + "\n"); fh.flush()
            if len(rs) % 24 == 0:
                print(f"{len(rs)}/{A.games}: {summary(rs)}", flush=True)
    print(f"A = {A.a}  B = {A.b}")
    print("overall:", summary(rs))
    for dk in A.decks.split(","):
        print(f"  A on {dk}: {summary([r for r in rs if r['a_deck'] == dk])}")


if __name__ == "__main__":
    main()

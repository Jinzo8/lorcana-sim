"""Emerald/Ruby Leviathan plan test: the same deals with the plan on and off for the Emerald/Ruby side.

python tools/lev_test.py --seeds 8 --opp optimus --out results/lev-plan/optimus.jsonl
Emerald/Ruby is played by Optimus (lev on vs off); the opponent (Optimus or Megatron, current defaults) plays
each of the other decks, both play orders. Paired by deal, so deck and shuffle luck cancel.
"""
import argparse, json, multiprocessing as mp, os, sys, time
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from lorcana.ai import LookaheadPolicy
from lorcana.mcts import MCTSPolicy
from lorcana.decks import DECKS
from lorcana.engine import Game

ER = "emerald-ruby-worlds"
OPPS = [d for d in DECKS if d not in (ER, "porfiry-v1")]
A = None


def one(job):
    seed, opp, first, lev = job
    o = MCTSPolicy(seed * 31 + 2) if A.opp == "megatron" else LookaheadPolicy(seed * 31 + 2)
    g = Game([DECKS[ER], DECKS[opp]], [LookaheadPolicy(seed * 31 + 1, lev=lev), o], seed=seed, first=first)
    w = g.play_game()
    return {"seed": seed, "opp": opp, "first": first, "lev": lev, "win": w == 0, "lore": [g.players[0].lore, g.players[1].lore], "turns": g.turn}


def _init(a):
    global A
    A = a


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--seeds", type=int, default=8)
    ap.add_argument("--seed0", type=int, default=5000)
    ap.add_argument("--opp", default="optimus")
    ap.add_argument("--lev", type=float, default=1.0)
    ap.add_argument("--out", required=True)
    A = ap.parse_args()
    jobs = [(A.seed0 + s, d, f, l) for s in range(A.seeds) for d in OPPS for f in (0, 1) for l in (A.lev, 0.0)]
    os.makedirs(os.path.dirname(A.out), exist_ok=True)
    t0 = time.time()
    with mp.Pool(os.cpu_count(), initializer=_init, initargs=(A,)) as pool, open(A.out, "w") as f:
        for k, r in enumerate(pool.imap_unordered(one, jobs)):
            f.write(json.dumps(r) + "\n"); f.flush()
    rs = [json.loads(l) for l in open(A.out)]
    for l in (A.lev, 0.0):
        sub = [r for r in rs if r["lev"] == l]
        print(f"lev={l}: E/R wins {sum(r['win'] for r in sub)}/{len(sub)}, avg E/R lore {sum(r['lore'][0] for r in sub)/len(sub):.1f}")
    for d in OPPS:
        print(f"  vs {d:24s} on {sum(r['win'] for r in rs if r['opp']==d and r['lev']==A.lev)}  off {sum(r['win'] for r in rs if r['opp']==d and r['lev']==0.0)}")
    print(f"{time.time()-t0:.0f}s")

"""Paired test of the soft combo value (lorcana/combo_value.py) on Emerald/Ruby games.

One AI (--pilot megatron|optimus) plays Emerald/Ruby against the other AI (defaults) on every other deck,
both play orders, same seeds with the combo term on and off. Only the E/R pilot's term changes, and the term
is 0 for decks without The Leviathan, so these games are the only ones it can move.

python tools/combo_check.py --pilot megatron --w 1.0 --seeds 6 --out results/combo-value/mega.jsonl
"""
import argparse, json, multiprocessing as mp, os, sys, time
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from lorcana.ai import LookaheadPolicy
from lorcana.mcts import MCTSPolicy
from lorcana.decks import DECKS
from lorcana.engine import Game

ER = "emerald-ruby-worlds"
A = None


def run(job):
    opp, seed, first, on = job
    w = A.w if on else 0.0
    if A.pilot == "megatron":
        er = MCTSPolicy(seed * 13 + 2, combo_w=w)
        ot = LookaheadPolicy(seed * 13 + 1)
    else:
        er = LookaheadPolicy(seed * 13 + 1, w={"combo_value": w})
        ot = MCTSPolicy(seed * 13 + 2)
    g = Game([DECKS[ER], DECKS[opp]], [er, ot], seed=seed, first=first, log=True)
    t0 = time.time()
    win = g.play_game()
    lines = g.log_lines
    lev = sum(1 for x in lines if x.startswith(f"T") and " P0:" in x and "IT'S A MACHINE" in x)
    dev_ink = sum(1 for x in lines if " P0: inks Retro Evolution Device" in x)
    olaf_ink = sum(1 for x in lines if " P0: inks Olaf" in x)
    return {"pilot": A.pilot, "w": w, "on": on, "opp": opp, "seed": seed, "first": first, "win": win == 0,
            "draw": win is None, "lore": g.players[0].lore, "opp_lore": g.players[1].lore, "turns": g.turn,
            "wipes": lev, "dev_inked": dev_ink, "olaf_inked": olaf_ink, "secs": round(time.time() - t0, 1)}


def _init(a):
    global A
    A = a


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--pilot", default="megatron")
    ap.add_argument("--w", type=float, default=1.0)
    ap.add_argument("--seeds", type=int, default=6)
    ap.add_argument("--seed", type=int, default=7700000)
    ap.add_argument("--out", required=True)
    A = ap.parse_args()
    os.makedirs(os.path.dirname(A.out), exist_ok=True)
    done = set()
    if os.path.exists(A.out):
        for ln in open(A.out):
            r = json.loads(ln); done.add((r["opp"], r["seed"], r["first"], r["on"]))
    opps = [d for d in DECKS if d != ER]
    jobs = [(o, A.seed + k, f, on) for k in range(A.seeds) for o in opps for f in (0, 1) for on in (True, False)
            if (o, A.seed + k, f, on) not in done]
    print(len(done), "done,", len(jobs), "to run", flush=True)
    with mp.Pool(os.cpu_count(), initializer=_init, initargs=(A,)) as pool, open(A.out, "a") as f:
        for i, r in enumerate(pool.imap_unordered(run, jobs)):
            f.write(json.dumps(r) + "\n"); f.flush()
            if (i + 1) % 20 == 0:
                print(i + 1, "/", len(jobs), flush=True)

"""Small Megatron vs Optimus check for one Optimus deck against every deck in DECKS (Megatron's side), with
Optimus options to compare on the same seeds (paired: same deals, same first player).

python tools/er_check.py --deck emerald-ruby-worlds --games 6 --variant on='{}' --variant off='{"er_plan": false}'
"""
import argparse, json, multiprocessing as mp, os, sys, time
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from lorcana.ai import LookaheadPolicy
from lorcana.mcts import MCTSPolicy
from lorcana.decks import DECKS, EXTRA_DECKS
from lorcana.engine import Game

ALL = dict(DECKS, **EXTRA_DECKS)


def run(job):
    deck, opp, seed, first, name, kw = job
    g = Game([ALL[opp], ALL[deck]], [MCTSPolicy(seed * 13 + 2), LookaheadPolicy(seed * 13 + 1, **kw)],
             seed=seed, first=first)
    w = g.play_game()
    return {"variant": name, "opp": opp, "seed": seed, "first": first,
            "win": w == 1, "lore": g.players[1].lore, "opp_lore": g.players[0].lore, "turns": g.turn}


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--deck", default="emerald-ruby-worlds")
    ap.add_argument("--games", type=int, default=6, help="games per opponent deck and variant")
    ap.add_argument("--seed", type=int, default=1230000)
    ap.add_argument("--variant", action="append", default=[], help="name=JSON Optimus kwargs")
    ap.add_argument("--out")
    A = ap.parse_args()
    variants = [(v.split("=", 1)[0], json.loads(v.split("=", 1)[1])) for v in A.variant] or [("on", {})]
    jobs = [(A.deck, opp, A.seed + 100 * i + k, k % 2, name, kw)
            for i, opp in enumerate(DECKS) for k in range(A.games) for name, kw in variants]
    t0 = time.time()
    with mp.Pool() as p:
        res = p.map(run, jobs, chunksize=1)
    if A.out:
        with open(A.out, "w") as f:
            for r in res:
                f.write(json.dumps(r) + "\n")
    print(f"{A.deck}: {len(res)} games in {time.time() - t0:.0f}s")
    for name, _ in variants:
        rs = [r for r in res if r["variant"] == name]
        line = " ".join(f"{o.split('-')[0][:8]}:{sum(r['win'] for r in rs if r['opp'] == o)}/{sum(r['opp'] == o for r in rs)}"
                        for o in DECKS)
        print(f"  {name:6s} Optimus wins {sum(r['win'] for r in rs)}/{len(rs)}  avg lore {sum(r['lore'] for r in rs) / len(rs):.1f}  | {line}")

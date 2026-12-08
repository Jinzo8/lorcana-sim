"""Megatron vs Optimus on a chosen deck pool, with full game logs (for reviewing play and finding sim bugs).

python tools/mvo_sim.py --decks princess-aggro-worlds,emerald-ruby-worlds,emerald-amethyst-red --games 500 --out results/mvo/r1
Blocks of 4 games share a seed (both AIs play both decks, both play orders), like h2h_all.py.
Writes <out>.jsonl and <out>-logs.txt.
"""
import argparse, itertools, json, multiprocessing as mp, os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from lorcana.ai import LookaheadPolicy
from lorcana.decks import DECKS
from lorcana.engine import Game
from lorcana.mcts import MCTSPolicy

A = None


def one(i):
    names = A.decks.split(",")
    pairs = list(itertools.combinations(names, 2)) + ([(n, n) for n in names] if A.mirrors else [])
    block, k = divmod(i, 4)
    da, db = pairs[block % len(pairs)]
    meg_seat, first = k % 2, k // 2
    seed = A.seed + block
    pols = [MCTSPolicy((seed) * 13 + 1 + meg_seat), LookaheadPolicy((seed) * 13 + 2 - meg_seat)]
    if meg_seat == 1:
        pols = pols[::-1]
    g = Game([DECKS[da], DECKS[db]], pols, seed=seed, first=first, log=True)
    w = g.play_game()
    ais = ["Megatron", "Optimus"] if meg_seat == 0 else ["Optimus", "Megatron"]
    r = {"i": i, "block": block, "seed": seed, "decks": [da, db], "ais": ais, "first": first, "winner": w,
         "megatron_won": None if w is None else (w == meg_seat), "turns": g.turn,
         "lore": [g.players[0].lore, g.players[1].lore]}
    return r, g.log_lines


def main():
    global A
    ap = argparse.ArgumentParser()
    ap.add_argument("--decks", default="princess-aggro-worlds,emerald-ruby-worlds,emerald-amethyst-red")
    ap.add_argument("--games", type=int, default=500)
    ap.add_argument("--start", type=int, default=0)
    ap.add_argument("--seed", type=int, default=880000)
    ap.add_argument("--mirrors", type=int, default=1)
    ap.add_argument("--out", required=True)
    A = ap.parse_args()
    os.makedirs(os.path.dirname(A.out) or ".", exist_ok=True)
    with mp.Pool() as p, open(A.out + ".jsonl", "w") as f, open(A.out + "-logs.txt", "w") as lf:
        for r, log in p.imap(one, range(A.start, A.start + A.games), chunksize=1):
            f.write(json.dumps(r) + "\n"); f.flush()
            lf.write(f"===== game {r['i']} {r['decks'][0]} ({r['ais'][0]}) vs {r['decks'][1]} ({r['ais'][1]}) "
                     f"first P{r['first']} winner P{r['winner']} lore {r['lore']} turns {r['turns']}\n" + "\n".join(log) + "\n\n")
            lf.flush()


if __name__ == "__main__":
    main()

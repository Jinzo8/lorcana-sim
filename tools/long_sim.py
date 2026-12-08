"""Current AI vs the AI before PR #40 (main at 8b63501), random deck pairings, same rules engine.

python tools/long_sim.py optimus --games 500 --out results/long-sim-500/optimus.jsonl
python tools/long_sim.py megatron --games 500 --out results/long-sim-500/megatron.jsonl

The old AI is loaded from lorcana_old/ (its ai, mcts, learned, opponent and mulligan modules at 8b63501);
every rules module there is the current one, so only the decisions differ. Each AI runs with its defaults.
Deck pairing per block of 4 is drawn at random (seeded) from every deck, mirrors included. Inside a block the
two decks keep the same shuffles and each AI plays each deck once on the play and once on the draw
(duplicate format), so card and deck luck cancel and the error bar is paired by block.
Resumable: finished games are appended to OUT.partial and skipped on a rerun.
"""
import argparse, json, math, multiprocessing as mp, os, random, sys, time
from collections import defaultdict
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from lorcana.decks import DECKS
from lorcana.engine import Game
import lorcana.ai as NA, lorcana.mcts as NM
import lorcana_old.ai as OA, lorcana_old.mcts as OM

CLS = {("optimus", "new"): NA.LookaheadPolicy, ("optimus", "old"): OA.LookaheadPolicy,
       ("megatron", "new"): NM.MCTSPolicy, ("megatron", "old"): OM.MCTSPolicy}
NAMES = sorted(DECKS)
A = None


def _init(a):
    global A
    A = a


def pairing(block):
    r = random.Random(A.seed * 1000003 + block)
    return r.choice(NAMES), r.choice(NAMES)


def one(i):
    block, k = divmod(i, 4)
    da, db = pairing(block)
    new_seat, first = k % 2, k // 2
    t = time.time()
    pols = [CLS[A.ai, "new"]((A.seed + block) * 13 + 1 + new_seat), CLS[A.ai, "old"]((A.seed + block) * 13 + 2 - new_seat)]
    if new_seat == 1:
        pols = pols[::-1]
    g = Game([DECKS[da], DECKS[db]], pols, seed=A.seed + block, first=first)
    w = g.play_game()
    sc = 1.0 if w == new_seat else 0.0 if w is not None else 0.5
    return {"i": i, "block": block, "score": sc, "new_deck": da if new_seat == 0 else db,
            "old_deck": db if new_seat == 0 else da, "new_first": first == new_seat, "pair": [da, db],
            "turns": g.turn, "lore": [g.players[0].lore, g.players[1].lore], "secs": round(time.time() - t, 1)}


def main():
    global A
    ap = argparse.ArgumentParser()
    ap.add_argument("ai", choices=["optimus", "megatron"])
    ap.add_argument("--games", type=int, default=500)
    ap.add_argument("--seed", type=int, default=1208000)
    ap.add_argument("--out", required=True)
    ap.add_argument("--procs", type=int, default=None)
    A = ap.parse_args()
    A.games -= A.games % 4
    part = A.out + ".partial"
    prior = []
    if os.path.exists(part):
        prior = [json.loads(x) for x in open(part) if x.strip()]
    done = {x["i"] for x in prior}
    todo = [i for i in range(A.games) if i not in done]
    print(f"{A.ai}: {len(prior)} saved, {len(todo)} to play", flush=True)
    r = list(prior)
    with mp.Pool(A.procs, initializer=_init, initargs=(A,)) as p, open(part, "a") as f:
        for x in p.imap_unordered(one, todo):
            f.write(json.dumps(x) + "\n"); f.flush()
            r.append(x)
            if len(r) % 20 == 0:
                print(f"  {len(r)}/{A.games} games, new scores {100*sum(y['score'] for y in r)/len(r):.1f}%", flush=True)
    r.sort(key=lambda x: x["i"])
    with open(A.out, "w") as f:
        for x in r:
            f.write(json.dumps(x) + "\n")
    os.remove(part)


if __name__ == "__main__":
    main()

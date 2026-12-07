"""Megatron (Detectives) always first vs Optimus (Amber/Steel). Megatron config from --mega (JSON kw).
python sim_deny.py --games 200 --mega '{"deny":2.0}' --out results/megatron-deny/x.jsonl"""
import argparse, json, math, multiprocessing as mp, os, time
from collections import Counter
from lorcana.ai import LookaheadPolicy
from lorcana.decks import DECKS
from lorcana.engine import Game
from lorcana.mcts import MCTSPolicy

A = None
REAL = {}


class Count:
    def __init__(self, pol, ctr):
        self.pol, self.ctr = pol, ctr
    def __getattr__(self, k):
        return getattr(self.pol, k)
    def choose_action(self, g, p, actions):
        a = self.pol.choose_action(g, p, actions)
        self.ctr[a[0]] += 1
        return a
    def choose(self, *a, **k):
        return self.pol.choose(*a, **k)
    def mulligan(self, *a, **k):
        return self.pol.mulligan(*a, **k)


_banish, _end = Game.banish, Game.end_turn


def banish(self, uid):
    st = REAL.get(id(self))
    if st is not None:
        st["banished"][self.c(uid).owner] += 1
    return _banish(self, uid)


def end_turn(self):
    st = REAL.get(id(self))
    if st is not None:
        st["lore_by_turn"].append([self.players[0].lore, self.players[1].lore])
    return _end(self)


Game.banish, Game.end_turn = banish, end_turn


def one(i):
    seed = A.seed + i
    c = [Counter(), Counter()]
    pols = [Count(MCTSPolicy(seed * 31 + 1, **json.loads(A.mega)), c[0]),
            Count(LookaheadPolicy(seed * 31 + 2), c[1])]
    g = Game([DECKS["detectives-worlds"], DECKS["amber-steel-worlds"]], pols, seed=seed, first=0)
    st = {"banished": [0, 0], "lore_by_turn": []}
    REAL[id(g)] = st
    t0 = time.time()
    w = g.play_game()
    REAL.pop(id(g), None)
    return {"seed": seed, "winner": w, "turns": g.turn, "lore": [g.players[0].lore, g.players[1].lore],
            "acts": [dict(c[0]), dict(c[1])], "banished": st["banished"], "lore_by_turn": st["lore_by_turn"],
            "secs": round(time.time() - t0, 1)}


def main():
    global A
    ap = argparse.ArgumentParser()
    ap.add_argument("--games", type=int, default=200)
    ap.add_argument("--seed", type=int, default=7000)
    ap.add_argument("--mega", default="{}")
    ap.add_argument("--out", required=True)
    ap.add_argument("--procs", type=int, default=os.cpu_count())
    A = ap.parse_args()
    with mp.Pool(A.procs, initializer=_init, initargs=(A,)) as pool, open(A.out, "w") as f:
        for k, r in enumerate(pool.imap_unordered(one, range(A.games))):
            f.write(json.dumps(r) + "\n"); f.flush()
            if (k + 1) % 25 == 0:
                print(k + 1, flush=True)


def _init(a):
    global A
    A = a


if __name__ == "__main__":
    main()

"""Megatron (amethyst-steel-ccq) vs Optimus (amethyst-ruby-glasgow): count turns Megatron ends with a castable card.

python tools/pass_check.py 300 out.jsonl   (seeds 30000+i; results/play-guard-2026-12-09 used 40000+i)
"""
import sys, json, multiprocessing as mp
import os; sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from lorcana.ai import LookaheadPolicy
from lorcana import mcts
from lorcana.mcts import MCTSPolicy
from lorcana.decks import EXTRA_DECKS
from lorcana.engine import Game
DM, DO = "amethyst-steel-ccq", "amethyst-ruby-glasgow"
orig = MCTSPolicy.choose_action
def ca(self, g, p, actions):
    a = orig(self, g, p, actions)
    if id(g) == getattr(self, "_gid", None) and a[0] == "end":
        plays = [x for x in actions if x[0] in ("play", "shift", "sing")]
        if plays:
            self._ev.append({"turn": g.turn, "lore": [g.players[p].lore, g.players[1-p].lore],
                             "ink": len(g.players[p].inkwell),
                             "plays": sorted({g.cr(x[1]).d.name + " - " + g.cr(x[1]).d.version for x in plays if x[0] in ("play","shift")})})
    return a
MCTSPolicy.choose_action = ca
def one(i):
    seed = 30000 + i
    m = MCTSPolicy(seed*31+1); m._ev = []
    pols = [m, LookaheadPolicy(seed*31+2)]
    mseat = i % 2
    decks = [EXTRA_DECKS[DM], EXTRA_DECKS[DO]]
    if mseat: pols, decks = pols[::-1], decks[::-1]
    g = Game(decks, pols, seed=seed, first=(i//2) % 2, log=False)
    m._gid = id(g)
    w = g.play_game()
    return {"i": i, "meg_won": w == mseat, "turns": g.turn, "events": m._ev}
if __name__ == "__main__":
    n = int(sys.argv[1])
    with mp.Pool() as pool, open(sys.argv[2], "w") as f:
        for r in pool.imap_unordered(one, range(n)):
            f.write(json.dumps(r) + "\n"); f.flush()

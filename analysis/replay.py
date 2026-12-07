"""Replay a sim100 game and dump the lookahead scores at a given turn: python analysis/replay.py GAME TURN"""
import sys, json, itertools
sys.path.insert(0, ".")
import sim100
from lorcana.ai import LookaheadPolicy, evaluate
from lorcana.decks import DECKS

gi, turn = int(sys.argv[1]), int(sys.argv[2])
seed = 424242
names = list(DECKS)
pairs = list(itertools.combinations(names, 2)) + [(n, n) for n in names]
da, db = pairs[gi % len(pairs)]; first = (gi // len(pairs)) % 2

class Dbg(LookaheadPolicy):
    def _choose_action(self, g, p, actions):
        if not self.simulating and g.turn == turn:
            print("hand:", [g.name(u) for u in g.players[p].hand], "ink", g.ink_available(p), "lore", g.players[p].lore, g.players[1-p].lore)
            print("my board:", [(g.name(u), g.c(u).exerted, g.c(u).damage) for u in g.chars(p)])
            print("opp board:", [(g.name(u), g.c(u).exerted, g.c(u).damage) for u in g.chars(1-p)])
            print("eval now", round(evaluate(g, p), 2))
            for a in actions:
                if a[0] == "ink": continue
                one = self.score_action(g, p, a) if a[0] != "end" else evaluate(g, p)
                ro = sum(self.rollout(g, p, a, s) for s in (0.1, 0.2, 0.3, 0.4)) / 4
                print(f"  {a[0]:9} {[g.name(x) for x in a[1:] if isinstance(x,int)]}  1-step {one:7.2f} rollout {ro:7.2f}")
        r = super()._choose_action(g, p, actions)
        if not self.simulating and g.turn == turn:
            print("CHOSE", r[0], [g.name(x) for x in r[1:] if isinstance(x, int)])
        return r

import json, os; KW=json.loads(os.environ.get("KW","{}")); W_=json.loads(os.environ.get("WW","{}")); pols = [Dbg(gi * 31 + 1, w=W_, **KW), Dbg(gi * 31 + 2, w=W_, **KW)]
g = sim100.AuditGame([DECKS[da], DECKS[db]], pols, seed=seed + gi, first=first, log=True)
g.audit = []
try:
    g.play_game()
except Exception as e:
    print(e)

"""Time the AI per decision on fixed positions (saved from two default games), so configs are compared on the
same decisions instead of whole games that play out differently.

python tools/decision_bench.py "[{}, {'tcg': True}]"
"""
import sys, time
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from lorcana.ai import LookaheadPolicy
from lorcana.decks import DECKS
from lorcana.engine import Game
saved = []
class Rec(LookaheadPolicy):
    def choose_action(self, g, p, actions):
        if not self.simulating and len([a for a in actions if a[0] not in ("ink", "end")]) >= 2 and len(saved) < 400:
            saved.append((g.clone(), p))
        return super().choose_action(g, p, actions)
for s, pair in ((5, ("circle-of-life-worlds", "amber-steel-worlds")), (8, ("porfiry", "detectives-worlds"))):
    g = Game([DECKS[pair[0]], DECKS[pair[1]]], [Rec(1), Rec(2)], seed=s, first=0)
    g.play_game()
pos = saved[::3][:40]
print(len(saved), "decisions saved,", len(pos), "benchmarked")
for kw in eval(sys.argv[1]):
    t = time.time()
    picks = []
    for h0, p in pos:
        h = h0.clone()
        pol = LookaheadPolicy(7, **kw)
        h.policies = [pol, pol]
        picks.append(pol.choose_action(h, p, h.legal_actions()))
    print(kw, f"{time.time()-t:.1f}s for {len(pos)} decisions")

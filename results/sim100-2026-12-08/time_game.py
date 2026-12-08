import sys, time, collections
sys.path.insert(0, __import__("os").path.dirname(__import__("os").path.abspath(__file__)))
import run
from lorcana.ai import LookaheadPolicy
from lorcana.mcts import MCTSPolicy
T = []
def wrap(cls, name):
    f = getattr(cls, name)
    def g(self, gm, p, *a, **k):
        t = time.time(); r = f(self, gm, p, *a, **k); d = time.time() - t
        n = len(a[-1]) if name == "choose_action" else (len(a[1]) if name == "choose" else 0)
        T.append((d, type(self).__name__, name, gm.turn, n, (a[0] if name == "choose" else "")))
        return r
    setattr(cls, name, g)
for c in (MCTSPolicy, LookaheadPolicy):
    for m in ("choose_action", "choose", "mulligan"):
        wrap(c, m)
i = int(sys.argv[1])
t0 = time.time(); r, log = run.one(i); print(r["secs"], r["winner"], r["turns"])
for x in sorted(T, reverse=True)[:12]: print([round(x[0], 1)] + list(x[1:]))
tot = collections.Counter()
for x in T: tot[(x[1], x[2])] += x[0]
print(tot)

"""Speed check: play a fixed set of logged games (Optimus and Megatron) and print each game's time and a hash of
its full log. Run before and after an engine/AI speed change: the hashes must match (same moves), the times should drop.
    python tools/same_games_check.py 2 3 4
"""
import sys, time, hashlib
sys.path.insert(0, __import__('os').path.dirname(__import__('os').path.dirname(__import__('os').path.abspath(__file__))))
from match import kw_for
from lorcana.ai import LookaheadPolicy
from lorcana.mcts import MCTSPolicy
from lorcana.decks import DECKS
from lorcana.engine import Game
pairs = [("circle-of-life-worlds", "amber-steel-worlds", "opt", "opt"), ("porfiry", "detectives-worlds", "opt", "opt"),
         ("circle-of-life-worlds", "amber-steel-worlds", "meg", "opt"), ("porfiry", "amber-steel-worlds", "meg", "meg")]
seeds = [int(s) for s in sys.argv[1:]] or [2, 3]
def pol(kind, s, deck):
    return LookaheadPolicy(s, **kw_for(deck)) if kind == "opt" else MCTSPolicy(s)
T = time.time()
for a, b, ka, kb in pairs:
    for s in seeds:
        t = time.time()
        g = Game([DECKS[a], DECKS[b]], [pol(ka, s*31+1, a), pol(kb, s*31+2, b)], seed=s, first=s % 2, log=True)
        w = g.play_game()
        h = hashlib.md5("\n".join(g.log_lines).encode()).hexdigest()[:10]
        print(f"{a[:8]} {ka} {b[:8]} {kb} seed {s}: winner {w} turns {g.turn} {h} {time.time()-t:.1f}s", flush=True)
print(f"total {time.time()-T:.1f}s")

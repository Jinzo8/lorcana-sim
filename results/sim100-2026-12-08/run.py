"""100 Megatron vs Optimus games, newest defaults, every non-mirror pairing of the 7 current decks,
blocks of 4 sharing a seed, with per-action rules invariants (tools/rules_audit.py patches), logs, timing."""
import itertools, json, multiprocessing as mp, os, sys, time, traceback
ROOT = "/home/user/lorcana-sim"
sys.path.insert(0, ROOT); sys.path.insert(0, ROOT + "/tools")
import rules_audit as RA          # patches Game.do / Game.clone with invariant checks
from lorcana.ai import LookaheadPolicy
from lorcana.decks import DECKS
from lorcana.engine import Game
from lorcana.mcts import MCTSPolicy

NAMES = [n for n in DECKS if n != "porfiry-v1"]
PAIRS = list(itertools.combinations(NAMES, 2))
SEED = 1208000


class Timed:
    def __init__(self, pol, tag):
        self.pol, self.tag, self.times = pol, tag, []
    def __getattr__(self, k):
        a = getattr(self.pol, k)
        if callable(a) and k in ("choose", "act", "choose_action", "decide"):
            def f(*x, **y):
                t = time.time(); r = a(*x, **y); self.times.append(time.time() - t); return r
            return f
        return a


def one(i):
    block, k = divmod(i, 4)
    da, db = PAIRS[block % len(PAIRS)]
    meg, first = k % 2, k // 2
    seed = SEED + block
    pols = [MCTSPolicy(seed * 13 + 1 + meg), LookaheadPolicy(seed * 13 + 2 - meg)]
    if meg == 1: pols = pols[::-1]
    g = Game([DECKS[da], DECKS[db]], pols, seed=seed, first=first, log=True)
    g._audit = True
    RA.ISSUES.clear(); RA.EX.clear()
    t0 = time.time(); err = None; w = None
    try:
        w = g.play_game()
    except Exception:
        err = traceback.format_exc()[-1500:]
    ais = ["Megatron", "Optimus"] if meg == 0 else ["Optimus", "Megatron"]
    r = {"i": i, "seed": seed, "decks": [da, db], "ais": ais, "first": first, "winner": w,
         "megatron_won": None if w is None else (w == meg), "turns": g.turn,
         "lore": [g.players[0].lore, g.players[1].lore], "secs": round(time.time() - t0, 1),
         "issues": dict(RA.ISSUES), "ex": {kk: [repr(x) for x in v] for kk, v in RA.EX.items()}, "err": err}
    return r, g.log_lines


if __name__ == "__main__":
    out = sys.argv[1]; n = int(sys.argv[2])
    with mp.Pool(4) as p, open(out + ".jsonl", "w") as f, open(out + "-logs.txt", "w") as lf:
        for r, log in p.imap(one, range(n), chunksize=1):
            f.write(json.dumps(r) + "\n"); f.flush()
            lf.write(f"===== game {r['i']} {r['decks'][0]} ({r['ais'][0]}) vs {r['decks'][1]} ({r['ais'][1]}) "
                     f"first P{r['first']} winner P{r['winner']} lore {r['lore']} turns {r['turns']}\n" + "\n".join(log) + "\n\n")
            lf.flush()

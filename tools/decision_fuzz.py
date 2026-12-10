"""Fuzz the typed decision protocol (lorcana/decision.py): play many fast games with random two-colour decks drawn
from every card the sim knows, in strict mode, and report every choice kind no table knows, every forced choice a
bot left unanswered, and every answer that wasn't one of the options.

    python tools/decision_fuzz.py --games 10000 --procs 4
    python tools/decision_fuzz.py --games 200 --ai greedy --decks named    # the 8 tournament decks only
"""
import argparse
import collections
import os
import random
import sys
import traceback
from multiprocessing import Pool

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ["LORCANA_STRICT_DECISIONS"] = "1"

from lorcana import decision  # noqa: E402
from lorcana.cards import CARDS  # noqa: E402
from lorcana.decks import DECKS  # noqa: E402
from lorcana.engine import Game, GameOver  # noqa: E402

COLORS = ("amber", "amethyst", "emerald", "ruby", "sapphire", "steel")


def _pool():
    by = collections.defaultdict(list)
    for c in CARDS.values():
        cols = c.colors if isinstance(c.colors, (list, tuple)) else (c.colors,)
        for col in cols:
            by[col].append(c.id)
    return by


def random_deck(rng, by):
    a, b = rng.sample([c for c in COLORS if by.get(c)], 2)
    ids = sorted(set(by[a] + by[b]))
    pick = rng.sample(ids, 15)
    return [x for x in pick for _ in range(4)]


def policy(name, seed):
    from lorcana import ai
    if name == "greedy":
        return ai.GreedyPolicy(seed)
    if name == "random":
        return ai.RandomPolicy(seed)
    return ai.LookaheadPolicy(seed)


def one(job):
    i, ai_name, named = job
    rng = random.Random(i)
    if named:
        names = list(DECKS)
        decks = [DECKS[rng.choice(names)], DECKS[rng.choice(names)]]
    else:
        by = _pool()
        decks = [random_deck(rng, by), random_deck(rng, by)]
    g = Game(decks, [policy(ai_name, 2 * i + 1), policy(ai_name, 2 * i + 2)], seed=i, first=i % 2)
    try:
        g.play_game()
        return None
    except decision.UnknownDecision as e:
        return ("decision", str(e), traceback.format_exc(limit=-6))
    except GameOver:
        return None
    except Exception as e:   # engine errors are reported too: a random deck reaches cards the tests don't
        return ("error", f"{type(e).__name__}: {e}", traceback.format_exc(limit=-6))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--games", type=int, default=1000)
    ap.add_argument("--procs", type=int, default=os.cpu_count())
    ap.add_argument("--ai", default="greedy", choices=("greedy", "random", "lookahead"))
    ap.add_argument("--decks", default="random", choices=("random", "named"))
    ap.add_argument("--seed", type=int, default=0)
    a = ap.parse_args()
    jobs = [(a.seed + i, a.ai, a.decks == "named") for i in range(a.games)]
    with Pool(a.procs) as pool:
        res = pool.map(one, jobs, chunksize=4)
    bad = collections.Counter()
    where = {}
    for r in res:
        if r:
            key = (r[0], r[1])
            bad[key] += 1
            where.setdefault(key, r[2])
    print(f"{a.games} games, {sum(bad.values())} with a problem")
    for (k, msg), n in bad.most_common():
        print(f"{n:6d}  {k}: {msg}")
        print("        " + where[(k, msg)].strip().replace("\n", "\n        ")[-900:])
    return 1 if any(k == "decision" for k, _ in bad) else 0


if __name__ == "__main__":
    sys.exit(main())

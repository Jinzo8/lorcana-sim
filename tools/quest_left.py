"""How often does an AI end its turn with a quest still available, and was that a good idea?

python tools/quest_left.py --games 40 [--cfg '{"w":{...}}']

Plays configs against themselves on random deck pairings (seeded). At every real (not simulated) turn end
where a quest was legal, records the lore left on the table, whether each skipped quester could be banished
by an opposing character next turn (ai.threatened after exerting it), and the lore score at that moment.
"""
import argparse, json, multiprocessing as mp, os, random, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from lorcana.ai import LookaheadPolicy, threatened
from lorcana.decks import DECKS
from lorcana.engine import Game

A = None


class Rec(LookaheadPolicy):
    log = None

    def choose_action(self, g, p, actions):
        a = super().choose_action(g, p, actions)
        if not self.simulating and a[0] == "end":
            qs = [x[1] for x in actions if x[0] == "quest"]
            if qs:
                safe = 0; exposed = 0
                for u in qs:
                    h = g.clone()
                    h.cr(u).exerted = True
                    lv = g.lore_value(u)
                    if threatened(h, u):
                        exposed += lv
                    else:
                        safe += lv
                self.log.append({"turn": g.turn, "deck": self.deck, "safe_lore": safe, "exposed_lore": exposed,
                                 "my_lore": g.players[p].lore, "op_lore": g.players[1 - p].lore})
        return a


def one(i):
    r = random.Random(A.seed + i)
    names = sorted(DECKS)
    da, db = r.choice(names), r.choice(names)
    cfg = json.loads(A.cfg)
    pols = []
    log = []
    for s, d in ((0, da), (1, db)):
        pol = Rec(A.seed * 7 + i * 2 + s, w=cfg.get("w"), **cfg.get("kw", {}))
        pol.log = log; pol.deck = d
        pols.append(pol)
    g = Game([DECKS[da], DECKS[db]], pols, seed=A.seed + i, first=i % 2)
    g.play_game()
    turns = {0: 0, 1: 0}
    return log, g.turn


def main():
    global A
    ap = argparse.ArgumentParser()
    ap.add_argument("--games", type=int, default=40)
    ap.add_argument("--seed", type=int, default=777000)
    ap.add_argument("--cfg", default="{}")
    A = ap.parse_args()
    with mp.Pool(initializer=None) as p:
        res = p.map(one, range(A.games))
    logs = [x for l, _ in res for x in l]
    turns = sum(t for _, t in res)
    safe = [x for x in logs if x["safe_lore"] > 0]
    print(f"{A.games} games, {turns} turns; turn ends with a legal quest left: {len(logs)} "
          f"({100*len(logs)/turns:.1f}% of turns)")
    print(f"  with a SAFE quest left (no opposing character could banish it next turn): {len(safe)}, "
          f"lore left {sum(x['safe_lore'] for x in safe)}")
    print(f"  exposed-only: {len(logs)-len(safe)}, lore left {sum(x['exposed_lore'] for x in logs)}")
    by = {}
    for x in safe:
        by.setdefault(x["deck"], []).append(x["safe_lore"])
    print("  safe lore left by deck: " + ", ".join(f"{d} {sum(v)} in {len(v)}" for d, v in sorted(by.items())))
    for x in safe[:15]:
        print("   ", x)


if __name__ == "__main__":
    def _init():
        pass
    main()

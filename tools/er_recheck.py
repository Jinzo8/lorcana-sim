"""Optimus on one deck (default emerald-ruby-worlds) vs Megatron on every deck in DECKS, with a lethal audit.

Each time either AI ends its turn, the hard rules are re-run on that position:
- missed lethal: questing with everything would still win this turn;
- missed lethal defense: a challenge plan exists that keeps the opponent below 20 next turn.
Both should be 0 (lorcana/hardrules.py runs before search in both AIs).

python tools/er_recheck.py --games 15 --out results/er-recheck
"""
import argparse, json, multiprocessing as mp, os, sys, time
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from lorcana.ai import LookaheadPolicy
from lorcana.mcts import MCTSPolicy
from lorcana.decks import DECKS, EXTRA_DECKS
from lorcana.engine import Game
from lorcana.hardrules import lethal_quest, lethal_defense

ALL = dict(DECKS, **EXTRA_DECKS)
SEAT = ["megatron", "optimus"]
KW = json.loads(os.environ.get("OPT_KW", "{}"))   # e.g. OPT_KW='{"er_plan": false}' for the old plan


class AuditGame(Game):
    def take_turn(self):
        self.begin_turn()
        p = self.active
        pol = self.policies[p]
        while True:
            actions = self.legal_actions()
            act = pol.choose_action(self, p, actions)
            if act[0] == "end":
                if lethal_quest(self, p, actions) is not None:
                    self.misses.append({"turn": self.turn, "who": SEAT[p], "kind": "lethal"})
                elif lethal_defense(self, p, actions) is not None:
                    self.misses.append({"turn": self.turn, "who": SEAT[p], "kind": "defense"})
                break
            self.do(act)
        self.end_turn()


def run(job):
    deck, opp, seed, first = job
    g = AuditGame([ALL[opp], ALL[deck]], [MCTSPolicy(seed * 13 + 2), LookaheadPolicy(seed * 13 + 1, **KW)],
                  seed=seed, first=first)
    g.misses = []
    w = g.play_game()
    return {"opp": opp, "seed": seed, "first": SEAT[first], "winner": None if w is None else SEAT[w],
            "lore": [g.players[0].lore, g.players[1].lore], "turns": g.turn, "misses": g.misses}


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--deck", default="emerald-ruby-worlds")
    ap.add_argument("--games", type=int, default=15, help="games per opposing deck")
    ap.add_argument("--seed", type=int, default=1240000)
    ap.add_argument("--out")
    A = ap.parse_args()
    jobs = [(A.deck, opp, A.seed + 100 * i + k, k % 2) for i, opp in enumerate(DECKS) for k in range(A.games)]
    t0 = time.time()
    with mp.Pool() as p:
        res = p.map(run, jobs, chunksize=1)
    if A.out:
        os.makedirs(A.out, exist_ok=True)
        with open(os.path.join(A.out, "games.jsonl"), "w") as f:
            for r in res:
                f.write(json.dumps(r) + "\n")
    print(f"Optimus ({A.deck}) vs Megatron: {len(res)} games in {time.time() - t0:.0f}s")
    for o in DECKS:
        rs = [r for r in res if r["opp"] == o]
        print(f"  vs {o:24s} {sum(r['winner'] == 'optimus' for r in rs):2d}/{len(rs)}"
              f"  (on the play {sum(r['winner'] == 'optimus' for r in rs if r['first'] == 'optimus')}"
              f"/{sum(r['first'] == 'optimus' for r in rs)})")
    tot = sum(r["winner"] == "optimus" for r in res)
    print(f"  total {tot}/{len(res)} = {100 * tot / len(res):.1f}%")
    ms = [dict(m, opp=r["opp"], seed=r["seed"]) for r in res for m in r["misses"]]
    print(f"  missed lethal: {sum(m['kind'] == 'lethal' for m in ms)}, missed lethal defense: {sum(m['kind'] == 'defense' for m in ms)}")
    for m in ms:
        print("   ", m)

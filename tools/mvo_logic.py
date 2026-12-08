"""Short Megatron vs Optimus sweep for log review: every deck pairing (incl. mirrors), Megatron on each side.
Seat 0 = Megatron. Game k: pair k//2, Megatron takes deck A when k is even, deck B when odd; who goes first alternates.

python tools/mvo_logic.py --out results/mvo-logic
"""
import argparse, itertools, json, multiprocessing as mp, os, sys, time
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from lorcana.ai import LookaheadPolicy
from lorcana.mcts import MCTSPolicy
from lorcana.decks import DECKS
from lorcana.engine import Game
from lorcana.abilities import strength, willpower, lore_value


class LogGame(Game):
    """Adds a state snapshot at the start of each turn and an ink summary at the end."""
    def card(self, u):
        c = self.c(u)
        if c.d.type in ("character",):
            x = f"{c.d.full_name} [{strength(self,u)}/{willpower(self,u)}-{c.damage}dmg L{lore_value(self,u)}]"
            if self.turn - c.entered_turn < 1 and c.owner == self.active:
                x += "(wet)"
        else:
            x = c.d.full_name + f" ({c.d.type})"
        return x + ("*ex" if c.exerted else "")

    def snap(self):
        p = self.active
        for q in (p, 1 - p):
            pl = self.players[q]
            self.log(f"  [state P{q}] lore {pl.lore}, ink {len(pl.inkwell)}, hand {len(pl.hand)}, deck {len(pl.deck)}")
            self.log(f"  [board P{q}] " + "; ".join(self.card(u) for u in pl.play))
        hand = self.players[p].hand
        self.log("  [hand] " + "; ".join(f"{self.c(u).d.full_name} ({self.c(u).d.cost}{'i' if self.c(u).d.inkable else ''})" for u in hand))

    def take_turn(self):
        self.begin_turn()
        self.snap()
        pol = self.policies[self.active]
        while True:
            actions = self.legal_actions()
            act = pol.choose_action(self, self.active, actions)
            if act[0] == "end":
                break
            self.do(act)
        pl = self.players[self.active]
        plays = sorted({f"{a[0]}:{self.name(a[1])}" for a in actions if a[0] in ("play", "shift", "quest", "challenge", "sing", "ink") and isinstance(a[1], int)})
        self.log("  [left] " + "; ".join(plays))
        self.log(f"  [end] unspent ink {self.ink_available(self.active)}/{len(pl.inkwell)}, inked={pl.inked}, hand {len(pl.hand)}, inkable in hand {sum(self.c(u).d.inkable for u in pl.hand)}")
        self.end_turn()

NAMES = list(DECKS)
PAIRS = list(itertools.combinations(NAMES, 2)) + [(n, n) for n in NAMES]
A = None
OPT_KW = json.loads(os.environ.get("OPT_KW", "{}"))


def run(k):
    da, db = PAIRS[k // 2]
    mega, opt = (da, db) if k % 2 == 0 else (db, da)
    seed = A.seed + k // 2
    first = (k // 2 + k) % 2
    g = LogGame([DECKS[mega], DECKS[opt]], [MCTSPolicy(seed * 13 + 2), LookaheadPolicy(seed * 13 + 1, **OPT_KW)], seed=seed, first=first, log=True)
    t0 = time.time()
    w = g.play_game()
    rec = {"k": k, "mega_deck": mega, "opt_deck": opt, "first": ["megatron", "optimus"][first],
           "winner": None if w is None else ["megatron", "optimus"][w], "turns": g.turn,
           "lore": [g.players[0].lore, g.players[1].lore], "secs": round(time.time() - t0, 1)}
    with open(os.path.join(A.out, "logs", f"g{k:03d}_{mega}_vs_{opt}.log"), "w") as f:
        f.write(f"# P0 = Megatron ({mega}), P1 = Optimus ({opt}), first = {rec['first']}\n")
        f.write("\n".join(g.log_lines) + "\n")
    return rec


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="results/mvo-logic")
    ap.add_argument("--seed", type=int, default=1208000)
    ap.add_argument("--opt-deck", dest="opt_deck", help="only games where Optimus plays this deck")
    A = ap.parse_args()
    os.makedirs(os.path.join(A.out, "logs"), exist_ok=True)
    with mp.Pool() as p:
        ks = [k for k in range(2 * len(PAIRS)) if not A.opt_deck or PAIRS[k // 2][1 - k % 2] == A.opt_deck]
        r = p.map(run, ks, chunksize=1)
    with open(os.path.join(A.out, "games.jsonl"), "w") as f:
        for x in r:
            f.write(json.dumps(x) + "\n")
    m = sum(x["winner"] == "megatron" for x in r)
    print(f"Megatron {m}/{len(r)} wins, Optimus {sum(x['winner']=='optimus' for x in r)}, draws {sum(x['winner'] is None for x in r)}")

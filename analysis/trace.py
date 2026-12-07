"""Play logged games and print a turn-by-turn decision trace for review:
python analysis/trace.py DECK_A DECK_B --games 2 --seed 5 [--ai greedy]"""
import argparse, sys
sys.path.insert(0, ".")
from lorcana.ai import LookaheadPolicy, GreedyPolicy
from lorcana.decks import DECKS
from lorcana.engine import Game

ap = argparse.ArgumentParser()
ap.add_argument("a"); ap.add_argument("b")
ap.add_argument("--games", type=int, default=1)
ap.add_argument("--seed", type=int, default=1)
ap.add_argument("--ai", default="lookahead")
A = ap.parse_args()
AI = {"lookahead": LookaheadPolicy, "greedy": GreedyPolicy}[A.ai]


def desc(g, u):
    c = g.cr(u)
    s = f"{c.d.full_name}({g.strength(u)}/{g.willpower(u) - c.damage}/{g.lore_value(u)}"
    s += ",ex" if c.exerted else ""
    s += ",wet" if not g.is_dry(u) else ""
    return s + ")"


class Traced(Game):
    def begin_turn(self):
        super().begin_turn()
        p = self.active
        pl, op = self.players[p], self.players[1 - p]
        self.log_lines.append(
            f"--- T{self.turn} P{p} lore {pl.lore}-{op.lore} ink {len(pl.inkwell)} (opp ink {len(op.inkwell)}, hand {len(op.hand)})\n"
            f"    hand: {', '.join(f'{self.cr(u).d.full_name}[{self.cr(u).d.cost}{"" if self.cr(u).d.inkable else "*"}]' for u in pl.hand)}\n"
            f"    mine: {', '.join(desc(self, u) for u in self.chars(p))}\n"
            f"    theirs: {', '.join(desc(self, u) for u in self.chars(1 - p))}")

    def end_turn(self):
        p = self.active
        left = self.ink_available(p)
        aff = [self.cr(u).d.full_name for u in self.players[p].hand if self.cr(u).d.cost <= left]
        if left:
            self.log_lines.append(f"    END with {left} ink unspent; affordable in hand: {aff}")
        super().end_turn()


for i in range(A.games):
    g = Traced([DECKS[A.a], DECKS[A.b]], [AI(A.seed * 100 + i), AI(A.seed * 200 + i)],
               seed=A.seed * 7919 + i, first=i % 2, log=True)
    w = g.play_game()
    print(f"===== game {i}: P0={A.a} P1={A.b} first=P{g.first} winner=P{w} turns={g.turn}")
    print("\n".join(g.log_lines))

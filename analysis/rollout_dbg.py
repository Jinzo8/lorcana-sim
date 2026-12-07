import sys, itertools, random
sys.path.insert(0, ".")
import sim100
from lorcana import ai
from lorcana.ai import LookaheadPolicy, evaluate, GreedyPolicy, determinize
from lorcana.decks import DECKS
from lorcana.engine import GameOver
gi, turn = int(sys.argv[1]), int(sys.argv[2])
names = list(DECKS); pairs = list(itertools.combinations(names, 2)) + [(n, n) for n in names]
da, db = pairs[gi % len(pairs)]; first = (gi // len(pairs)) % 2
class Dbg(LookaheadPolicy):
    def _choose_action(self, g, p, actions):
        if not self.simulating and g.turn == turn and not any(a[0]=="ink" for a in actions):
            for a in actions:
                if a[0] not in ("end","play"): continue
                h = g.clone(); h.logging=True
                determinize(h, p, random.Random(0.1))
                gr = GreedyPolicy(1, self.w); gr.simulating=True; h.policies=[gr,gr]
                self.simulating=True
                try:
                    if a[0]!="end":
                        h.do(a)
                        while True:
                            nx = gr.choose_action(h, p, h.legal_actions())
                            if nx[0]=="end": break
                            h.do(nx)
                    h.end_turn(); h.take_turn()
                except GameOver: pass
                self.simulating=False
                print("=== ", a[0], [g.name(x) for x in a[1:] if isinstance(x,int)], "eval", round(evaluate(h,p),2))
                print("\n".join(h.log_lines))
                print(" me:", [(h.name(u), h.c(u).exerted) for u in h.chars(p)], "lore", h.players[p].lore, h.players[1-p].lore, "hand", len(h.players[p].hand), len(h.players[1-p].hand))
                print(" op:", [(h.name(u), h.c(u).exerted) for u in h.chars(1-p)])
            raise SystemExit
        return super()._choose_action(g, p, actions)
pols = [Dbg(gi * 31 + 1), Dbg(gi * 31 + 2)]
g = sim100.AuditGame([DECKS[da], DECKS[db]], pols, seed=424242 + gi, first=first, log=True); g.audit=[]
g.play_game()

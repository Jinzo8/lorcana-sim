"""Logged games for rules review: Optimus vs Megatron, one game per pairing of the decks (36 for 8 decks),
with both boards printed at the start of every turn.

python tools/review_games.py --out results/review-logs [--seed 777] [--set review]

--set review plays the REVIEW_DECKS (cards from S14 human games that the benchmark decks don't play) instead.
"""
import argparse, itertools, multiprocessing as mp, os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from lorcana.decks import DECKS, REVIEW_DECKS
from lorcana.engine import Game
from lorcana.ai import LookaheadPolicy
from lorcana.mcts import MCTSPolicy

def desc(g, u):
    c = g.cr(u)
    s = f"{c.d.full_name}#{u}({g.strength(u)}/{g.willpower(u)}-{c.damage}d/{g.lore_value(u)}L"
    s += ",ex" if c.exerted else ""
    s += ",wet" if not g.is_dry(u) else ""
    return s + ")"

class T(Game):
    def begin_turn(self):
        super().begin_turn()
        p = self.active; pl, op = self.players[p], self.players[1 - p]
        self.log_lines.append(
            f"--- T{self.turn} P{p} lore {pl.lore}-{op.lore} ink {len(pl.inkwell)}/{self.ink_available(p)} deck {len(pl.deck)} disc {len(pl.discard)} (opp ink {len(op.inkwell)}, hand {len(op.hand)}, deck {len(op.deck)})\n"
            f"    hand: {', '.join(f'{self.cr(u).d.full_name}[{self.cr(u).d.cost}]' for u in pl.hand)}\n"
            f"    mine: {', '.join(desc(self, u) for u in pl.play)}\n"
            f"    theirs: {', '.join(desc(self, u) for u in op.play)}")

def one(task):
    i, da, db, out, seed, review = task
    pols = [LookaheadPolicy(i*2+1), MCTSPolicy(i*2+2)]
    if i % 2: pols = pols[::-1]
    decks = REVIEW_DECKS if review else DECKS
    g = T([decks[da], decks[db]], pols, seed=seed + i, first=(i//2) % 2, log=True)
    try:
        w = g.play_game(); err = ""
    except Exception as e:
        import traceback; w = None; err = traceback.format_exc()
    with open(os.path.join(out, f"g{i:03d}_{da}_vs_{db}.log"), "w") as f:
        f.write(f"P0={da} ({type(pols[0]).__name__}) P1={db} ({type(pols[1]).__name__}) first=P{g.first} winner=P{w}\n")
        f.write("\n".join(g.log_lines) + "\n" + err)
    return i

if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="results/review-logs")
    ap.add_argument("--seed", type=int, default=777)
    ap.add_argument("--set", default="benchmark", choices=("benchmark", "review"))
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)
    review = a.set == "review"
    names = sorted(REVIEW_DECKS if review else DECKS)
    tasks = [(i, x, y, a.out, a.seed, review) for i, (x, y) in enumerate(itertools.combinations_with_replacement(names, 2))]
    with mp.Pool(4) as p:
        for i in p.imap_unordered(one, tasks): pass
    print(len(tasks))

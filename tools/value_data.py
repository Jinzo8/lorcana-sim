"""Log training positions for the value network (lorcana/valuenet.py).

  python tools/value_data.py --ai opt --games 1500 --out data/value/opt.jsonl
  python tools/value_data.py --ai greedy --games 40000 --eps 0.15 --out data/value/greedy.jsonl

Each game: two decks (half the time from the newest decks), both players run --ai. At the end of every turn
the position is written from both sides as {"f": features, "y": 1 if that player went on to win, "t": turn,
"game": seed, "decks": [mine, theirs], "ai": ai}. Drawn games are skipped.
ai: opt (Optimus self-play), greedy (fast one-ply AI, with --eps random moves for variety), mvo (Megatron vs Optimus).
"""
import argparse, json, multiprocessing as mp, os, random, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from lorcana.ai import GreedyPolicy, LookaheadPolicy
from lorcana.decks import DECKS
from lorcana.engine import Game, GameOver
from lorcana.mcts import MCTSPolicy
from lorcana.valuenet import features

NEW = ["princess-aggro-worlds", "emerald-ruby-worlds", "emerald-amethyst-red"]
LA = {"all_challenges": True, "top_k": 6, "samples": 4, "feat": "all"}
A = None


class EpsGreedy(GreedyPolicy):
    def __init__(self, seed, eps):
        super().__init__(seed, feat="all")
        self.eps, self.r = eps, random.Random(seed + 7)

    def choose_action(self, g, p, actions):
        if len(actions) > 1 and self.r.random() < self.eps:
            return self.r.choice(actions)
        return super().choose_action(g, p, actions)


def pick_deck(rng):
    return rng.choice(NEW) if rng.random() < 0.5 else rng.choice(list(DECKS))


def one(i):
    seed = A.seed * 1000003 + i
    rng = random.Random(seed)
    da, db = pick_deck(rng), pick_deck(rng)
    if A.ai == "greedy":
        pols = [EpsGreedy(seed * 3 + 1, A.eps), EpsGreedy(seed * 3 + 2, A.eps)]
    elif A.ai == "opt":
        pols = [LookaheadPolicy(seed * 3 + 1, **LA), LookaheadPolicy(seed * 3 + 2, **LA)]
    else:
        pols = [MCTSPolicy(seed * 3 + 1), LookaheadPolicy(seed * 3 + 2, **LA)]
        if i % 2:
            pols = pols[::-1]
    g = Game([DECKS[da], DECKS[db]], pols, seed=seed, first=i % 2)
    rows = []
    try:
        g.setup()
        while not g.ended:
            g.take_turn()
            if not g.ended:
                for p in (0, 1):
                    rows.append((p, features(g, p), g.turn))
    except GameOver:
        pass
    if g.winner is None:
        return []
    decks = [da, db]
    return [{"f": [round(x, 3) for x in f], "y": int(g.winner == p), "t": t, "game": seed,
             "decks": [decks[p], decks[1 - p]], "ai": A.ai} for p, f, t in rows]


def main():
    global A
    ap = argparse.ArgumentParser()
    ap.add_argument("--ai", default="greedy", choices=["greedy", "opt", "mvo"])
    ap.add_argument("--games", type=int, default=1000)
    ap.add_argument("--eps", type=float, default=0.15)
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--procs", type=int, default=os.cpu_count())
    ap.add_argument("--out", required=True)
    A = ap.parse_args()
    os.makedirs(os.path.dirname(A.out) or ".", exist_ok=True)
    n = 0
    with mp.Pool(A.procs) as pool, open(A.out, "w") as fh:
        for rows in pool.imap_unordered(one, range(A.games), chunksize=1 if A.ai != "greedy" else 16):
            for r in rows:
                fh.write(json.dumps(r) + "\n")
            n += 1
            if n % max(1, A.games // 20) == 0:
                fh.flush()
                print(f"{n}/{A.games} games", flush=True)


if __name__ == "__main__":
    main()

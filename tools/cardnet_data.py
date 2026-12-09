"""Training data for the shared card-level value net (lorcana/cardnet.py), resumably.

    python tools/cardnet_data.py --games 1200 --out data/cardnet/search      # Optimus and Megatron games
    python tools/cardnet_data.py --games 20000 --mode greedy --playouts 0 --out data/cardnet/greedy   # fast bulk

Each game is a seeded random deck pairing. Modes: "search" alternates Optimus vs Optimus and Optimus vs Megatron
(seats swapped every other game); "greedy" is GreedyPolicy vs GreedyPolicy (fast, weaker play).
After every turn the position is recorded from both players' views: the net's inputs (dense totals, card bag),
the game result for that player (1 / 0 / 0.5), and, with --playouts N, an eval-free Monte Carlo value: N games
played to the end from there by Megatron's rules-only playout policy, hidden cards re-dealt from that player's
view (the same teacher as tools/rank_gate.py). Saved per chunk: <out>/partNNNN.pkl.gz.
"""
import argparse, gzip, multiprocessing as mp, os, pickle, random, sys, time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from lorcana import cardnet   # noqa: E402
from lorcana.decks import DECKS   # noqa: E402
from lorcana.engine import Game, GameOver   # noqa: E402

A = None
NET = None


def _init(a):
    global A, NET
    A = a
    NET = cardnet.CardNet()


def mc_value(h, p, n, seed):
    from lorcana.mcts import MCTSPolicy, PlayoutPolicy, rehide, playout
    m = MCTSPolicy(seed, value=None)
    tot = 0.0
    for k in range(n):
        rng = random.Random(seed * 1000 + k)
        x = h.clone()
        x.rng = random.Random(rng.random())
        try:
            rehide(x, p, rng, False, None, True)
        except Exception:
            pass
        pol = PlayoutPolicy(rng, m.pw, m.smart, None, m.sane, m.ink_cap, m.quest_lore, m.kill_boost, m.discard)
        tot += playout(x, p, pol, None)
    return tot / n


def players(i):
    from lorcana.ai import GreedyPolicy, LookaheadPolicy
    from lorcana.mcts import MCTSPolicy
    s = A.seed * 7 + i * 2
    if A.mode == "greedy":
        return [GreedyPolicy(s), GreedyPolicy(s + 1)], "greedy-greedy"
    if (i // 2) % 2 == 0:
        return [LookaheadPolicy(s), LookaheadPolicy(s + 1)], "opt-opt"
    pols = [LookaheadPolicy(s), MCTSPolicy(s + 1)]
    return (pols if i % 2 == 0 else pols[::-1]), "opt-meg" if i % 2 == 0 else "meg-opt"


def one_game(i):
    r = random.Random(A.seed * 1000003 + i)
    names = sorted(DECKS)
    da, db = r.choice(names), r.choice(names)
    pols, kind = players(i)
    g = Game([DECKS[da], DECKS[db]], pols, seed=A.seed + i, first=r.randrange(2))
    snaps = []
    try:
        g.setup()
        while not g.ended:
            g.take_turn()
            if not g.ended:
                h = g.clone()
                h.policies = [None, None]
                snaps.append(h)
    except GameOver:
        pass
    except Exception as e:
        print(f"  game {i}: {type(e).__name__} {e}", flush=True)
        return []
    rows = []
    for t, h in enumerate(snaps):
        for q in (0, 1):
            res = 0.5 if g.winner is None else float(g.winner == q)
            mc = mc_value(h, q, A.playouts, (A.seed + i) * 1009 + t * 2 + q) if A.playouts else None
            d, s = NET.encode(h, q)
            rows.append({"d": d, "s": s, "y": res, "mc": mc, "game": i, "turn": h.turn, "kind": kind, "deck": (da, db)[q]})
    return rows


def main():
    global A
    ap = argparse.ArgumentParser()
    ap.add_argument("--games", type=int, default=1200)
    ap.add_argument("--mode", default="search", choices=("search", "greedy"))
    ap.add_argument("--playouts", type=int, default=24)
    ap.add_argument("--chunk", type=int, default=40)
    ap.add_argument("--seed", type=int, default=1212000)
    ap.add_argument("--out", default="data/cardnet/search")
    ap.add_argument("--procs", type=int, default=0)
    A = ap.parse_args()
    os.makedirs(A.out, exist_ok=True)
    chunks = [c for c in range(0, A.games, A.chunk)
              if not os.path.exists(os.path.join(A.out, f"part{c // A.chunk:04d}.pkl.gz"))]
    print(f"{len(chunks)} chunks of {A.chunk} games to play", flush=True)
    t0 = time.time()
    with mp.Pool(A.procs or None, initializer=_init, initargs=(A,)) as pool:
        for c in chunks:
            rows = [x for r in pool.map(one_game, range(c, min(A.games, c + A.chunk))) for x in r]
            path = os.path.join(A.out, f"part{c // A.chunk:04d}.pkl.gz")
            with gzip.open(path + ".tmp", "wb") as f:
                pickle.dump({"vocab": NET_VOCAB(), "rows": rows}, f)
            os.replace(path + ".tmp", path)
            print(f"  {path}: {len(rows)} positions, {time.time() - t0:.0f}s", flush=True)


def NET_VOCAB():
    return cardnet.card_ids()


if __name__ == "__main__":
    main()

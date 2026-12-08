"""Best-of-3 matches between the newest AIs: Megatron (MCTSPolicy) vs Optimus (LookaheadPolicy), current defaults.

Each match: both AIs get a random deck from the pool (mirrors allowed), game 1 first player by coin flip, the loser
of each game goes first in the next. Both players remember the opponent's deck between games (deck_prior), as in
match.py. Resumable: finished matches in the output file are skipped.

python tools/bo3_mvo.py --matches 200 --out results/bo3-mvo/matches.jsonl
"""
import argparse, json, multiprocessing as mp, os, random, sys, time
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from lorcana.ai import LookaheadPolicy
from lorcana.mcts import MCTSPolicy
from lorcana.decks import DECKS
from lorcana.engine import Game
from lorcana.opponent import update_prior

EXCLUDE = {"porfiry-v1"}   # superseded by porfiry
POOL = sorted(d for d in DECKS if d not in EXCLUDE)
AIS = ("megatron", "optimus")   # seat 0, seat 1
A = None


def play_game(decks, first, seed, priors):
    pols = [MCTSPolicy(seed * 31 + 1), LookaheadPolicy(seed * 31 + 2)]
    for p in (0, 1):
        pols[p].deck_prior = priors[p]
    g = Game([DECKS[decks[0]], DECKS[decks[1]]], pols, seed=seed, first=first)
    t0 = time.time()
    w = g.play_game()
    for p in (0, 1):
        priors[p] = update_prior(g, p, DECKS, priors[p])
    pl = g.players
    return {"first": AIS[first], "winner": AIS[w] if w is not None else None, "turns": g.turn, "seed": seed,
            "lore": [pl[0].lore, pl[1].lore], "ink": [len(pl[0].inkwell), len(pl[1].inkwell)],
            "deck_out": [len(pl[0].deck) == 0, len(pl[1].deck) == 0], "secs": round(time.time() - t0, 1)}


def play_match(mid):
    seed = A.seed * 100000 + mid
    rng = random.Random(seed)
    decks = (rng.choice(POOL), rng.choice(POOL))
    first = rng.randrange(2)
    wins, games, priors = [0, 0], [], [None, None]
    while max(wins) < 2 and len(games) < 6:
        r = play_game(decks, first, seed * 10 + len(games), priors)
        games.append(r)
        if r["winner"] is None:
            continue           # draw: replay with the same first player
        w = AIS.index(r["winner"])
        wins[w] += 1
        first = 1 - w          # loser goes first
    win = AIS[0] if wins[0] > wins[1] else AIS[1] if wins[1] > wins[0] else None
    return {"match": mid, "deck_megatron": decks[0], "deck_optimus": decks[1], "seed": seed,
            "winner": win, "score": {"megatron": wins[0], "optimus": wins[1]}, "games": games}


def _init(a):
    global A
    A = a


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--matches", type=int, default=200)
    ap.add_argument("--seed", type=int, default=1208)
    ap.add_argument("--procs", type=int, default=os.cpu_count())
    ap.add_argument("--out", required=True)
    A = ap.parse_args()
    os.makedirs(os.path.dirname(A.out) or ".", exist_ok=True)
    done = set()
    if os.path.exists(A.out):
        done = {json.loads(l)["match"] for l in open(A.out) if l.strip()}
    jobs = [i for i in range(A.matches) if i not in done]
    print(f"{len(done)} done, {len(jobs)} to run, pool {POOL}", flush=True)
    t0 = time.time()
    with mp.Pool(A.procs, initializer=_init, initargs=(A,)) as pool, open(A.out, "a") as f:
        for k, m in enumerate(pool.imap_unordered(play_match, jobs)):
            f.write(json.dumps(m) + "\n"); f.flush()
            print(f"{k+1}/{len(jobs)} {time.time()-t0:.0f}s", flush=True)
    print(f"done in {time.time()-t0:.0f}s -> {A.out}")

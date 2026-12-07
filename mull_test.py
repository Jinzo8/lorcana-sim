"""Best-of-3 test: matchup mulligan (mull="model": general model in game 1, the matchup's model once
earlier games showed the opponent's deck) vs the checklist mulligan. Both sides remember what they saw.

python mull_test.py --matches 4 --out results/mulligan/bo3-model-vs-checklist.jsonl
"""
import argparse, json, multiprocessing as mp, os, random, time
from lorcana.ai import LookaheadPolicy
from lorcana.decks import DECKS
from lorcana.engine import Game
from lorcana.opponent import update_prior

BASE = {"all_challenges": True, "top_k": 6, "samples": 4, "feat": "all", "w": {"learned": 1}}
NEW = dict(BASE, mull="model")
DECKS_T = ["porfiry", "amber-steel-worlds", "lilo-stitch-songs", "circle-of-life-worlds"]


def match(job):
    mid, deck_new, deck_old, seed = job
    rng = random.Random(seed)
    first = rng.randrange(2)
    wins, games, priors = [0, 0], [], [None, None]
    while max(wins) < 2 and len(games) < 5:
        s = seed * 10 + len(games)
        pols = [LookaheadPolicy(s * 31 + 1, **NEW), LookaheadPolicy(s * 31 + 2, **BASE)]
        for p in (0, 1):
            pols[p].deck_prior = priors[p]
        g = Game([DECKS[deck_new], DECKS[deck_old]], pols, seed=s, first=first)
        w = g.play_game()
        for p in (0, 1):
            priors[p] = update_prior(g, p, DECKS, priors[p])
        games.append({"first": first, "winner": w, "bottomed": [g.opening[0]["bottomed"], g.opening[1]["bottomed"]]})
        if w is None:
            continue
        wins[w] += 1
        first = 1 - w
    return {"match": mid, "deck_new": deck_new, "deck_old": deck_old, "winner": 0 if wins[0] == 2 else 1,
            "score": wins, "games": games}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--matches", type=int, default=4, help="matches per ordered deck pair")
    ap.add_argument("--seed", type=int, default=21)
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    pairs = [(x, y) for x in DECKS_T for y in DECKS_T if x != y]
    jobs = [(i, x, y, a.seed * 100000 + i) for i, (x, y) in enumerate(pairs * a.matches)]
    t0 = time.time()
    with open(a.out, "w") as f, mp.Pool(os.cpu_count()) as pool:
        for k, m in enumerate(pool.imap_unordered(match, jobs)):
            f.write(json.dumps(m) + "\n"); f.flush()
            if (k + 1) % 8 == 0:
                print(f"  {k+1}/{len(jobs)} matches, {time.time()-t0:.0f}s", flush=True)


if __name__ == "__main__":
    main()

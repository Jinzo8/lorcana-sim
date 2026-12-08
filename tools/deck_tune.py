"""P8: deckbuilding by card-swap hill climbing.

Starting from a list, each round tries `--swaps` random one-card swaps (take out one copy of a card, put in one
copy of a Core card in the deck's colours, at most 4 copies). Each candidate plays the field (`--field`, default
every other meta deck) on the SAME seeds as the current list, both play orders, so card and seat luck cancel
(paired games). The best swap is kept if its paired gain clears `--z` standard errors; else the round stops early.
Confirm a final list on fresh seeds with h2h_all.py before trusting it.

python tools/deck_tune.py --deck porfiry --rounds 5 --swaps 8 --games 40
python tools/deck_tune.py --deck porfiry --ai '{"ai":"lookahead","kw":{"samples":2}}' --games 20   # slower, closer to real play
Writes decks/<deck>-tuned.txt (one "N cardid  # name" per line) and prints every accepted swap.
"""
import argparse
import json
import math
import multiprocessing as mp
import os
import random
import sys
from collections import Counter

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)


def core_pool(colors):
    from lorcana.cards import CARDS, ALIASES
    path = os.path.join(ROOT, "lorcana", "data", "core_cards.json")
    ids = [e["id"] for e in json.load(open(path, encoding="utf-8"))["cards"]]
    out = []
    for i in ids:
        c = ALIASES.get(i, i)
        d = CARDS.get(c)
        if d and set(d.colors) <= set(colors) and c not in out:
            out.append(c)
    return out


def make(cfg, seed):
    from h2h_all import AIS, weights
    return AIS[cfg.get("ai", "greedy")](seed, w=weights(cfg.get("w")), **cfg.get("kw", {}))


def one(job):
    from lorcana.decks import DECKS
    from lorcana.engine import Game
    deck, opp, first, seed, cfg = job
    g = Game([deck, DECKS[opp]], [make(cfg, seed * 2 + 1), make(cfg, seed * 2 + 2)], seed=seed, first=first)
    w = g.play_game()
    return 0.5 if w is None else (1.0 if w == 0 else 0.0)


def score(pool, deck, field, games, seed, cfg):
    jobs = []
    for k, opp in enumerate(field):
        for i in range(games):
            jobs.append((deck, opp, i % 2, seed + 1000 * k + i, cfg))
    return pool.map(one, jobs, chunksize=4)


def main():
    from lorcana.cards import CARDS
    from lorcana.decks import DECKS, validate
    ap = argparse.ArgumentParser()
    ap.add_argument("--deck", required=True)
    ap.add_argument("--field", nargs="*")
    ap.add_argument("--rounds", type=int, default=5)
    ap.add_argument("--swaps", type=int, default=8)
    ap.add_argument("--games", type=int, default=40, help="games per opposing deck per candidate")
    ap.add_argument("--z", type=float, default=2.0)
    ap.add_argument("--ai", default='{"ai":"greedy"}')
    ap.add_argument("--seed", type=int, default=91000)
    ap.add_argument("--workers", type=int, default=os.cpu_count())
    args = ap.parse_args()
    cfg = json.loads(args.ai)
    deck = list(DECKS[args.deck])
    colors = sorted({c for cid in deck for c in CARDS[cid].colors})
    cands = core_pool(colors)
    field = args.field or [d for d in DECKS if d != args.deck]
    rng = random.Random(args.seed)
    with mp.Pool(args.workers) as pool:
        for r in range(args.rounds):
            seed = args.seed + 100000 * (r + 1)
            base = score(pool, deck, field, args.games, seed, cfg)
            print(f"round {r + 1}: current list {100 * sum(base) / len(base):.1f}% vs the field", flush=True)
            best = None
            for _ in range(args.swaps):
                have = Counter(deck)
                out = rng.choice(sorted(have))
                inn = rng.choice([c for c in cands if have.get(c, 0) < 4 and c != out])
                new = list(deck)
                new.remove(out)
                new.append(inn)
                try:
                    validate(new)
                except AssertionError:
                    continue
                res = score(pool, new, field, args.games, seed, cfg)
                diffs = [a - b for a, b in zip(res, base)]
                m = sum(diffs) / len(diffs)
                sd = math.sqrt(sum((d - m) ** 2 for d in diffs) / max(1, len(diffs) - 1)) / math.sqrt(len(diffs))
                z = m / sd if sd > 0 else 0.0
                print(f"  -{CARDS[out].full_name} +{CARDS[inn].full_name}: {100 * m:+.1f} pts (z {z:.1f})", flush=True)
                if z >= args.z and (best is None or m > best[0]):
                    best = (m, out, inn, new)
            if best is None:
                print("no swap cleared the bar; stopping")
                break
            m, out, inn, deck = best
            print(f"  kept: -{CARDS[out].full_name} +{CARDS[inn].full_name} ({100 * m:+.1f} pts)")
    path = os.path.join(ROOT, "decks", f"{args.deck}-tuned.txt")
    with open(path, "w", encoding="utf-8") as f:
        for cid, n in sorted(Counter(deck).items()):
            f.write(f"{n} {cid}  # {CARDS[cid].full_name}\n")
    print("wrote", path)


if __name__ == "__main__":
    main()

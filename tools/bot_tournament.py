"""Double-elimination tournament between the named bots (lorcana/bots.py), best-of-3 matches.

    python tools/bot_tournament.py                       # CODY, MOOO, MATT, ZACH, random seeding and decks
    python tools/bot_tournament.py --seed 5 --bo 5

Each bot brings one deck for the whole event, drawn at random from the pool (no two bots share a deck). In a match
the first game's first player is a coin flip and the loser of each game goes first in the next. Bracket for 4:
winners round 1 (1v4, 2v3), winners final, losers round 1 (the two round-1 losers), losers final (vs the winners
final loser), grand final; if the losers-bracket player wins the grand final, a reset match decides it.
"""
import argparse
import json
import os
import random
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
os.chdir(ROOT)

import h2h_all as H  # noqa: E402
from lorcana.bots import BOTS  # noqa: E402
from lorcana.decks import DECKS, EXTRA_DECKS  # noqa: E402
from lorcana.engine import Game  # noqa: E402
from lorcana import rust  # noqa: E402

ALL_DECKS = {**DECKS, **EXTRA_DECKS}


def match(a, b, decks, bo, rng, log):
    need, wins, first, games = bo // 2 + 1, {a: 0, b: 0}, rng.randrange(2), []
    while max(wins.values()) < need:
        s = rng.randrange(10 ** 9)
        if rust.usable([a, b]):
            r = rust.play_one(rust.job([a, b], [s * 13 + 1, s * 13 + 2], [ALL_DECKS[decks[a]], ALL_DECKS[decks[b]]],
                                       s, first))
            w, lore, turn = r["winner"], r["lore"], r["turn"]
        else:
            g = Game([ALL_DECKS[decks[a]], ALL_DECKS[decks[b]]],
                     [H.make(H.config(a), s * 13 + 1), H.make(H.config(b), s * 13 + 2)], seed=s, first=first)
            w = g.play_game()
            lore, turn = [p.lore for p in g.players], g.turn
        if w is None:   # draw / turn limit: replay with a new shuffle
            continue
        winner, loser = (a, b) if w == 0 else (b, a)
        wins[winner] += 1
        games.append({"winner": winner, "first": (a, b)[first], "lore": lore, "turns": turn})
        first = 1 if winner == a else 0
    winner = a if wins[a] > wins[b] else b
    log.append({"a": a, "b": b, "score": [wins[a], wins[b]], "winner": winner, "games": games})
    return winner, (b if winner == a else a)


def run(bots, deck_pool, bo, seed):
    rng = random.Random(seed)
    seeds = bots[:]
    rng.shuffle(seeds)
    decks = dict(zip(seeds, rng.sample(deck_pool, len(seeds))))
    log, rounds = [], []

    def play(name, a, b):
        w, l = match(a, b, decks, bo, rng, log)
        m = log[-1]
        rounds.append((name, a, b, m["score"], w))
        return w, l
    s1, s2, s3, s4 = seeds
    w1, l1 = play("Winners round 1", s1, s4)
    w2, l2 = play("Winners round 1", s2, s3)
    wf, wl = play("Winners final", w1, w2)
    lr, _ = play("Losers round 1", l1, l2)
    lf, _ = play("Losers final", wl, lr)
    champ, runner = play("Grand final", wf, lf)
    if champ == lf:
        champ, runner = play("Grand final reset", wf, lf)
    return seeds, decks, rounds, champ, runner, log


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--bots", default=",".join(BOTS))
    ap.add_argument("--bo", type=int, default=3)
    ap.add_argument("--seed", type=int, default=None)
    ap.add_argument("--decks", default="", help="deck pool (default: DECKS without porfiry-v1, plus EXTRA_DECKS' CCQ and Glasgow)")
    ap.add_argument("--out", default="")
    a = ap.parse_args()
    seed = a.seed if a.seed is not None else random.randrange(10 ** 6)
    pool = [d for d in a.decks.split(",") if d] or \
        [d for d in DECKS if d != "porfiry-v1"] + ["amethyst-steel-ccq", "amethyst-ruby-glasgow"]
    bots = [b.strip().lower() for b in a.bots.split(",")]
    if len(bots) != 4:
        sys.exit("the bracket is for 4 bots")
    seeds, decks, rounds, champ, runner, log = run(bots, pool, a.bo, seed)
    out = [f"# Double-elimination tournament (seed {seed}, best of {a.bo})\n", "| Seed | Bot | Deck |", "| --- | --- | --- |"]
    out += [f"| {i + 1} | {b.upper()} | {decks[b]} |" for i, b in enumerate(seeds)]
    out += ["", "| Round | Match | Score | Winner |", "| --- | --- | --- | --- |"]
    out += [f"| {n} | {x.upper()} vs {y.upper()} | {s[0]}-{s[1]} | {w.upper()} |" for n, x, y, s, w in rounds]
    out += ["", f"**Champion: {champ.upper()}** ({decks[champ]}), runner-up {runner.upper()} ({decks[runner]})"]
    print("\n".join(out))
    if a.out:
        with open(a.out, "w") as f:
            json.dump({"seed": seed, "bo": a.bo, "seeds": seeds, "decks": decks, "champion": champ, "matches": log}, f, indent=1)


if __name__ == "__main__":
    main()

"""Play best-of-3 matches between many deck pairings and save per-game details as JSON lines.

Match rules: game 1 first player by coin flip; in games 2 and 3 the loser of the previous game goes first
(the usual choice for the loser in Core). Both sides use the strongest look-ahead AI settings found so far.

Usage:
    python match.py --plan default --out results/bo3/bo3-100.jsonl
    python match.py --pairs porfiry:circle-of-life-worlds --matches 20 --out results/bo3/x.jsonl
"""
import argparse
import json
import multiprocessing as mp
import os
import random
import time

from lorcana.ai import LookaheadPolicy
from lorcana.decks import DECKS, validate
from lorcana.engine import Game
from lorcana.opponent import update_prior

MEMORY = True   # players remember the opponent's deck from earlier games of the match (--no-memory turns off)

BASE_KW = {"all_challenges": True, "top_k": 6, "samples": 4, "feat": "all"}
DECK_KW = {"circle-of-life-worlds": {"w": {"race": 5.5}}}   # tuned in the Circle of Life thread


def kw_for(deck):
    kw = dict(BASE_KW)
    for k, v in DECK_KW.get(deck, {}).items():
        kw[k] = dict(kw.get(k) or {}, **v) if k == "w" else v
    return kw


def default_plan():
    """100 matches: Porfiry vs every other deck x10 (50), every other pairing x5 (50)."""
    others = [d for d in DECKS if d != "porfiry"]
    plan = [("porfiry", o) for o in others for _ in range(10)]
    for i, a in enumerate(others):
        for b in others[i + 1:]:
            plan += [(a, b)] * 5
    return plan


def play_game(deck_a, deck_b, first, seed, priors=None):
    pols = [LookaheadPolicy(seed * 31 + 1, **kw_for(deck_a)), LookaheadPolicy(seed * 31 + 2, **kw_for(deck_b))]
    if priors is not None:
        for p in (0, 1):
            pols[p].deck_prior = priors[p]
    g = Game([DECKS[deck_a], DECKS[deck_b]], pols, seed=seed, first=first)
    g.track = {}
    w = g.play_game()
    if priors is not None:
        for p in (0, 1):
            priors[p] = update_prior(g, p, DECKS, priors[p])
    t = g.track
    return {
        "first": first, "winner": w, "turns": g.turn, "seed": seed,
        "lore": [g.players[0].lore, g.players[1].lore],
        "turns_taken": [g.players[0].turns_taken, g.players[1].turns_taken],
        "missed_ink": [g.players[0].missed_ink, g.players[1].missed_ink],
        "ink": [len(g.players[0].inkwell), len(g.players[1].inkwell)],
        "deck_out": [len(g.players[0].deck) == 0, len(g.players[1].deck) == 0],
        "mulligan": t.get("mulligan", [0, 0]),
        "opening": t.get("opening", [[], []]),
        "plays": t.get("plays", [[], []]),
        "quest_lore": t.get("quest_lore", [{}, {}]),
    }


def play_match(args):
    mid, deck_a, deck_b, seed = args
    rng = random.Random(seed)
    first = rng.randrange(2)
    wins = [0, 0]
    games = []
    priors = [None, None] if MEMORY else None
    while max(wins) < 2:
        r = play_game(deck_a, deck_b, first, seed * 10 + len(games), priors)
        games.append(r)
        w = r["winner"]
        if w is None:          # draw (rare): replay with the same first player
            continue
        wins[w] += 1
        first = 1 - w          # loser goes first next game
    return {"match": mid, "deck_a": deck_a, "deck_b": deck_b, "seed": seed,
            "winner": 0 if wins[0] == 2 else 1, "score": wins, "games": games}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--plan", default="default")
    ap.add_argument("--pairs", default=None, help="comma list deckA:deckB (overrides --plan)")
    ap.add_argument("--matches", type=int, default=10, help="matches per pair with --pairs")
    ap.add_argument("--repeat", type=int, default=1, help="repeat the plan N times (bigger follow-up runs)")
    ap.add_argument("--seed", type=int, default=7)
    ap.add_argument("--procs", type=int, default=os.cpu_count())
    ap.add_argument("--out", required=True)
    ap.add_argument("--no-memory", action="store_true", help="players forget the opponent's deck between games")
    ap.add_argument("--learned", action="store_true", help="use the learned win-probability eval")
    a = ap.parse_args()
    global MEMORY
    MEMORY = not a.no_memory
    if a.learned:
        BASE_KW["w"] = {"learned": 1}
    if a.pairs:
        plan = [tuple(p.split(":")) for p in a.pairs.split(",") for _ in range(a.matches)]
    else:
        plan = default_plan()
    plan = plan * a.repeat
    for d in {d for pair in plan for d in pair}:
        validate(DECKS[d])
    jobs = [(i, x, y, a.seed * 100000 + i) for i, (x, y) in enumerate(plan)]
    os.makedirs(os.path.dirname(a.out) or ".", exist_ok=True)
    t0 = time.time()
    with open(a.out, "w") as f, mp.Pool(a.procs) as pool:
        for k, m in enumerate(pool.imap_unordered(play_match, jobs)):
            f.write(json.dumps(m) + "\n"); f.flush()   # saved as each match finishes
            if (k + 1) % 10 == 0:
                print(f"  {k+1}/{len(jobs)} matches, {time.time()-t0:.0f}s", flush=True)
    print(f"done: {len(jobs)} matches in {time.time()-t0:.0f}s -> {a.out}")


if __name__ == "__main__":
    main()

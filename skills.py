"""Measure how many win points each AI skill is worth for one deck (paired seeds: every arm plays
the same shuffles against the same opponents, so differences come from the skill, not the deal).

Usage: python skills.py --decks all --games 20 --out results/skills/run.jsonl
(each listed deck gets the skill and plays every other listed deck, which keeps the base AI)
"""
import argparse
import json
import multiprocessing as mp
import os
import time

from lorcana.ai import GreedyPolicy, LookaheadPolicy
from lorcana.decks import DECKS
from lorcana.engine import Game

BASE = {"all_challenges": True, "top_k": 6, "samples": 4, "feat": "all"}
ALL = list(GreedyPolicy.ALL_FEATURES)
ARMS = {
    "baseline": {},
    "think_harder": {"top_k": 10, "samples": 10},                 # same depth, more candidates and samples
    "two_turns_ahead": {"extra_turns": 2},                        # also plays out our next turn + their reply
    "hand_reading": {"feat": ALL + ["read_hand"]},
    "matchup_mulligan": {"feat": ALL + ["mull_matchup"]},
    "learned_eval": {"w": {"learned": 1}},
    "play_around": {"feat": ALL + ["play_around"]},                 # ink/cost reads: weigh their likely answers
    "infer_deck": {"feat": ALL + ["infer_deck"]},                   # no peeking: infer their list from seen cards
    "predict_both": {"feat": ALL + ["play_around", "infer_deck"]},
}
DECKS_ALL = ["porfiry", "amber-steel-worlds", "lilo-stitch-songs", "circle-of-life-worlds", "detectives-worlds"]
OPP_KW = {"circle-of-life-worlds": {"w": {"race": 5.5}}}


def _kw(deck, arm=None):
    kw = dict(BASE)
    for extra in (OPP_KW.get(deck, {}), ARMS[arm] if arm else {}):
        for k, v in extra.items():
            kw[k] = dict(kw.get(k) or {}, **v) if k == "w" else v
    return kw


def one(job):
    arm, deck, opp, seed, first = job
    kw_a = _kw(deck, arm)
    kw_b = _kw(opp)
    t0 = time.time()
    g = Game([DECKS[deck], DECKS[opp]], [LookaheadPolicy(seed * 31 + 1, **kw_a), LookaheadPolicy(seed * 31 + 2, **kw_b)],
             seed=seed, first=first)
    w = g.play_game()
    return {"arm": arm, "deck": deck, "opp": opp, "seed": seed, "first": first, "winner": w, "turns": g.turn,
            "lore": [g.players[0].lore, g.players[1].lore], "secs": round(time.time() - t0, 2)}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--decks", default="all")
    ap.add_argument("--games", type=int, default=20, help="games per (deck, opponent) pair per arm")
    ap.add_argument("--arms", default=",".join(ARMS))
    ap.add_argument("--seed", type=int, default=3)
    ap.add_argument("--out", required=True)
    ap.add_argument("--learned", action="store_true", help="both sides use the learned win-probability eval")
    a = ap.parse_args()
    if a.learned:
        BASE["w"] = {"learned": 1}
    arms = a.arms.split(",")
    decks = DECKS_ALL if a.decks == "all" else a.decks.split(",")
    pairs = [(d, o) for d in decks for o in decks if d != o]
    # interleave so a stopped run still has balanced data; same seed for every arm (paired)
    jobs = [(arm, d, o, a.seed * 100000 + i * 100 + k, i % 2)
            for i in range(a.games) for k, (d, o) in enumerate(pairs) for arm in arms]
    os.makedirs(os.path.dirname(a.out) or ".", exist_ok=True)
    t0 = time.time()
    with open(a.out, "w") as f, mp.Pool(os.cpu_count()) as pool:
        for k, r in enumerate(pool.imap_unordered(one, jobs, chunksize=2)):
            f.write(json.dumps(r) + "\n"); f.flush()
            if (k + 1) % 200 == 0:
                print(f"  {k+1}/{len(jobs)} games, {time.time()-t0:.0f}s", flush=True)
    print(f"done {len(jobs)} games in {time.time()-t0:.0f}s")


if __name__ == "__main__":
    main()

"""Run many games in parallel and save per-game results as JSON lines.

Usage: python batch.py --deck-a porfiry --deck-b amber-steel-worlds --games 1000 --ai-a lookahead --out results/x.jsonl
       python batch.py --deck-a amethyst-steel-ccq --deck-b amber-steel-worlds --ai-a zach --ai-b zach --games 200

--ai-a / --ai-b take anything h2h_all.py takes: greedy, lookahead, optimus, megatron, a named bot (cody / mooo /
matt / zach, lorcana/bots.py) or a JSON config. --kw-a / --kw-b add policy options on top. Decks: DECKS and
EXTRA_DECKS (lorcana/decks.py). --logs DIR saves each game's full log as DIR/<seed>.txt.
"""
import argparse
import json
import math
import multiprocessing as mp
import os
import time
from collections import Counter

from h2h_all import config, make
from lorcana.decks import DECKS, EXTRA_DECKS, validate
from lorcana.engine import Game

ALL_DECKS = {**DECKS, **EXTRA_DECKS}


def policy(name, kw, seed):
    cfg = config(name)
    cfg["kw"] = {**cfg.get("kw", {}), **kw}
    return make(cfg, seed)


def play_one(args):
    deck_a, deck_b, ai_a, ai_b, seed, first, kw_a, kw_b, logs = args
    g = Game([ALL_DECKS[deck_a], ALL_DECKS[deck_b]], [policy(ai_a, kw_a, seed * 31 + 1), policy(ai_b, kw_b, seed * 31 + 2)],
             seed=seed, first=first, log=bool(logs))
    # record opening hands after mulligan
    w = g.play_game()
    if logs:
        with open(os.path.join(logs, f"{seed}.txt"), "w") as f:
            f.write("\n".join(g.log_lines) + "\n")
    return {
        "seed": seed, "first": first, "winner": w, "turns": g.turn,
        "lore": [g.players[0].lore, g.players[1].lore],
        "missed_ink": [g.players[0].missed_ink, g.players[1].missed_ink],
        "ink": [len(g.players[0].inkwell), len(g.players[1].inkwell)],
        "opening": g.opening,
        # per finished turn of each player: (quests, challenges, characters played, ink left unspent)
        "turn_stats": [list(map(list, g.players[0].turn_stats)), list(map(list, g.players[1].turn_stats))],
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--deck-a", default="porfiry")
    ap.add_argument("--deck-b", default="amber-steel-worlds")
    ap.add_argument("--ai-a", default="lookahead")
    ap.add_argument("--ai-b", default="lookahead")
    ap.add_argument("--games", type=int, default=100)
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--procs", type=int, default=os.cpu_count())
    ap.add_argument("--out", default=None)
    ap.add_argument("--first", type=int, default=-1, help="-1 alternate, 0 deck A first, 1 deck B first")
    ap.add_argument("--kw-a", default="{}")
    ap.add_argument("--kw-b", default="{}")
    ap.add_argument("--logs", default=None, help="directory: save every game's full log there")
    a = ap.parse_args()
    validate(ALL_DECKS[a.deck_a]); validate(ALL_DECKS[a.deck_b])
    if a.logs:
        os.makedirs(a.logs, exist_ok=True)
    kw_a, kw_b = json.loads(a.kw_a), json.loads(a.kw_b)
    jobs = [(a.deck_a, a.deck_b, a.ai_a, a.ai_b, a.seed * 100000 + i, i % 2 if a.first < 0 else a.first, kw_a, kw_b, a.logs)
            for i in range(a.games)]
    t0 = time.time()
    out = None
    if a.out:
        os.makedirs(os.path.dirname(a.out) or ".", exist_ok=True)
        out = open(a.out, "a")   # one line per game, written as each game finishes
    with mp.Pool(a.procs) as pool:
        res = []
        for k, r in enumerate(pool.imap_unordered(play_one, jobs, chunksize=2)):
            res.append(r)
            if out:
                out.write(json.dumps({"deck_a": a.deck_a, "deck_b": a.deck_b, "ai_a": a.ai_a, "ai_b": a.ai_b,
                                      "kw_a": kw_a, "kw_b": kw_b, **r}) + "\n")
                out.flush()
            if (k + 1) % 250 == 0:
                print(f"  {k+1} games, {a.deck_a} wins {sum(x['winner'] == 0 for x in res)}", flush=True)
    dt = time.time() - t0
    n = len(res)
    wa = sum(r["winner"] == 0 for r in res)
    wb = sum(r["winner"] == 1 for r in res)
    p = wa / max(1, wa + wb)
    se = math.sqrt(p * (1 - p) / max(1, wa + wb))
    otp = [sum(1 for r in res if r["first"] == s and r["winner"] == s) / max(1, sum(1 for r in res if r["first"] == s)) for s in (0, 1)]
    a_first = sum(1 for r in res if r["first"] == 0 and r["winner"] == 0) / max(1, sum(1 for r in res if r["first"] == 0))
    a_second = sum(1 for r in res if r["first"] == 1 and r["winner"] == 0) / max(1, sum(1 for r in res if r["first"] == 1))
    print(f"{a.deck_a} ({a.ai_a}) vs {a.deck_b} ({a.ai_b}): {n} games in {dt:.0f}s")
    print(f"  {a.deck_a} win rate {100*p:.1f}% +/- {196*se:.1f} (95%)  [{wa}-{wb}, draws {n-wa-wb}]")
    print(f"  {a.deck_a} going first {100*a_first:.1f}%, going second {100*a_second:.1f}%")
    print(f"  avg turns {sum(r['turns'] for r in res)/n:.1f}; avg final lore {sum(r['lore'][0] for r in res)/n:.1f} vs {sum(r['lore'][1] for r in res)/n:.1f}")
    print(f"  missed ink drops (first 6 turns) per game: {sum(r['missed_ink'][0] for r in res)/n:.2f} vs {sum(r['missed_ink'][1] for r in res)/n:.2f}")
    if out:
        out.close()


if __name__ == "__main__":
    main()

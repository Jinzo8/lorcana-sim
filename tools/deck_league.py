"""Round-robin of the human-like bots (lorcana/bots.py) where each bot always plays one assigned deck.

    python tools/deck_league.py --games 500 --out results/bots/deck-league-500.jsonl
    python tools/deck_league.py --assign cody=amber-steel-worlds,zach=porfiry --games 40
    python tools/deck_league.py --out results/bots/deck-league-500.jsonl --report-only

Default assignment (deck picked to match each bot's style, see results/bots/deck-league.md):
  CODY (casual)  amber-steel-worlds     cheapest curve, almost all characters, no removal to aim
  MOOO (steady)  porfiry                fair Amber/Sapphire midrange, the typical "play a character, quest" deck
  MATT (racer)   princess-aggro-worlds  60 characters, no actions: develop wide and quest
  ZACH (thinker) circle-of-life-worlds  Worlds #1 combo/control, the most decisions (19 non-characters, 14 removal)

Games come in pairs on one seed (same shuffles): each bot goes first once. --games is the total, split as evenly as
possible over the pairings. Output rows use tools/bot_league.py's format, so its realism report applies too.
"""
import argparse
import itertools
import json
import os
import sys
from collections import defaultdict

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
os.chdir(ROOT)

import h2h_all as H  # noqa: E402
from lorcana.decks import DECKS as _MAIN_DECKS, EXTRA_DECKS  # noqa: E402

DECKS = {**_MAIN_DECKS, **EXTRA_DECKS}  # --assign may name any main or extra deck
from lorcana.engine import Game  # noqa: E402
from lorcana import rust  # noqa: E402
from tools import bot_league as BL  # noqa: E402

ASSIGN = {"cody": "amber-steel-worlds", "mooo": "porfiry", "matt": "princess-aggro-worlds",
          "zach": "circle-of-life-worlds"}


def jobs(assign, games, seed):
    bots = list(assign)
    pairs = list(itertools.combinations(bots, 2))
    n_pairs = games // 2
    out = []
    for p, (a, b) in enumerate(pairs):
        k = n_pairs // len(pairs) + (1 if p < n_pairs % len(pairs) else 0)
        for i in range(k):
            for first in (0, 1):
                out.append((a, b, assign[a], assign[b], i, first, seed + 1000 * p + i))
    return out


def play(job):
    a, b, da, db, block, first, s = job
    pols = [H.make(H.config(a), s * 13 + 1), H.make(H.config(b), s * 13 + 2)]
    g = Game([DECKS[da], DECKS[db]], pols, seed=s, first=first)
    w = g.play_game()
    return {"bots": [a, b], "decks": [da, db], "first": first, "winner": w, "block": block, "seed": s,
            "turns": sum(len(p.turn_stats) for p in g.players), "lore": [p.lore for p in g.players],
            "turn_stats": [[list(t) for t in p.turn_stats] for p in g.players]}


def rust_job(job):
    a, b, da, db, block, first, s = job
    return rust.job([a, b], [s * 13 + 1, s * 13 + 2], [DECKS[da], DECKS[db]], s, first)


def rust_row(job, r):
    a, b, da, db, block, first, s = job
    return {"bots": [a, b], "decks": [da, db], "first": first, "winner": r["winner"], "block": block, "seed": s,
            "turns": rust.turns(r), "lore": r["lore"], "turn_stats": r["turn_stats"]}


def extra(games, bots):
    """Going first vs second, and win length, per bot."""
    lines = ["\n## By play order (row bot's win rate)\n", "| Bot | Deck | Going first | Going second | Avg turns in wins |",
             "| --- | --- | --- | --- | --- |"]
    for bname in bots:
        f = [0.0, 0]
        s = [0.0, 0]
        wt = []
        deck = ""
        for r in games:
            for seat, nm in enumerate(r["bots"]):
                if nm != bname:
                    continue
                deck = r["decks"][seat]
                sc = 0.5 if r["winner"] is None else float(r["winner"] == seat)
                t = f if r["first"] == seat else s
                t[0] += sc
                t[1] += 1
                if r["winner"] == seat:
                    wt.append(r["turns"])
        lines.append(f"| {bname.upper()} | {deck} | {100 * f[0] / max(1, f[1]):.1f}% ({f[1]}) | "
                     f"{100 * s[0] / max(1, s[1]):.1f}% ({s[1]}) | {sum(wt) / max(1, len(wt)):.1f} |")
    draws = sum(1 for r in games if r["winner"] is None)
    lines.append(f"\nDraws / unfinished: {draws}")
    return "\n".join(lines)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--assign", default="", help="bot=deck,... (default: the style-matched assignment)")
    ap.add_argument("--games", type=int, default=500, help="total games")
    ap.add_argument("--seed", type=int, default=9100)
    ap.add_argument("--procs", type=int, default=os.cpu_count())
    ap.add_argument("--out", default="")
    ap.add_argument("--report-only", action="store_true")
    a = ap.parse_args()
    assign = dict(ASSIGN)
    if a.assign:
        assign = dict(x.split("=") for x in a.assign.split(","))
    for b, d in assign.items():
        H.config(b)
        if d not in DECKS:
            sys.exit(f"unknown deck {d}")
    bots = list(assign)
    if a.report_only:
        with open(a.out) as f:
            games = [json.loads(x) for x in f if x.strip()]
    else:
        js = jobs(assign, a.games, a.seed)
        # slowest (search-bot) games first so the pool doesn't end on a long tail
        js.sort(key=lambda j: -(("zach" in j[:2]) + 0))
        games = []
        f = open(a.out, "w") if a.out else None
        for i, r in enumerate(rust.imap(play, rust_job, rust_row, js, a.procs, lambda j: rust.usable(j[:2]))):
            games.append(r)
            if f:
                f.write(json.dumps(r) + "\n")
                f.flush()
            if (i + 1) % 25 == 0:
                print(f"{i + 1}/{len(js)} games", file=sys.stderr, flush=True)
        if f:
            f.close()
    print("Decks: " + ", ".join(f"{b.upper()} = {d}" for b, d in assign.items()) + "\n")
    print(BL.report(games, bots))
    print(extra(games, bots))


if __name__ == "__main__":
    main()

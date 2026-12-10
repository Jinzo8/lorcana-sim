"""Round-robin of the named human-like bots (lorcana/bots.py: CODY, MOOO, MATT, ZACH) plus a realism report.

    python tools/bot_league.py --games 96                     # 96 games per pairing, all bots
    python tools/bot_league.py --bots cody,mooo --games 40 --out results/bots/x.jsonl
    python tools/bot_league.py --bots cody,mooo,matt,zach,optimus      # with the main AI as a yardstick

Pairings use h2h_all.py's duplicate format: games come in blocks of 4 on one seed (same shuffles), each bot plays
each deck once going first and once going second, and the deck pairing rotates over every pairing and mirror.

Realism: each bot's per-turn habits (lorcana/engine.py PlayerState.turn_stats) next to real duels.ink players'
(lorcana/data/human_style.json, fitted by tools/human_model.py from 1,031 Set 14 games, 18,145 player turns):
quest share (quests / (quests + challenges)), ink left unused at end of turn, characters played per turn, and
player turns per game. "Off by" is the average relative gap over those four, so lower = more human. The real
games use the Set 14 ladder's decks, the sim our deck pool, and real games include concessions, so treat small
gaps as noise and look at the big ones.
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
from lorcana.bots import ABOUT, BOTS  # noqa: E402
from lorcana.decks import DECKS, EXTRA_DECKS  # noqa: E402

ALL_DECKS = {**DECKS, **EXTRA_DECKS}
from lorcana.engine import Game  # noqa: E402
from lorcana import rust  # noqa: E402

HUMAN_FILE = os.path.join(ROOT, "lorcana", "data", "human_style.json")
STATS = ("quest_share", "ink_left", "chars", "turns")


def human_reference():
    with open(HUMAN_FILE) as f:
        d = json.load(f)
    ref = dict(d["profile"])
    ref["turns"] = round(d["turns"] / d["games"], 1)   # whole player turns per game, both players
    return ref, d


def jobs(bots, games, seed, decks):
    names = decks or list(DECKS)
    pairs = list(itertools.combinations(names, 2)) + [(n, n) for n in names]
    out = []
    for a, b in itertools.combinations(bots, 2):
        for i in range(games):
            block, k = divmod(i, 4)
            out.append((a, b, block, k, pairs[block % len(pairs)], seed))
    return out


def play(job):
    a, b, block, k, (da, db), seed = job
    a_seat, first = k % 2, k // 2
    s = seed + block
    pols = [H.make(H.config(a), s * 13 + 1 + a_seat), H.make(H.config(b), s * 13 + 2 - a_seat)]
    names = [a, b]
    if a_seat == 1:
        pols, names = pols[::-1], names[::-1]
    g = Game([ALL_DECKS[da], ALL_DECKS[db]], pols, seed=s, first=first)
    w = g.play_game()
    return {"bots": names, "decks": [da, db], "first": first, "winner": w, "block": block,
            "turns": sum(len(p.turn_stats) for p in g.players), "lore": [p.lore for p in g.players],
            "turn_stats": [[list(t) for t in p.turn_stats] for p in g.players]}


def rust_job(job):
    a, b, block, k, (da, db), seed = job
    a_seat, first = k % 2, k // 2
    s = seed + block
    bots, seeds = [a, b], [s * 13 + 1 + a_seat, s * 13 + 2 - a_seat]
    if a_seat == 1:
        bots, seeds = bots[::-1], seeds[::-1]
    return rust.job(bots, seeds, [ALL_DECKS[da], ALL_DECKS[db]], s, first)


def rust_row(job, r):
    a, b, block, k, (da, db), seed = job
    names = [a, b] if k % 2 == 0 else [b, a]
    return {"bots": names, "decks": [da, db], "first": k // 2, "winner": r["winner"], "block": block,
            "turns": rust.turns(r), "lore": r["lore"], "turn_stats": r["turn_stats"]}


def habits(games, bot):
    q = c = ch = left = n = 0
    turns = []
    for r in games:
        for seat, name in enumerate(r["bots"]):
            if name != bot:
                continue
            turns.append(r["turns"])
            for tq, tc, tch, tl in r["turn_stats"][seat]:
                q, c, ch, left, n = q + tq, c + tc, ch + tch, left + tl, n + 1
    n = max(n, 1)
    return {"quest_share": (q + 1) / (q + c + 2), "ink_left": left / n, "chars": ch / n,
            "turns": sum(turns) / max(1, len(turns))}


def off_by(h, ref):
    return sum(abs(h[k] - ref[k]) / ref[k] for k in STATS) / len(STATS)


def report(games, bots):
    ref, d = human_reference()
    lines = []
    score = defaultdict(float)
    played = defaultdict(int)
    vs = defaultdict(lambda: [0.0, 0])
    for r in games:
        for seat, name in enumerate(r["bots"]):
            sc = 0.5 if r["winner"] is None else float(r["winner"] == seat)
            score[name] += sc
            played[name] += 1
            other = r["bots"][1 - seat]
            vs[(name, other)][0] += sc
            vs[(name, other)][1] += 1
    lines.append(f"## Standings ({len(games)} games)\n")
    lines.append("| Bot | Style | Win rate | Games |")
    lines.append("| --- | --- | --- | --- |")
    for b in sorted(bots, key=lambda b: -score[b] / max(1, played[b])):
        lines.append(f"| {b.upper()} | {ABOUT.get(b, 'main AI, for comparison' if b == 'optimus' else '')} | {100 * score[b] / max(1, played[b]):.1f}% | {played[b]} |")
    lines.append("\n## Head to head (row bot's win rate vs column bot)\n")
    lines.append("| | " + " | ".join(b.upper() for b in bots) + " |")
    lines.append("| --- " * (len(bots) + 1) + "|")
    for a in bots:
        cells = []
        for b in bots:
            s, n = vs[(a, b)]
            cells.append("" if a == b or not n else f"{100 * s / n:.0f}% ({n})")
        lines.append(f"| {a.upper()} | " + " | ".join(cells) + " |")
    lines.append(f"\n## Realism vs real players ({d['games']:,} Set 14 duels.ink games)\n")
    lines.append("| Player | Quest share | Ink left / turn | Characters / turn | Player turns / game | Off by |")
    lines.append("| --- | --- | --- | --- | --- | --- |")
    lines.append(f"| Real players | {ref['quest_share']:.3f} | {ref['ink_left']:.2f} | {ref['chars']:.2f} | {ref['turns']:.1f} | |")
    rows = []
    for b in bots:
        h = habits(games, b)
        rows.append((off_by(h, ref), b, h))
    for o, b, h in sorted(rows):
        lines.append(f"| {b.upper()} | {h['quest_share']:.3f} | {h['ink_left']:.2f} | {h['chars']:.2f} | {h['turns']:.1f} | {100 * o:.0f}% |")
    return "\n".join(lines)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--bots", default=",".join(BOTS))
    ap.add_argument("--games", type=int, default=96, help="games per pairing (multiple of 4)")
    ap.add_argument("--seed", type=int, default=7000)
    ap.add_argument("--decks", default="", help="comma-separated deck names (default: the DECKS pool); EXTRA_DECKS names work too")
    ap.add_argument("--procs", type=int, default=os.cpu_count())
    ap.add_argument("--out", default="")
    ap.add_argument("--report-only", action="store_true", help="re-print the report from --out")
    a = ap.parse_args()
    bots = [b.strip().lower() for b in a.bots.split(",") if b.strip()]
    for b in bots:   # bots, or any h2h_all.py nickname (optimus, megatron, ...) as a yardstick
        try:
            H.config(b)
        except ValueError:
            sys.exit(f"unknown bot: {b} (have {list(BOTS)}, or an h2h_all.py nickname such as optimus)")
    if a.report_only:
        with open(a.out) as f:
            games = [json.loads(x) for x in f if x.strip()]
    else:
        js = jobs(bots, a.games, a.seed, [x for x in a.decks.split(",") if x])
        games = []
        f = open(a.out, "w") if a.out else None
        for i, r in enumerate(rust.imap(play, rust_job, rust_row, js, a.procs, lambda j: rust.usable(j[:2]))):
            games.append(r)
            if f:
                f.write(json.dumps(r) + "\n")
                f.flush()
            if (i + 1) % 50 == 0:
                print(f"{i + 1}/{len(js)} games", file=sys.stderr, flush=True)
        if f:
            f.close()
    print(report(games, bots))


if __name__ == "__main__":
    main()

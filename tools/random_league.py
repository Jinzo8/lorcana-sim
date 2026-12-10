"""Round-robin of the human-like bots (lorcana/bots.py) where both players get a random deck every game, and each bot
sees the opponent's ink colours before the mulligan (lorcana/matchup.py).

    python tools/random_league.py --games 504 --seed 12000 --out results/bots/random-league-on.jsonl
    python tools/random_league.py --games 504 --seed 12000 --no-reveal --out results/bots/random-league-off.jsonl
    python tools/random_league.py --out results/bots/random-league-on.jsonl --report-only
    python tools/random_league.py --compare results/bots/random-league-on.jsonl results/bots/random-league-off.jsonl

Game i (seed + i) draws both decks independently and uniformly from the deck pool (decks.PROVEN_DECKS by default
since 2026-12-10, --decks classic for the old decks.DECKS pool; mirrors allowed) and the first player by coin flip,
all from its own seed, so a run with --no-reveal on the same --seed plays
the same deals, decks and play order: only the mulligans (and what follows from them) can differ. --games is the
total, split evenly over the 6 pairings; the seat order alternates within a pairing.
"""
import argparse
import itertools
import json
import os
import random
import sys
from collections import defaultdict

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
os.chdir(ROOT)

import h2h_all as H  # noqa: E402
from lorcana.bots import BOTS  # noqa: E402
from lorcana.decks import DECKS, EXTRA_DECKS, deck_pool  # noqa: E402
from lorcana.engine import Game  # noqa: E402
from lorcana import rust  # noqa: E402
from lorcana.matchup import deck_colors, profile  # noqa: E402
from tools import bot_league as BL  # noqa: E402

ALL_DECKS = {**DECKS, **EXTRA_DECKS}


def jobs(bots, games, seed, pool, reveal):
    pairs = list(itertools.combinations(bots, 2))
    out, i = [], 0
    per = games // len(pairs)
    for p, (a, b) in enumerate(pairs):
        n = per + (1 if p < games % len(pairs) else 0)
        for j in range(n):
            names = [a, b] if j % 2 == 0 else [b, a]
            out.append((names, seed + i, pool, reveal))
            i += 1
    return out


def play(job):
    names, s, pool, reveal = job
    decks, first = _deal(s, pool)
    pols = [H.make(H.config(names[0]), s * 13 + 1), H.make(H.config(names[1]), s * 13 + 2)]
    g = Game([ALL_DECKS[decks[0]], ALL_DECKS[decks[1]]], pols, seed=s, first=first)
    g.reveal_colors = reveal
    w = g.play_game()
    speeds = []
    for q in (0, 1):
        pr = profile(deck_colors(ALL_DECKS[decks[1 - q]]))
        speeds.append(pr["speed"] if pr else None)
    return {"bots": names, "decks": decks, "first": first, "winner": w, "seed": s, "reveal": reveal,
            "mull": [pl.mulligan_n for pl in g.players], "opp_speed": speeds,
            "turns": sum(len(p.turn_stats) for p in g.players), "lore": [p.lore for p in g.players],
            "turn_stats": [[list(t) for t in p.turn_stats] for p in g.players]}


def _deal(s, pool):
    rng = random.Random(s * 7919 + 17)
    decks = [rng.choice(pool), rng.choice(pool)]
    return decks, rng.randrange(2)


def rust_job(job):
    names, s, pool, reveal = job
    decks, first = _deal(s, pool)
    return rust.job(names, [s * 13 + 1, s * 13 + 2], [ALL_DECKS[decks[0]], ALL_DECKS[decks[1]]], s, first)


def rust_row(job, r):
    names, s, pool, reveal = job
    decks, first = _deal(s, pool)
    speeds = []
    for q in (0, 1):
        pr = profile(deck_colors(ALL_DECKS[decks[1 - q]]))
        speeds.append(pr["speed"] if pr else None)
    return {"bots": names, "decks": decks, "first": first, "winner": r["winner"], "seed": s, "reveal": reveal,
            "mull": r["mull"], "opp_speed": speeds, "turns": rust.turns(r), "lore": r["lore"],
            "turn_stats": r["turn_stats"]}


def sc(r, seat):
    return 0.5 if r["winner"] is None else float(r["winner"] == seat)


def extra(games, bots):
    lines = []
    fw = sum(sc(r, r["first"]) for r in games)
    lines.append(f"\nFirst player won {100 * fw / max(1, len(games)):.1f}% of {len(games)} games. "
                 f"Draws / unfinished: {sum(r['winner'] is None for r in games)}.")
    lines.append("\n## Mulligans (row bot; cards put back per game, and share of hands with any put back)\n")
    lines.append("| Bot | All | vs fast colours | vs normal | vs slow |")
    lines.append("| --- | --- | --- | --- | --- |")
    for b in bots:
        cells = []
        for sp in (None, "fast", "normal", "slow"):
            ns = [r["mull"][s] for r in games for s in (0, 1)
                  if r["bots"][s] == b and (sp is None or r["opp_speed"][s] == sp)]
            cells.append(f"{sum(ns) / max(1, len(ns)):.2f} / {100 * sum(n > 0 for n in ns) / max(1, len(ns)):.0f}% ({len(ns)})")
        lines.append(f"| {b.upper()} | " + " | ".join(cells) + " |")
    lines.append("\n## Win rate by opponent's colours (row bot)\n")
    lines.append("| Bot | vs fast | vs normal | vs slow |")
    lines.append("| --- | --- | --- | --- |")
    for b in bots:
        cells = []
        for sp in ("fast", "normal", "slow"):
            ss = [sc(r, s) for r in games for s in (0, 1) if r["bots"][s] == b and r["opp_speed"][s] == sp]
            cells.append(f"{100 * sum(ss) / max(1, len(ss)):.1f}% ({len(ss)})")
        lines.append(f"| {b.upper()} | " + " | ".join(cells) + " |")
    return "\n".join(lines)


def compare(on, off, bots):
    """Same seeds with the colours shown (on) and hidden (off)."""
    a = {r["seed"]: r for r in on}
    b = {r["seed"]: r for r in off}
    seeds = sorted(set(a) & set(b))
    lines = [f"## Colours shown vs hidden, same {len(seeds)} deals\n",
             "| Bot | Win rate shown | Win rate hidden | Diff (paired, +-1.96 SE) | Cards put back shown | hidden | Hands where the mulligan changed |",
             "| --- | --- | --- | --- | --- | --- | --- |"]
    for bot in bots:
        d, won, woff, mon, moff, ch = [], [], [], [], [], 0
        for s in seeds:
            x, y = a[s], b[s]
            for seat in (0, 1):
                if x["bots"][seat] != bot:
                    continue
                won.append(sc(x, seat))
                woff.append(sc(y, seat))
                d.append(won[-1] - woff[-1])
                mon.append(x["mull"][seat])
                moff.append(y["mull"][seat])
                ch += x["mull"][seat] != y["mull"][seat]
        n = max(1, len(d))
        mean = sum(d) / n
        var = sum((v - mean) ** 2 for v in d) / max(1, n - 1)
        se = (var / n) ** 0.5
        lines.append(f"| {bot.upper()} | {100 * sum(won) / n:.1f}% | {100 * sum(woff) / n:.1f}% | "
                     f"{100 * mean:+.1f} +- {196 * se:.1f} | {sum(mon) / n:.2f} | {sum(moff) / n:.2f} | "
                     f"{100 * ch / n:.0f}% ({ch}/{len(d)}) |")
    flips = sum(a[s]["winner"] != b[s]["winner"] for s in seeds)
    lines.append(f"\nGames with a different winner: {flips} of {len(seeds)}. Count changes include games where an "
                 "earlier change (the other player's mulligan) altered the cards a bot was dealt after shuffling.")
    return "\n".join(lines)


def load(path):
    with open(path) as f:
        return [json.loads(x) for x in f if x.strip()]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--bots", default=",".join(BOTS))
    ap.add_argument("--games", type=int, default=504, help="total games")
    ap.add_argument("--seed", type=int, default=12000)
    ap.add_argument("--decks", default="proven",
                    help="deck pool: proven (default, decks.PROVEN_DECKS), classic (the old decks.DECKS pool) or a,b,..")
    ap.add_argument("--no-reveal", action="store_true", help="hide the opponent's colours (the old behaviour)")
    ap.add_argument("--procs", type=int, default=os.cpu_count())
    ap.add_argument("--out", default="")
    ap.add_argument("--report-only", action="store_true")
    ap.add_argument("--compare", nargs=2, metavar=("SHOWN", "HIDDEN"))
    a = ap.parse_args()
    bots = [b.strip().lower() for b in a.bots.split(",") if b.strip()]
    if a.compare:
        on, off = load(a.compare[0]), load(a.compare[1])
        print(compare(on, off, bots))
        return
    pool = deck_pool(a.decks)
    if a.report_only:
        games = load(a.out)
    else:
        js = jobs(bots, a.games, a.seed, pool, not a.no_reveal)
        js.sort(key=lambda j: -("zach" in j[0]))   # slowest (search-bot) games first
        games = []
        f = open(a.out, "w") if a.out else None
        for i, r in enumerate(rust.imap(play, rust_job, rust_row, js, a.procs, lambda j: rust.usable(j[0], reveal=j[3]))):
            games.append(r)
            if f:
                f.write(json.dumps(r) + "\n")
                f.flush()
            if (i + 1) % 25 == 0:
                print(f"{i + 1}/{len(js)} games", file=sys.stderr, flush=True)
        if f:
            f.close()
    print(f"Deck pool ({len(pool)}): {', '.join(pool)}. Opponent colours shown before mulligan: "
          f"{'yes' if games and games[0]['reveal'] else 'no'}.\n")
    print(BL.report(games, bots))
    print(extra(games, bots))


if __name__ == "__main__":
    main()

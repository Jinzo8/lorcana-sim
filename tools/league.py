"""P13: test an AI change against a league of opponents, not one rival.

A change that only beats a copy of itself can hide a blind spot (self-play overfitting). This plays NEW against
every member of a league with the h2h_all.py paired format (every deck pairing, both seats, both play orders,
shared shuffles) and reports the score against each member and the league average (equal weight per member).

python tools/league.py NEW --games 120                       # default league
python tools/league.py '{"ai":"optimus","kw":{"tcg":true}}' --games 120
python tools/league.py NEW --league tools/my_league.json     # {"name": config, ...}

Default league: today's Optimus, the round 0 Optimus (results/loop/round0-config.json), Megatron, and Optimus
playing against fixed opponent styles (racer, control, holder) from lorcana/styles.py.
"""
import argparse
import json
import multiprocessing as mp
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
os.chdir(ROOT)

import h2h_all  # noqa: E402


def default_league():
    league = {"optimus": {"ai": "optimus"}, "megatron": {"ai": "megatron"}}
    r0 = os.path.join(ROOT, "results", "loop", "round0-config.json")
    if os.path.exists(r0):
        try:
            league["optimus-round0"] = json.load(open(r0))
        except ValueError:
            pass
    for st in ("racer", "control", "holder"):
        from lorcana.styles import STYLES
        league[f"style-{st}"] = {"ai": "optimus", "w": dict(STYLES[st]["w"])}
    return league


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("new")
    ap.add_argument("--league", help="JSON file {name: config}")
    ap.add_argument("--games", type=int, default=120, help="games per league member (multiple of 4)")
    ap.add_argument("--seed", type=int, default=881000)
    ap.add_argument("--decks", help="comma-separated deck pool")
    ap.add_argument("--out", help="write one JSON line per game here (with the member name)")
    args = ap.parse_args()
    league = json.load(open(args.league)) if args.league else default_league()
    rows = []
    for name, cfg in league.items():
        A = argparse.Namespace(new=args.new, old=json.dumps(cfg), seed=args.seed, decks=args.decks, only=None)
        h2h_all.A = A
        if args.decks:
            import itertools
            names = args.decks.split(",")
            h2h_all.PAIRS[:] = list(itertools.combinations(names, 2)) + [(n, n) for n in names]
        with mp.Pool(initializer=h2h_all._init, initargs=(A,)) as p:
            r = p.map(h2h_all.one, range(args.games), chunksize=2)
        m, paired, _, nb = h2h_all.summarize(r)
        rows.append((name, m, paired, len(r)))
        print(f"  vs {name:16s} {100 * m:5.1f}% +/- {100 * paired:4.1f} ({len(r)} games)", flush=True)
        if args.out:
            with open(args.out, "a") as f:
                for x in r:
                    f.write(json.dumps(dict(x, member=name)) + "\n")
    avg = sum(m for _, m, _, _ in rows) / len(rows)
    worst = min(rows, key=lambda x: x[1])
    print(f"league average {100 * avg:.1f}%; weakest result vs {worst[0]} ({100 * worst[1]:.1f}%)")
"""League: every AI version worth keeping, rated together from paired games (Bradley-Terry, Elo scale).

Measuring Optimus only against its previous self hides flaws the two share. The league keeps older
Optimus versions, Megatron versions and the greedy AI in one pool, plays paired games between them and
fits one rating per AI from all their games, so a new version must hold up against every style, not just
beat the last champion.

    python tools/league.py list
    python tools/league.py add NAME 'CONFIG'                      # h2h_all.py syntax: JSON or a nickname
    python tools/league.py play --games 40                        # 40 paired games for each pairing that needs them
    python tools/league.py play --games 40 --player NAME          # only pairings that include NAME (a new entry)
    python tools/league.py ratings                                # ratings with 95% bootstrap intervals

Games are played exactly as in h2h_all.py (duplicate format: blocks of 4 on one seed, both AIs play both
decks and both play orders, across every deck pairing). Each pairing of AIs gets its own base seed and
each block its own offset, so no two matches replay the same deals. Results go to results/league/games.jsonl (one line per game, both names), players
to results/league/players.json.

Rating: Bradley-Terry fitted by minorization-maximization on game scores (draws count half), shown on the
Elo scale (+100 = wins about 64% against the other), anchored so greedy = 0 when it is in the pool. Intervals come from
resampling whole blocks (200 bootstrap fits). A pairing with no games between two AIs is still rated
through common opponents.
"""
import argparse, hashlib, json, math, multiprocessing as mp, os, random, sys
from argparse import Namespace
from collections import defaultdict
from itertools import combinations

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
import h2h_all   # noqa: E402

DIR = os.path.join(ROOT, "results", "league")
PLAYERS = os.path.join(DIR, "players.json")
GAMES = os.path.join(DIR, "games.jsonl")

# the starting pool: current defaults, the sim-and-improve loop's round 0 Optimus, Megatron before the
# 2026-12-08 fixes, and the one-step greedy AI as the fixed anchor
SEED_PLAYERS = {
    "optimus": "optimus",
    "optimus-r00": '{"kw": {"endgame_turns": 0, "adaptive": 0}, "w": {"learned_blend": 0}}',
    "megatron": "megatron",
    "megatron-pre-fix": '{"ai": "megatron", "kw": {"ink_cap": null, "quest_lore": false, "hand_w": 0, "zero_quest": true}}',
    "greedy": "greedy",
}


def load_players():
    if os.path.exists(PLAYERS):
        with open(PLAYERS) as f:
            return json.load(f)
    return dict(SEED_PLAYERS)


def save_players(pl):
    os.makedirs(DIR, exist_ok=True)
    with open(PLAYERS, "w") as f:
        json.dump(pl, f, indent=1)


def load_games():
    if not os.path.exists(GAMES):
        return []
    with open(GAMES) as f:
        return [json.loads(x) for x in f if x.strip()]


def match_seed(a, b, k=0):
    """A base seed per pairing of AIs: stable across runs, different for every pairing."""
    h = hashlib.sha256(f"{min(a, b)}|{max(a, b)}|{k}".encode()).hexdigest()
    return 1_000_000 + int(h[:8], 16) % 900_000_000


def play_one(job):
    a, b, ca, cb, seed, i = job
    h2h_all.A = Namespace(new=ca, old=cb, seed=seed, decks=None, only=None)
    r = h2h_all.one(i)
    return {"a": a, "b": b, "score_a": r["score"], "seed": seed, "block": f"{seed}:{r['block']}",
            "a_deck": r["new_deck"], "pair": r["pair"], "turns": r["turns"]}


def play():
    pl = load_players()
    games = load_games()
    count = defaultdict(int)
    for g in games:
        count[frozenset((g["a"], g["b"]))] += 1
    names = sorted(pl)
    pairs = [(a, b) for a, b in combinations(names, 2)
             if not A.player or A.player in (a, b)]
    jobs = []
    for a, b in pairs:
        have = count[frozenset((a, b))]
        need = A.games - have if A.top_up else A.games
        need = max(0, need) // 4 * 4
        k0 = have // 4
        seed = match_seed(a, b, 0)
        # h2h_all.one(i): block i // 4 plays deck pairing (block mod pairings) on seed + block, so blocks
        # continue where earlier runs of this pairing stopped and walk through every deck pairing
        jobs += [(a, b, pl[a], pl[b], seed, i) for i in range(4 * k0, 4 * (k0 + need // 4))]
    if not jobs:
        print("nothing to play: every pairing has its games (use --games N to raise the target)")
        return
    print(f"playing {len(jobs)} games over {len(pairs)} pairings", flush=True)
    os.makedirs(DIR, exist_ok=True)
    with mp.Pool(A.procs or None) as pool, open(GAMES, "a") as out:
        for n, r in enumerate(pool.imap_unordered(play_one, jobs, chunksize=1), 1):
            out.write(json.dumps(r) + "\n")
            out.flush()
            if n % 40 == 0:
                print(f"  ...{n}/{len(jobs)}", flush=True)
    ratings()


def fit_bt(games, names, iters=200):
    """Bradley-Terry strengths by minorization-maximization (Hunter 2004). Draws count half a win each."""
    wins = defaultdict(float)
    n = defaultdict(float)
    for a, b, s in games:
        wins[a] += s
        wins[b] += 1 - s
        n[frozenset((a, b))] += 1
    p = {x: 1.0 for x in names}
    for _ in range(iters):
        new = {}
        for i in names:
            den = 0.0
            for j in names:
                if j != i:
                    nij = n.get(frozenset((i, j)), 0)
                    if nij:
                        den += nij / (p[i] + p[j])
            # a tiny prior (half a win and half a loss against an average player) keeps 0% and 100% finite
            new[i] = (wins[i] + 0.5) / (den + 1.0 / (p[i] + 1.0))
        g = math.exp(sum(math.log(v) for v in new.values()) / len(new))
        p = {k: v / g for k, v in new.items()}
    return p


def elo(p, names):
    r = {x: 400 * math.log10(p[x]) for x in names}
    base = r.get("greedy", 0.0) if "greedy" in r else 0.0
    return {x: v - base for x, v in r.items()}


def ratings():
    games = load_games()
    if not games:
        print("no league games yet: python tools/league.py play")
        return
    names = sorted({g["a"] for g in games} | {g["b"] for g in games})
    flat = [(g["a"], g["b"], g["score_a"]) for g in games]
    point = elo(fit_bt(flat, names), names)
    blocks = defaultdict(list)
    for g in games:
        blocks[(g["a"], g["b"], g["block"])].append((g["a"], g["b"], g["score_a"]))
    keys = list(blocks)
    rng = random.Random(1)
    boots = defaultdict(list)
    for _ in range(A.boot):
        sample = [x for k in (rng.choice(keys) for _ in keys) for x in blocks[k]]
        r = elo(fit_bt(sample, names, iters=100), names)
        for x in names:
            boots[x].append(r[x])
    played = defaultdict(int)
    for g in games:
        played[g["a"]] += 1
        played[g["b"]] += 1
    print(f"League ratings (Elo scale, greedy = 0), {len(games)} games:")
    for x in sorted(names, key=lambda x: -point[x]):
        bs = sorted(boots[x])
        lo, hi = bs[int(0.025 * len(bs))], bs[int(0.975 * len(bs)) - 1]
        print(f"  {x:22s} {point[x]:7.0f}  [{lo:6.0f}, {hi:6.0f}]  {played[x]} games")
    # head-to-head table: score of the row AI against the column AI
    pair = defaultdict(list)
    for a, b, s in flat:
        pair[(a, b)].append(s)
        pair[(b, a)].append(1 - s)
    order = sorted(names, key=lambda x: -point[x])
    print("\nRow AI's score against column AI (games):")
    print(" " * 22 + "".join(f"{x[:12]:>14s}" for x in order))
    for a in order:
        cells = []
        for b in order:
            v = pair.get((a, b))
            cells.append(f"{'':>14s}" if a == b or not v else f"{100*sum(v)/len(v):8.1f}% ({len(v):3d})")
        print(f"{a:22s}" + "".join(f"{c:>14s}" for c in cells))


def main():
    global A
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("list")
    ad = sub.add_parser("add")
    ad.add_argument("name"); ad.add_argument("config")
    pp = sub.add_parser("play")
    pp.add_argument("--games", type=int, default=40, help="paired games per pairing (multiple of 4)")
    pp.add_argument("--player", help="only pairings that include this AI")
    pp.add_argument("--more", dest="top_up", action="store_false",
                    help="play --games more per pairing instead of topping up to --games")
    pp.add_argument("--procs", type=int, default=0)
    pp.add_argument("--boot", type=int, default=200)
    rt = sub.add_parser("ratings")
    rt.add_argument("--boot", type=int, default=200)
    A = ap.parse_args()
    if A.cmd == "list":
        for k, v in load_players().items():
            print(f"{k:22s} {v}")
    elif A.cmd == "add":
        h2h_all.config(A.config)   # fail early on a bad config
        pl = load_players()
        pl[A.name] = A.config
        save_players(pl)
        print(f"added {A.name}")
    elif A.cmd == "play":
        if not os.path.exists(PLAYERS):
            save_players(load_players())
        play()
    else:
        ratings()


if __name__ == "__main__":
    main()

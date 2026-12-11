"""Paired sim test of a bot setting: arm A hero vs arm B hero on the same deals, against the same opponent.

    python tools/hand_ink_paired.py --a mooo --b "mooo+cfg:hand_ink=16" --opp mooo --seeds 10 [--decks proven]
        [--heroes circle-of-life-worlds,...] [--seed0 91000,200000] --out /tmp/paired

Every hero deck x every opponent deck x both seats x --seeds deals, through rust `games` (one process per arm).
Prints B - A in win-rate points with a paired standard error, overall and per hero deck, and control vs aggro.
"""
import argparse
import json
import math
import os
import subprocess
import zlib
from collections import defaultdict

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PROVEN = ["amber-steel-worlds", "circle-of-life-worlds", "detectives-worlds", "princess-aggro-worlds",
          "emerald-amethyst-red", "amethyst-steel-ccq", "amethyst-ruby-glasgow", "emerald-steel-mexico",
          "amber-amethyst-glasgow"]
AGGRO = {"amber-steel-worlds", "princess-aggro-worlds", "emerald-steel-mexico"}
CONTROL = {"circle-of-life-worlds", "amethyst-steel-ccq", "amethyst-ruby-glasgow"}


def run(bin_, hero, opp, jobs, threads):
    lines = []
    for j in jobs:
        bots = [hero, opp] if j["seat"] == 0 else [opp, hero]
        lines.append(json.dumps({"id": j["id"], "bots": bots, "pol_seeds": [j["seed"], j["seed"] + 1],
                                 "decks": j["decks"], "seed": j["seed"], "first": j["first"]}))
    out = subprocess.run([bin_, "--threads", str(threads)], input="\n".join(lines) + "\n", capture_output=True,
                         text=True, check=True).stdout
    return {r["id"]: r for r in map(json.loads, out.splitlines())}


def one_set(a, heroes, opps, seed0):
    """[(job, arm A result, arm B result)] for one set of deals (one --seed0)."""
    jobs = []
    for h in heroes:
        for o in opps:
            for s in range(a.seeds):
                for seat in (0, 1):
                    seed = seed0 + len(jobs)
                    jobs.append({"id": len(jobs), "hero": h, "opp": o, "seat": seat, "seed": seed, "first": s % 2,
                                 "decks": [h, o] if seat == 0 else [o, h]})
    def arm(bot):
        """Results of one arm, kept in --out by bot name so a shared arm A is played once."""
        key = f"{bot}|{a.opp}|{a.seeds}|{seed0}|{','.join(heroes)}|{','.join(opps)}"
        path = os.path.join(a.out, "arm-" + format(zlib.crc32(key.encode()), "08x") + ".json") if a.out else ""
        if path and os.path.exists(path):
            return {int(k): v for k, v in json.load(open(path))["games"].items()}
        r = run(a.bin, bot, a.opp, jobs, a.threads)
        if path:
            os.makedirs(a.out, exist_ok=True)
            json.dump({"key": key, "games": {k: {"winner": v["winner"]} for k, v in r.items()}}, open(path, "w"))
        return r

    ra = arm(a.a)
    rb = arm(a.b)
    win = lambda r, j: 1.0 if r["winner"] == j["seat"] else (0.5 if r["winner"] is None else 0.0)
    rows = []
    for j in jobs:
        if j["id"] in ra and j["id"] in rb:
            rows.append((j, win(ra[j["id"]], j), win(rb[j["id"]], j)))

    return rows


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--a", required=True)
    ap.add_argument("--b", required=True)
    ap.add_argument("--opp", default="mooo")
    ap.add_argument("--seeds", type=int, default=10)
    ap.add_argument("--seed0", default="91000", help="first game seed; a comma list pools several sets of deals")
    ap.add_argument("--heroes", default="")
    ap.add_argument("--opps", default="")
    ap.add_argument("--bin", default="/tmp/tgt/release/games")
    ap.add_argument("--threads", type=int, default=4)
    ap.add_argument("--out", default="")
    a = ap.parse_args()
    heroes = a.heroes.split(",") if a.heroes else PROVEN
    opps = a.opps.split(",") if a.opps else PROVEN
    rows = []
    for seed0 in [int(x) for x in str(a.seed0).split(",")]:
        rows += one_set(a, heroes, opps, seed0)

    def show(label, sel):
        d = [y - x for _, x, y in sel]
        if len(d) < 2:
            return
        m = sum(d) / len(d)
        se = math.sqrt(sum((t - m) ** 2 for t in d) / (len(d) - 1) / len(d))
        wa = sum(x for _, x, _ in sel) / len(sel)
        wb = sum(y for _, _, y in sel) / len(sel)
        print(f"{label:34s} B-A {100 * m:+5.1f} ± {100 * se:4.1f}  (A {100 * wa:5.1f}%  B {100 * wb:5.1f}%, n={len(d)})")

    print(f"A = {a.a}   B = {a.b}   opponent {a.opp}")
    show("all", rows)
    show("control hero vs aggro", [r for r in rows if r[0]["hero"] in CONTROL and r[0]["opp"] in AGGRO])
    by = defaultdict(list)
    for r in rows:
        by[r[0]["hero"]].append(r)
    for h in heroes:
        show("  " + h, by[h])


if __name__ == "__main__":
    main()

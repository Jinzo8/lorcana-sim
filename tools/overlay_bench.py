"""The overlay's move choice against the best bot on the rating ladder, in one command.

The overlay (rust/src/overlay/bench.rs: what rust/src/bin/advise.rs suggests: MOOO + search with ink search and the
information-first turn order) plays whole games against an opponent on the same fixed deals as the earlier test in
results/advisor-rust (tools/bot_league.py's duplicate format: the 8-deck pool's pairings and mirrors, each side in
both seats and going first and second once per deal). The plain search bot plays the same deals too, so the two are
compared game for game.

    python tools/overlay_bench.py                       # vs the ladder's #1 (results/ladder/LADDER.md), 96 games
    python tools/overlay_bench.py --opp cody --opp mooo-v4 --games 288
    python tools/overlay_bench.py --no-base             # skip the plain search bot

Builds rust/src/bin/overlay_bench.rs (release) first. Writes results/overlay-bench/<tag>/ (jobs, results, table.md
table) and prints the table.
"""
import argparse
import datetime
import json
import math
import os
import re
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tools"))
os.chdir(ROOT)
import bot_league as BL  # noqa: E402

TARGET = os.environ.get("CARGO_TARGET_DIR", os.path.join(ROOT, "rust", "target"))


def ladder_top(n=1):
    """The top n ladder entries as (label, bot, rating), from results/ladder/LADDER.md."""
    rows = []
    for line in open(os.path.join(ROOT, "results", "ladder", "LADDER.md")):
        m = re.match(r"\| (\d+) \| \*\*(.+?)\*\* \| (\d+) \|.*\| `([^`]+)` \|", line)
        if m:
            rows.append((m.group(2), m.group(4), int(m.group(3))))
    return rows[:n]


def build():
    env = dict(os.environ, CARGO_PROFILE_RELEASE_LTO="off", CARGO_PROFILE_RELEASE_CODEGEN_UNITS="16")
    subprocess.run(["cargo", "build", "--release", "--target-dir", TARGET, "--bin", "overlay_bench"],
                   cwd=os.path.join(ROOT, "rust"), env=env, check=True)
    return os.path.join(TARGET, "release", "overlay_bench")


def make_jobs(me, opp, games, seed):
    out = []
    for i, j in enumerate(BL.jobs([me, opp], games, seed, [])):
        d = BL.rust_job(j)
        d["id"] = i
        d["meta"] = {"k": j[3], "block": j[2], "decks": list(j[4])}
        out.append(d)
    return out


def run(exe, jobs, threads, path):
    with open(path + ".jobs.jsonl", "w") as f:
        f.writelines(json.dumps(j) + "\n" for j in jobs)
    res = subprocess.run([exe, "--threads", str(threads)], input="".join(json.dumps(j) + "\n" for j in jobs),
                         capture_output=True, text=True, check=True).stdout
    rows = sorted((json.loads(l) for l in res.splitlines() if l.strip()), key=lambda r: r["id"])
    bad = [r for r in rows if "error" in r]
    if bad:
        raise SystemExit(f"{len(bad)} games failed, e.g. {bad[0]}")
    with open(path + ".jsonl", "w") as f:
        f.writelines(json.dumps(r) + "\n" for r in rows)
    return rows


def seat(job):
    """The seat of the side under test (bot_league: it sits in seat 0 on even k, seat 1 on odd k)."""
    return job["meta"]["k"] % 2


def wins(jobs, rows):
    """Per game: 1 if the side under test won, else 0 (in id order)."""
    by = {j["id"]: j for j in jobs}
    return [int(r["winner"] == seat(by[r["id"]])) for r in rows]


def rate(w):
    n = len(w)
    p = sum(w) / n
    return p, 1.96 * math.sqrt(p * (1 - p) / n)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--opp", action="append", help="opponent bot (roster name); default: the ladder's #1")
    ap.add_argument("--bot", default=os.environ.get("LORCANA_ADVISE_BOT", "mooo+turnplan+search:sims=100,lines=true,info_first=0.01,punish=1"),
                    help="the overlay's search bot (as LORCANA_ADVISE_BOT)")
    ap.add_argument("--games", type=int, default=96, help="games per opponent (4 per deal; 96 = the earlier test)")
    ap.add_argument("--seed", type=int, default=9100)
    ap.add_argument("--threads", type=int, default=os.cpu_count() or 4)
    ap.add_argument("--no-base", action="store_true", help="don't also play the plain search bot on the same deals")
    ap.add_argument("--tag", default=datetime.date.today().isoformat())
    a = ap.parse_args()

    top = ladder_top(1)
    opps = a.opp or [top[0][1]]
    exe = build()
    out_dir = os.path.join(ROOT, "results", "overlay-bench", a.tag)
    os.makedirs(out_dir, exist_ok=True)
    me = f"overlay:{a.bot}"
    lines = [f"Overlay = `{me}` (rust/src/overlay/bench.rs). {a.games} games per opponent, seed {a.seed}, "
             f"bot_league duplicate deals. Ladder #1 when run: {top[0][0]} (`{top[0][1]}`, {top[0][2]}).", "",
             "| Opponent | Overlay win rate (95%) | Going first | Going second | Plain search bot | Overlay - plain (paired) |",
             "| --- | --- | --- | --- | --- | --- |"]
    summary = {}
    for opp in opps:
        name = re.sub(r"[^a-z0-9.+-]+", "_", opp.lower())
        jobs = make_jobs(me, opp, a.games, a.seed)
        rows = run(exe, jobs, a.threads, os.path.join(out_dir, f"overlay-vs-{name}"))
        w = wins(jobs, rows)
        firsts = [int(j["first"] == seat(j)) for j in jobs]
        p, e = rate(w)
        f1 = sum(x for x, f in zip(w, firsts) if f), sum(firsts)
        calls = sum(r["overlay"]["calls"] for r in rows)
        reo = sum(r["overlay"]["reordered"] for r in rows)
        base_txt = diff_txt = ""
        s = {"games": len(w), "wins": sum(w), "rate": p, "first": f1, "calls": calls, "reordered": reo}
        if not a.no_base:
            bj = make_jobs(a.bot, opp, a.games, a.seed)
            brows = run(exe, bj, a.threads, os.path.join(out_dir, f"{name_of(a.bot)}-vs-{name}"))
            bw = wins(bj, brows)
            bp, be = rate(bw)
            d = [x - y for x, y in zip(w, bw)]
            md = sum(d) / len(d)
            sd = math.sqrt(sum((x - md) ** 2 for x in d) / max(1, len(d) - 1)) / math.sqrt(len(d))
            base_txt = f"{bp * 100:.1f}% ± {be * 100:.1f}"
            diff_txt = f"{md * 100:+.1f} ± {1.96 * sd * 100:.1f}"
            s.update({"base_wins": sum(bw), "base_rate": bp, "paired_diff": md, "paired_ci": 1.96 * sd})
        lines.append(f"| {opp} | **{p * 100:.1f}% ± {e * 100:.1f}** | {f1[0]}/{f1[1]} | "
                     f"{sum(w) - f1[0]}/{len(w) - f1[1]} | {base_txt} | {diff_txt} |")
        summary[opp] = s
        print(lines[-1], flush=True)
    lines += ["", "Info-first changed the overlay's move in "
              + ", ".join(f"{s['reordered']} of {s['calls']} decisions vs {o}" for o, s in summary.items()) + "."]
    open(os.path.join(out_dir, "table.md"), "w").write("\n".join(lines) + "\n")
    json.dump(summary, open(os.path.join(out_dir, "summary.json"), "w"), indent=1)
    print("\n".join(lines))


def name_of(bot):
    return re.sub(r"[^a-z0-9.+-]+", "_", bot.lower())


if __name__ == "__main__":
    main()

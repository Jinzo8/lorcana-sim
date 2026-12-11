"""Summarise the sim check in a tools/human_games.py output folder, and compare two runs move by move.

    python tools/replay_summary.py data/human                   # one run
    python tools/replay_summary.py /tmp/before /tmp/after       # before / after a change, same replays

Counts: ok / diverged / illegal / unknown card / unmatched per move kind, how many "ok" moves only matched with an
answer the AI wouldn't have picked ("other choice"); first-try % counts only moves the AI's own answers matched; and, for two runs, how many moves changed status each way.
"""
import collections
import json
import os
import sys


def load(folder):
    out = {}
    with open(os.path.join(folder, "decisions.jsonl")) as f:
        for line in f:
            d = json.loads(line)
            st = d.get("sim_check")
            if st in (None, "skipped"):
                continue
            det = d.get("sim_detail") or ""
            out[(d["game_id"], d["i"])] = (d["action"].get("kind"), st, "(other choice)" in det)
    return out


def summary(rows):
    by = collections.defaultdict(collections.Counter)
    other = collections.Counter()
    for kind, st, oth in rows.values():
        by[kind][st] += 1
        by["ALL"][st] += 1
        if st == "ok" and oth:
            other[kind] += 1
            other["ALL"] += 1
    lines = ["| Move | Checked | ok | ok % | other choice | first-try % | diverged | illegal | unmatched |",
             "| --- | --- | --- | --- | --- | --- | --- | --- | --- |"]
    for kind in sorted(by, key=lambda k: (k != "ALL", -sum(by[k].values()))):
        c = by[kind]
        n = sum(c.values())
        lines.append(f"| {kind} | {n} | {c['ok']} | {100 * c['ok'] / n:.1f} | {other[kind]} | {100 * (c['ok'] - other[kind]) / n:.1f} | {c['diverged']} | "
                     f"{c['illegal']} | {c['unmatched'] + c['unknown card']} |")
    return "\n".join(lines)


def main():
    a = load(sys.argv[1])
    print(f"## {sys.argv[1]}\n\n{summary(a)}\n")
    if len(sys.argv) > 2:
        b = load(sys.argv[2])
        print(f"## {sys.argv[2]}\n\n{summary(b)}\n")
        moves = collections.Counter()
        for k in a.keys() & b.keys():
            sa = a[k][1] + ("*" if a[k][2] else "")
            sb = b[k][1] + ("*" if b[k][2] else "")
            if sa != sb:
                moves[(a[k][0], sa, sb)] += 1
        print("## Changed moves (ok* = matched only with another answer)\n")
        for (kind, sa, sb), n in moves.most_common(30):
            print(f"- {kind}: {sa} -> {sb}: {n}")


if __name__ == "__main__":
    main()

"""Per-card view of the replay sim check: which cards the engine gets wrong in real games.

    python tools/sim_check_by_card.py data/human-rs                 # folder with decisions.jsonl
    python tools/sim_check_by_card.py data/human-rs --out report.md --top 60

Reads decisions.jsonl written by `rust/target/release/replays <replays> --out <folder>` (or tools/human_games.py)
and counts, for each card named by a checked move, how often the sim reproduced what duels.ink showed. The card
that made the move (first named card) is counted as "actor"; other named cards (challenge defenders, targets)
as "involved". Each diverged move's difference text is reduced to a template (numbers blanked) so the most common
kinds of mismatch per card show up. Writes Markdown with card names only (no player names or game ids).
"""
import argparse
import collections
import json
import os
import re


def template(detail):
    return re.sub(r"\d+", "N", detail or "")[:160]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("folder")
    ap.add_argument("--out")
    ap.add_argument("--top", type=int, default=60)
    args = ap.parse_args()

    actor = collections.defaultdict(collections.Counter)
    involved = collections.defaultdict(collections.Counter)
    kinds = collections.defaultdict(collections.Counter)
    why = collections.defaultdict(collections.Counter)
    seat = collections.defaultdict(collections.Counter)   # card -> {focus_n, focus_bad, other_n, other_bad}
    total = collections.Counter()
    games = set()
    with open(os.path.join(args.folder, "decisions.jsonl")) as f:
        for line in f:
            d = json.loads(line)
            st = d.get("sim_check")
            if st in (None, "skipped"):
                continue
            a = d.get("action") or {}
            games.add(d.get("game_id"))
            kind = a.get("kind") or "?"
            names = [n for n in (a.get("names") or []) if n] or [str(c) for c in (a.get("cards") or []) if c]
            other = st == "ok" and "(other choice)" in (d.get("sim_detail") or "")
            key = "ok_other" if other else st
            total[key] += 1
            kinds[kind][key] += 1
            if names:
                actor[names[0]][key] += 1
                who = "focus" if d.get("focus") else "other"
                seat[names[0]][who + "_n"] += 1
                if st in ("diverged", "illegal"):
                    seat[names[0]][who + "_bad"] += 1
                if st in ("diverged", "illegal"):
                    why[names[0]][f"{st}: {template(d.get('sim_detail'))}"] += 1
                for n in set(names[1:]):
                    involved[n][key] += 1

    def row(c):
        bad = c["diverged"] + c["illegal"]
        n = sum(c.values())
        return n, bad

    out = []
    n_all = sum(total.values())
    good = total["ok"] + total["ok_other"]
    out.append(f"# Replay sim check by card\n\n{len(games)} games, {n_all} checked moves: "
               f"{good} ok ({100 * good / max(1, n_all):.1f}%, {total['ok_other']} of them only with an answer the "
               f"AI wouldn't pick), {total['diverged']} diverged, {total['illegal']} illegal, "
               f"{total['unmatched'] + total['unknown card']} unmatched/unknown.\n")
    out.append("## By move kind\n\n| Move | Checked | ok % | diverged | illegal |\n| --- | --- | --- | --- | --- |")
    for k, c in sorted(kinds.items(), key=lambda kv: -sum(kv[1].values())):
        n = sum(c.values())
        out.append(f"| {k} | {n} | {100 * (c['ok'] + c['ok_other']) / n:.1f} | {c['diverged']} | {c['illegal']} |")
    out.append("\n## Cards whose own moves go wrong most often (actor)\n\n"
               "| Card | Moves | Wrong | Wrong % | Wrong % own seat (hand known) | Wrong % other seat (hand hidden) | Most common difference |\n| --- | --- | --- | --- | --- | --- | --- |")
    ranked = sorted(actor.items(), key=lambda kv: -row(kv[1])[1])
    for name, c in ranked[:args.top]:
        n, bad = row(c)
        if not bad:
            break
        top = why[name].most_common(1)[0][0] if why[name] else ""
        sc = seat[name]
        fo = f"{100 * sc['focus_bad'] / sc['focus_n']:.0f} ({sc['focus_n']})" if sc["focus_n"] else "-"
        ot = f"{100 * sc['other_bad'] / sc['other_n']:.0f} ({sc['other_n']})" if sc["other_n"] else "-"
        out.append(f"| {name} | {n} | {bad} | {100 * bad / n:.0f} | {fo} | {ot} | {top.replace('|', '/')} |")
    out.append("\n## Cards most often involved in a wrong move as target/defender\n\n"
               "| Card | Moves | Wrong | Wrong % |\n| --- | --- | --- | --- |")
    for name, c in sorted(involved.items(), key=lambda kv: -row(kv[1])[1])[:args.top // 2]:
        n, bad = row(c)
        if not bad:
            break
        out.append(f"| {name} | {n} | {bad} | {100 * bad / n:.0f} |")
    out.append("\n## Top differences for the 15 worst cards\n")
    for name, c in ranked[:15]:
        if not why[name]:
            continue
        out.append(f"**{name}**")
        for t, k in why[name].most_common(4):
            out.append(f"- {k}x {t}")
        out.append("")
    text = "\n".join(out) + "\n"
    if args.out:
        with open(args.out, "w", encoding="utf-8") as f:
            f.write(text)
    print(text)


if __name__ == "__main__":
    main()

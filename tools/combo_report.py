"""Summarise rust/target/release/combo_run output: win rate and how seat 0's The Leviathan plays went.

python tools/combo_report.py results/starscreen-er/starscreen-er-first-vs-mooo-princess-1000.jsonl [more.jsonl ...]

A Leviathan "wiped" when the opponent had fewer characters at seat 0's next decision. It "fizzled" when it entered
with fewer than 2 cards put into the discard that turn (its banish condition) while the opponent had characters.
"""
import json, math, sys
from collections import Counter


def report(path):
    rows = [json.loads(l) for l in open(path) if l.strip()]
    errs = [r for r in rows if "error" in r]
    rows = [r for r in rows if "error" not in r]
    n = len(rows)
    w = sum(r["winner"] == 0 for r in rows)
    p = w / n
    print(f"{path}\n  {n} games ({len(errs)} errors): seat 0 won {w} ({100 * p:.1f}% +/- {196 * math.sqrt(p * (1 - p) / n):.1f})")
    print(f"  avg turns {sum(r['turn'] for r in rows) / n:.1f}, avg final lore {sum(r['lore'][0] for r in rows) / n:.1f} vs {sum(r['lore'][1] for r in rows) / n:.1f}")
    levs = [(r, e) for r in rows for e in r["lev"]]
    games_with = sum(1 for r in rows if r["lev"])
    c = Counter()
    for r, e in levs:
        live = e["opp_chars"] > 0
        cond = e["discarded"] >= 2
        wiped = e.get("opp_after") is not None and e["opp_after"] < e["opp_chars"]
        c["total"] += 1
        c[e["via"]] += 1
        if not live:
            c["empty board"] += 1
        elif cond:
            c["condition met"] += 1
            c["wiped" if wiped else "condition met, nothing banished"] += 1
        else:
            c["fizzled (<2 in discard)"] += 1
            if e["via"] == "device" and e["discarded"] == 1 and (e["banished"] or "").startswith("Olaf"):
                c["fizzled: Olaf was the only discard"] += 1
        if e["via"] == "device" and (e["banished"] or "").startswith("The Leviathan"):
            c["device banished a Leviathan"] += 1
    print(f"  games with a Leviathan: {games_with} ({100 * games_with / n:.1f}%); Leviathans played: {c['total']} "
          f"(Device {c['device']}, hard cast {c['cast']})")
    for k in ("condition met", "wiped", "condition met, nothing banished", "fizzled (<2 in discard)",
              "fizzled: Olaf was the only discard", "empty board", "device banished a Leviathan"):
        print(f"    {k}: {c[k]} ({100 * c[k] / max(1, c['total']):.0f}%)")
    lw = [r for r in rows if any(e.get("opp_after") is not None and e["opp_after"] < e["opp_chars"] for e in r["lev"])]
    nl = [r for r in rows if not r["lev"]]
    if lw:
        print(f"  won {sum(r['winner'] == 0 for r in lw)}/{len(lw)} games with a Leviathan wipe; "
              f"{sum(r['winner'] == 0 for r in nl)}/{len(nl)} games with no Leviathan")
    return rows


if __name__ == "__main__":
    for f in sys.argv[1:]:
        report(f)

"""Compare two search_league --out files game by game (same seed, same deals; only the player's settings differ).

    rust/target/release/search_league --player mooo+search --games 144 --seed 7000 --out old.jsonl
    rust/target/release/search_league --player mooo+search:leaf=value_noctl --games 144 --seed 7000 --out new.jsonl
    python tools/value_paired.py --old old.jsonl [old2.jsonl ..] --new new.jsonl [new2.jsonl ..] [--json out.json]

Files pair up in order (old[i] with new[i]). Prints each arm's win rate and the paired difference new - old with a
95% interval (normal, from the per-game differences), overall, per opponent and per deck the player held.
"""
import argparse
import json
import math


def load(paths):
    out = {}
    for k, p in enumerate(paths):
        for l in open(p):
            g = json.loads(l)
            score = 0.5 if g["winner"] is None else float(g["winner"] == g["seat"])
            out[(k, g["opp"], g["game"])] = (g, score)
    return out


def stat(pairs):
    n = len(pairs)
    a = sum(x for x, _ in pairs) / n
    b = sum(y for _, y in pairs) / n
    d = [y - x for x, y in pairs]
    m = sum(d) / n
    sd = math.sqrt(sum((v - m) ** 2 for v in d) / max(1, n - 1))
    return {"games": n, "old": a, "new": b, "diff": m, "ci95": 1.96 * sd / math.sqrt(n),
            "to_win": sum(v > 0 for v in d), "to_loss": sum(v < 0 for v in d)}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--old", nargs="+", required=True)
    ap.add_argument("--new", nargs="+", required=True)
    ap.add_argument("--json")
    a = ap.parse_args()
    old, new = load(a.old), load(a.new)
    keys = sorted(set(old) & set(new))
    groups = {"all": []}
    for k in keys:
        g, x = old[k]
        y = new[k][1]
        assert g["decks"] == new[k][0]["decks"] and g["seat"] == new[k][0]["seat"], k
        groups["all"].append((x, y))
        groups.setdefault("vs " + g["opp"], []).append((x, y))
        groups.setdefault("playing " + g["deck"], []).append((x, y))
        other = g["decks"][1 - g["seat"]]
        groups.setdefault("against " + other, []).append((x, y))
    res = {name: stat(p) for name, p in groups.items()}
    print(f"{'':38s} games    old    new   new-old (95%)      flipped to win / loss")
    for name, r in res.items():
        print(f"{name:38s} {r['games']:5d}  {100 * r['old']:5.1f}  {100 * r['new']:5.1f}  "
              f"{100 * r['diff']:+5.1f} +- {100 * r['ci95']:4.1f}        {r['to_win']} / {r['to_loss']}")
    if a.json:
        json.dump(res, open(a.json, "w"), indent=1)


if __name__ == "__main__":
    main()

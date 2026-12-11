"""Cut tools/human_games.py's output down to the Emerald/Ruby games (er_study.is_er on the cards a seat showed).

    python tools/er_subset.py data/human data/human-er          # games.jsonl + decisions.jsonl of those games only

Only the Emerald/Ruby seat's decisions are kept, and games.jsonl gets "er_seats": [..].
"""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from er_study import is_er  # noqa: E402


def main():
    src, dst = sys.argv[1], sys.argv[2]
    os.makedirs(dst, exist_ok=True)
    keep = {}
    with open(os.path.join(dst, "games.jsonl"), "w") as out:
        for line in open(os.path.join(src, "games.jsonl")):
            r = json.loads(line)
            seats = [p for p in (0, 1) if is_er(r["players"][p].get("deck_seen") or [])]
            if seats:
                r["er_seats"] = seats
                keep[r["game_id"]] = seats
                out.write(json.dumps(r) + "\n")
    n = 0
    with open(os.path.join(dst, "decisions.jsonl"), "w") as out:
        for line in open(os.path.join(src, "decisions.jsonl")):
            d = json.loads(line) if '"game_id"' in line else None
            if d and d["game_id"] in keep and d.get("seat") in keep[d["game_id"]]:
                out.write(line if line.endswith("\n") else line + "\n")
                n += 1
    print(f"{len(keep)} games with an Emerald/Ruby seat, {n} decisions -> {dst}")


if __name__ == "__main__":
    main()

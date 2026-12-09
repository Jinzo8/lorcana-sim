"""Training positions for the learned win-chance model (lorcana/learned.py) from real games.

Reads tools/human_games.py output. At every turn end of a finished game (the position just before END_TURN),
the position is rebuilt in the sim and written from both sides, in the same format as tools/value_data.py:
{"f": features, "y": 1 if that player went on to win, "t": turn, "game": game id, "ai": "human"}.
As in value_data.py, the player about to move is the one whose turn starts next.

python tools/human_value_data.py --data data/human --queue S14 --out data/value/human-s14.jsonl
python tools/refit_learned.py data/value/human-s14.jsonl --out lorcana/learned_weights_human.json
"""
import argparse
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tools"))

from human_games import queue_ok  # noqa: E402

TO_MOVE = -3   # features(): [..., to_move, clock_gap, to_move_x_gap]


def position_rows(d, winner):
    """Both players' feature rows for one END_TURN decision, or [] if the position can't be rebuilt."""
    from advisor.state import build_game
    from lorcana.ai import GreedyPolicy
    from lorcana.engine import GameOver
    from lorcana.learned import features
    seat = d["seat"]
    try:
        g, _, _ = build_game(dict(d["state"], me=seat), [GreedyPolicy(1), GreedyPolicy(2)], seed=1)
        g.state_check()
    except GameOver:
        return []
    except Exception:
        return []
    out = []
    for p in (0, 1):
        f = features(g, p)
        to_move = 1.0 if p != seat else -1.0   # the turn is ending: the other player moves next
        f[TO_MOVE] = to_move
        f[TO_MOVE + 2] = to_move * f[TO_MOVE + 1]
        out.append({"f": [round(x, 3) for x in f], "y": int(winner == p), "t": d.get("turn"),
                    "game": d["game_id"], "ai": "human"})
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--data", default="data/human")
    ap.add_argument("--queue", default="S14")
    ap.add_argument("--out", required=True)
    args = ap.parse_args()
    winners = {}
    with open(os.path.join(args.data, "games.jsonl"), encoding="utf-8") as f:
        for line in f:
            g = json.loads(line)
            if queue_ok(g.get("queue"), args.queue) and g.get("winner") in (0, 1):
                winners[g["game_id"]] = g["winner"]
    os.makedirs(os.path.dirname(args.out) or ".", exist_ok=True)
    n = games = 0
    seen = set()
    with open(os.path.join(args.data, "decisions.jsonl"), encoding="utf-8") as f, open(args.out, "w") as out:
        for line in f:
            d = json.loads(line)
            gid = d["game_id"]
            if gid not in winners or d["action"]["kind"] != "end" or d.get("seat") not in (0, 1):
                continue
            s = d.get("state") or {}
            if s.get("phase") not in (None, "main") or s.get("prompt"):
                continue
            rows = position_rows(d, winners[gid])
            for r in rows:
                out.write(json.dumps(r) + "\n")
            n += len(rows)
            if gid not in seen:
                seen.add(gid)
                games += 1
                if games % 100 == 0:
                    print(f"  {games} games, {n} positions", file=sys.stderr)
    print(f"{n} positions from {games} games -> {args.out}")


if __name__ == "__main__":
    main()

"""P12: fit a human opponent model from real duels.ink games.

The overlay saves every game it sees to data/live-games/<game_id>.jsonl (docs/live-game-logs.md). This reads the
`snapshot` lines, follows the OPPONENT's turns (player 1 - me), and measures per turn:
- quests and challenges (characters of theirs that went from ready to exerted while staying in play; a
  challenge when one of our characters took damage or left play in the same turn)
- characters played (new character cards in their play zone)
- ink left unused at the end of the turn
Writes lorcana/data/human_style.json: the average profile (the same numbers lorcana/styles.py scores styles
by) and evaluation-weight overrides for the rollout opponent. With 5+ games, StyleModel adds a "human" style
to Optimus's opponent pool (LookaheadPolicy(styles="pool") or tcg=True).

python tools/human_model.py                       # reads data/live-games/
python tools/human_model.py --dir path/to/logs
"""
import argparse
import glob
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
OUT = os.path.join(ROOT, "lorcana", "data", "human_style.json")


def _play(ps):
    out = {}
    for i, x in enumerate(ps.get("play") or []):
        if isinstance(x, dict):
            key = x.get("ref") or f"{x.get('id')}#{i}"
            out[key] = x
        else:
            out[f"{x}#{i}"] = {"id": x}
    return out


def _ink_left(ps):
    ink = ps.get("inkwell")
    if isinstance(ink, list):
        return sum(1 for x in ink if isinstance(x, dict) and not x.get("exerted"))
    return int(ps.get("ink_ready", 0))


def turn_stats(start, end, opp, me):
    """Stats of one opponent turn from its first and last snapshot."""
    from lorcana.cards import CARDS, REPRINTS
    a, b = _play(start["players"][opp]), _play(end["players"][opp])
    quests = sum(1 for k, x in a.items() if k in b and not x.get("exerted") and b[k].get("exerted"))
    mine_a, mine_b = _play(start["players"][me]), _play(end["players"][me])
    hurt = sum(1 for k, x in mine_a.items() if k not in mine_b or mine_b[k].get("damage", 0) > x.get("damage", 0))
    challenges = min(quests, hurt)
    quests -= challenges
    chars = 0
    for k, x in b.items():
        if k in a:
            continue
        d = CARDS.get(REPRINTS.get(x.get("id"), x.get("id")))
        if d is not None and d.type == "character":
            chars += 1
    return quests, challenges, chars, _ink_left(end["players"][opp])


def game_turns(path):
    snaps = []
    for line in open(path, encoding="utf-8"):
        try:
            e = json.loads(line)
        except ValueError:
            continue
        if e.get("type") == "snapshot" and isinstance(e.get("state"), dict):
            snaps.append(e["state"])
    if not snaps:
        return []
    me = snaps[0].get("me", 0)
    opp = 1 - me
    out, cur = [], []
    for s in snaps + [None]:
        if s is not None and s.get("active") == opp and s.get("phase", "main") == "main":
            cur.append(s)
            continue
        if len(cur) >= 2:
            try:
                out.append(turn_stats(cur[0], cur[-1], opp, me))
            except (KeyError, IndexError, TypeError):
                pass
        cur = []
    return out


def fit(turns):
    q = sum(t[0] for t in turns)
    c = sum(t[1] for t in turns)
    n = max(1, len(turns))
    profile = {"quest_share": round((q + 1) / (q + c + 2), 3),
               "ink_left": round(sum(t[3] for t in turns) / n, 3),
               "chars": round(sum(t[2] for t in turns) / n, 3)}
    # weights for the rollout opponent: between "control" (quest share 0.5) and "racer" (0.9)
    x = max(0.0, min(1.0, (profile["quest_share"] - 0.5) / 0.4))
    w = {"opp_mult": round(1.6 - 1.0 * x, 3), "race": round(6.0 + 3.0 * x, 3),
         "hand": round(0.8 + 0.4 * max(0.0, profile["ink_left"] - 1.0), 3)}
    return profile, w


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dir", default=os.environ.get("LORCANA_LOG_DIR", os.path.join(ROOT, "data", "live-games")))
    ap.add_argument("--out", default=OUT)
    args = ap.parse_args()
    files = sorted(glob.glob(os.path.join(args.dir, "*.jsonl")))
    turns, games = [], 0
    for f in files:
        t = game_turns(f)
        if t:
            games += 1
            turns += t
    if not turns:
        print(f"no opponent turns found in {args.dir} ({len(files)} files)")
        return
    profile, w = fit(turns)
    json.dump({"_note": "tools/human_model.py: duels.ink opponents' play profile (P12), read by lorcana/styles.py",
               "games": games, "turns": len(turns), "profile": profile, "w": w}, open(args.out, "w"), indent=1)
    print(f"{games} games, {len(turns)} opponent turns -> {args.out}")
    print(" profile", profile, "\n weights", w)


if __name__ == "__main__":
    main()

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
python tools/human_model.py --decisions data/human --queue S14   # exact moves of every player, from
                                                                  # tools/human_games.py (replays + live logs)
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
    """Stats of one turn of player `opp` (me = the other player), from the last snapshot before the turn
    (start) and the last one during it (end). Works with a single snapshot inside the turn: the overlay logs
    only when the page updates, and background tabs update rarely.
    - actions: opp's characters exerted at the end of the turn (they ready at the start of their turn, so an
      exerted one quested, challenged, sang or used an exert ability), minus singers of songs played
    - challenges: our characters that took damage or left play during the turn (capped by actions)
    - quests: the rest of the exerted characters, cross-checked with the lore gained (at least 1 quest per
      lore gained, divided by the board's best lore value)
    """
    from lorcana.cards import CARDS, REPRINTS
    d = lambda x: CARDS.get(REPRINTS.get(x.get("id"), x.get("id")))
    b = _play(end["players"][opp])
    a = _play(start["players"][opp])
    exerted = [x for x in b.values() if x.get("exerted") and (d(x) is None or d(x).type == "character")]
    mine_a, mine_b = _play(start["players"][me]), _play(end["players"][me])
    hurt = sum(1 for k, x in mine_a.items() if k not in mine_b or mine_b[k].get("damage", 0) > x.get("damage", 0))
    challenges = min(len(exerted), hurt)
    lore_gain = max(0, end["players"][opp].get("lore", 0) - start["players"][opp].get("lore", 0))
    best = max([d(x).lore for x in exerted if d(x) is not None] + [1])
    quests = max(len(exerted) - challenges, -(-lore_gain // best) if lore_gain else 0)
    quests = min(quests, max(0, len(b) - challenges))
    chars = 0
    for k, x in b.items():
        if k in a:
            continue
        if d(x) is not None and d(x).type == "character":
            chars += 1
    return quests, challenges, chars, _ink_left(end["players"][opp])


def _states(path):
    """(header, snapshots in the advisor format) of one log file. Raw duels.ink snapshots are mapped here
    when the server didn't (advisor/duels.py)."""
    head, snaps = {}, []
    for line in open(path, encoding="utf-8"):
        try:
            e = json.loads(line)
        except ValueError:
            continue
        if e.get("type") == "start":
            head = e
        if e.get("type") != "snapshot":
            continue
        st = e.get("state")
        if not isinstance(st, dict) and isinstance(e.get("duels"), dict):
            try:
                from advisor.duels import to_state
                st = to_state(e["duels"])
            except Exception:
                st = None
        if isinstance(st, dict) and len(st.get("players") or []) == 2:
            snaps.append(st)
    return head, snaps


def game_turns(path):
    """Per-turn stats of the human players in one game: the opponent's turns, or both players' turns when
    the game was logged in spectator mode (the overlay's "Spectating" setting)."""
    head, snaps = _states(path)
    if not snaps:
        return []
    me = snaps[0].get("me", 0)
    spectate = bool(head.get("spectate") or (head.get("settings") or {}).get("spectate"))
    who = (0, 1) if spectate else (1 - me,)
    out = []
    for subj in who:
        other = 1 - subj
        i = 0
        while i < len(snaps):
            s = snaps[i]
            if s.get("active") != subj or s.get("phase", "main") != "main":
                i += 1
                continue
            j = i
            while j + 1 < len(snaps) and snaps[j + 1].get("active") == subj and snaps[j + 1].get("turn") == s.get("turn"):
                j += 1
            start = snaps[i - 1] if i > 0 else snaps[i]
            try:
                out.append(turn_stats(start, snaps[j], subj, other))
            except (KeyError, IndexError, TypeError, AttributeError):
                pass
            i = j + 1
    return out


def decision_turns(folder, queue=""):
    """Per-turn stats of every player in tools/human_games.py's output (decisions.jsonl + games.jsonl). These are
    exact logged moves of both players, so nothing is guessed from board changes: quests and challenges are
    counted as made, characters played by card type, and unused ink read off the position when the turn ended."""
    from lorcana.cards import CARDS, REPRINTS
    sys.path.insert(0, os.path.join(ROOT, "tools"))
    from human_games import queue_ok
    keep = set()
    with open(os.path.join(folder, "games.jsonl"), encoding="utf-8") as f:
        for line in f:
            g = json.loads(line)
            if queue_ok(g.get("queue"), queue):
                keep.add(g["game_id"])
    turns, cur = {}, None
    is_char = lambda cid: (lambda d: d is not None and d.type == "character")(CARDS.get(REPRINTS.get(cid, cid)))
    with open(os.path.join(folder, "decisions.jsonl"), encoding="utf-8") as f:
        for line in f:
            d = json.loads(line)
            if d["game_id"] not in keep or d.get("seat") not in (0, 1) or d.get("turn") is None:
                continue
            key = (d["game_id"], d["turn"], d["seat"])
            t = turns.setdefault(key, [0, 0, 0, None])
            a = d["action"]
            k = a["kind"]
            if k == "quest":
                t[0] += 1
            elif k == "challenge":
                t[1] += 1
            elif k in ("play", "shift") and a.get("cards") and a["cards"][0] and is_char(a["cards"][0]):
                t[2] += 1
            elif k == "end":
                try:
                    t[3] = _ink_left(d["state"]["players"][d["seat"]])
                except (KeyError, IndexError, TypeError):
                    pass
    # only whole turns (ended with END_TURN), so a conceded or cut-off turn doesn't count as holding everything
    games = {k[0] for k, t in turns.items() if t[3] is not None}
    return [tuple(t) for t in turns.values() if t[3] is not None], len(games)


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
    ap.add_argument("--decisions", default=None,
                    help="folder with tools/human_games.py output (games.jsonl + decisions.jsonl) instead of --dir")
    ap.add_argument("--queue", default="", help="with --decisions: only games whose format starts with this, e.g. S14")
    ap.add_argument("--out", default=OUT)
    args = ap.parse_args()
    if args.decisions:
        turns, games = decision_turns(args.decisions, args.queue)
        source = f"{args.decisions}" + (f" ({args.queue} games)" if args.queue else "")
    else:
        files = sorted(glob.glob(os.path.join(args.dir, "*.jsonl")))
        turns, games = [], 0
        for f in files:
            t = game_turns(f)
            if t:
                games += 1
                turns += t
        source = args.dir
    if not turns:
        print(f"no player turns found in {source}")
        return
    profile, w = fit(turns)
    json.dump({"_note": "tools/human_model.py: duels.ink opponents' play profile (P12), read by lorcana/styles.py",
               "source": source, "games": games, "turns": len(turns), "profile": profile, "w": w},
              open(args.out, "w"), indent=1)
    print(f"{games} games, {len(turns)} player turns -> {args.out}")
    print(" profile", profile, "\n weights", w)


if __name__ == "__main__":
    main()

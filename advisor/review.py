"""Review a duels.ink replay against the sim AI: what it would have done vs what was played.

    python -m advisor.review game.replay.gz [--out review.md] [--samples 6]

For each of our turns it shows the AI's plan from the start of the turn next to the moves actually
made, and at every decision point whether the AI's pick matches the move made there.
"""
import argparse
import re

from .advise import advise
from .duels import load_replay, replay_steps, to_state

KIND = {"ADD_TO_INK": "ink", "PLAY_CARD": "play", "QUEST": "quest", "CHALLENGE": "challenge",
        "END_TURN": "end", "MULLIGAN": "mulligan", "SING": "sing", "SHIFT": "shift", "BOOST": "boost"}
SKIP = ("FREE_UNDO", "RESPOND_TO_PROMPT", "GAME_FINISH", "CONCEDE", "UNDO")


def _fill(msg, refs):
    return re.sub(r"\{card:(\d+)\}", lambda m: refs[int(m.group(1))]["name"] if int(m.group(1)) < len(refs) else "?", msg)


def actual_move(frame, logs):
    """(kind, card names, text) for the move a frame records."""
    kind = KIND.get(frame["actionType"], frame["actionType"].lower())
    main = [l for l in logs if l.get("player") == frame["player"] and l["type"] in
            ("CARD_PLAYED", "CARD_INKED", "CARD_QUEST", "CARD_CHALLENGED", "CHALLENGE", "MULLIGAN", "TURN_END",
             "SONG_SUNG", "CARD_SUNG", "CARD_BOOSTED")]
    if main:
        l = main[0]
        names = [r["name"] for r in l.get("cardRefs") or []]
        text = _fill(l["message"], l.get("cardRefs") or [])
        text = re.sub(r"^You ", "", text)
        if "shifted" in l["message"]:
            kind = "shift"
        return kind, names, text[:1].upper() + text[1:]
    return kind, [], frame["actionType"].replace("_", " ").title()


def _same(act, kind, names):
    if act.get("kind") != kind:
        return False
    adv_names = [c["name"] for c in act.get("cards") or []]
    return not names or not adv_names or adv_names[0] == names[0]


def matches(advice, kind, names):
    """'yes' = the AI's pick now, 'later' = in the AI's plan for this turn (order differs), 'no'."""
    b = advice.get("best") or {}
    if b.get("kind") == "mulligan":
        return None
    if _same(b, kind, names):
        return "yes"
    if any(_same(a, kind, names) for a in advice.get("plan_actions") or []):
        return "later"
    return "no"


def review(path, samples=6):
    rep = load_replay(path)
    steps = [s for s in replay_steps(rep)]
    # drop moves that were taken back with a free undo
    undone = {int(f["actionType"].split(":")[1]) for f, *_ in steps if f["actionType"].startswith("FREE_UNDO:")}
    me_id = rep["baseSnapshot"].get("viewingAs") or rep.get("perspective")
    names = rep.get("playerNames") or {}
    turns, cur = [], None
    agree = total = 0
    for f, before, after, logs in steps:
        if f["player"] != me_id or f["seq"] in undone or f["actionType"].startswith(SKIP):
            continue
        st = to_state(before)
        adv = advise(st, ai={"samples": samples})
        kind, cards, text = actual_move(f, logs)
        if f["actionType"] == "MULLIGAN":
            turns.append({"title": "Mulligan", "plan": [adv["best"]["text"]], "moves": [(text, None, adv["best"]["text"])]})
            continue
        key = before.get("turnNumber")
        if cur is None or cur["key"] != key:
            nturn = sum(1 for t in turns if t["title"].startswith("Your turn")) + 1
            cur = {"key": key, "title": f"Your turn {nturn} (lore {st['players'][st['me']]['lore']}-"
                                         f"{st['players'][1 - st['me']]['lore']})",
                   "plan": adv.get("plan") or [adv["best"]["text"]], "race": (adv.get("race") or {}).get("text", ""),
                   "moves": []}
            turns.append(cur)
        m = matches(adv, kind, cards)
        if m is not None:
            total += 1
            agree += m != "no"
        cur["moves"].append((text, m, adv["best"]["text"]))
    return rep, names, turns, agree, total


def to_markdown(rep, names, turns, agree, total):
    me_id = rep.get("perspective")
    opp_id = 2 if me_id == 1 else 1
    lines = [f"# Replay review: {names.get(str(me_id), 'you')} vs {names.get(str(opp_id), 'opponent')}",
             "", f"Game `{rep.get('gameId')}`, {rep.get('turnCount')} turns, "
             f"{'won' if rep.get('winner') == me_id else 'lost'} ({rep.get('victoryReason')}).",
             f"The AI agreed with **{agree} of your {total} moves** (same move, or the same move at another point "
             "in its plan for that turn).", ""]
    for t in turns:
        lines.append(f"## {t['title']}")
        if t.get("race"):
            lines.append(f"_{t['race']}_")
        lines.append("")
        lines.append("AI plan at the start of the turn: " + " → ".join(t["plan"]))
        lines.append("")
        lines.append("| You did | AI would do here | Same? |")
        lines.append("| --- | --- | --- |")
        for text, m, adv in t["moves"]:
            mark = {None: "", "yes": "yes", "later": "yes, in a different order", "no": "**no**"}[m]
            lines.append(f"| {text} | {adv} | {mark} |")
        lines.append("")
    return "\n".join(lines)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("replay")
    ap.add_argument("--out")
    ap.add_argument("--samples", type=int, default=6)
    args = ap.parse_args()
    md = to_markdown(*review(args.replay, args.samples))
    if args.out:
        with open(args.out, "w", encoding="utf-8") as f:
            f.write(md + "\n")
    print(md)


if __name__ == "__main__":
    main()

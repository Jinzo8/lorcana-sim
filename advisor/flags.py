"""Read the moments flagged with the overlay's "This looks wrong" button.

    python -m advisor.flags                 # every flag as readable text
    python -m advisor.flags --rerun         # also ask the current AI again (did a fix change the advice?)
    python -m advisor.flags --file path.jsonl

Each flag holds the position (advisor state format, loadable with advisor.state.build_game), the advice
the overlay showed, including "What I'm thinking", and the player's note on what looked wrong.
"""
import argparse
import json
import time

from .server import FLAG_FILE


def load(path=FLAG_FILE):
    with open(path, encoding="utf-8") as f:
        return [json.loads(l) for l in f if l.strip()]


def describe(rec, rerun=False):
    st = rec.get("state") or {}
    adv = rec.get("advice") or {}
    me = st.get("me", 0)
    ps = st.get("players") or [{}, {}]
    lines = [f"## {time.strftime('%Y-%m-%d %H:%M', time.localtime(rec.get('t', 0)))}  game {rec.get('game_id')}",
             f"Note: {rec.get('note') or '(none)'}",
             f"Phase {st.get('phase')}, turn {st.get('turn')}, lore {ps[me].get('lore')}-{ps[1 - me].get('lore')}",
             f"Advice shown: {(adv.get('best') or {}).get('text')}"]
    for p in adv.get("plan") or []:
        lines.append(f"  plan: {p}")
    for c in (adv.get("mulligan_detail") or {}).get("cards") or []:
        lines.append(f"  {'keep' if c['keep'] else 'BACK'} {c['name']}: {c['reason']}")
    for t in adv.get("thinking") or []:
        lines.append(f"  thinking [{t['topic']}]: {t['text']}")
    if rerun and st:
        from .advise import advise
        now = advise(st)
        lines.append(f"Current AI says: {(now.get('best') or {}).get('text')}")
    return "\n".join(lines)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--file", default=FLAG_FILE)
    ap.add_argument("--rerun", action="store_true")
    a = ap.parse_args()
    for rec in load(a.file):
        print(describe(rec, a.rerun) + "\n")


if __name__ == "__main__":
    main()

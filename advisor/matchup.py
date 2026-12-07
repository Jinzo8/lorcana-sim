"""'Matchup tips': what the sims have already learned about this deck and matchup (docs/playbook.md and
the learned mulligan model), kept apart from the AI's live reasoning about the position.

matchup_tips(my_deck, opp_deck, phase, weights, g, me) -> list of {"topic", "text"}
"""
import os
import re

PLAYBOOK = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "docs", "playbook.md")
HEADINGS = {"porfiry": "## Porfiry (", "porfiry-v1": "## Porfiry v1", "amber-steel-worlds": "## Amber/Steel",
            "lilo-stitch-songs": "## Lilo & Stitch", "circle-of-life-worlds": "## Circle of Life"}
# how each deck is named in the playbook's matchup table (row label prefix, column label)
TABLE = {"porfiry": ("Porfiry", "Porfiry"), "porfiry-v1": ("Porfiry v1", "Porfiry v1"),
         "amber-steel-worlds": ("Amber/Steel", "Amber/Steel"), "lilo-stitch-songs": ("Lilo & Stitch", "Lilo & Stitch"),
         "circle-of-life-worlds": ("Circle of Life", "Circle of Life")}
# words that mark a sentence as being about a given opponent
MENTION = {"porfiry": ("Porfiry (", "Porfiry,", "Porfiry.", "beats Porfiry", "against Porfiry"),
           "porfiry-v1": ("Porfiry v1",), "amber-steel-worlds": ("Amber/Steel",),
           "lilo-stitch-songs": ("Lilo & Stitch",), "circle-of-life-worlds": ("Circle of Life",)}

def _clean(t):
    t = re.sub(r"\*\*|`", "", t).strip()
    return t[:1].upper() + t[1:]


def _read():
    try:
        return open(PLAYBOOK, encoding="utf-8").read()
    except OSError:
        return ""


def sections(deck, text=None):
    """{label: text} for the bold-labelled bullets of a deck's playbook section ('' for unlabelled)."""
    text = text if text is not None else _read()
    head = HEADINGS.get(deck)
    i = text.find(head) if head else -1
    if i < 0:
        return {}
    sec = text[i:].split("\n## ", 2)[0]
    bullets, cur = [], None
    for line in sec.splitlines()[1:]:
        if line.startswith("- "):
            bullets.append(line[2:].strip())
            cur = True
        elif cur and line.startswith("  ") and line.strip():
            bullets[-1] += " " + line.strip()
        else:
            cur = None
    out = {}
    for b in bullets:
        m = re.match(r"\*\*([^*]+?):?\*\*:?\s*(.*)", b)
        label, body = (m.group(1).rstrip(":"), m.group(2)) if m else ("", b)
        out.setdefault(label, _clean(body))
    return out


def win_rate(my_deck, opp_deck, text=None):
    """The playbook matchup table's win rate for my_deck against opp_deck, e.g. '41%', or None."""
    text = text if text is not None else _read()
    if my_deck not in TABLE or opp_deck not in TABLE:
        return None
    rows = [l for l in text.splitlines() if l.startswith("|")]
    if not rows:
        return None
    cols = [c.strip() for c in rows[0].strip("|").split("|")]
    try:
        j = cols.index(TABLE[opp_deck][1])
    except ValueError:
        return None
    want = TABLE[my_deck][0]
    for r in rows[2:]:
        cells = [c.strip() for c in r.strip("|").split("|")]
        label = cells[0]
        if label == want or (label.startswith(want + " ") and not label.startswith("Porfiry v1")):
            return cells[j] or None
    return None


def _sentences_about(text, opp_deck):
    keys = MENTION.get(opp_deck, ())
    sents = re.split(r"(?<=[.!?])\s+", text)
    return " ".join(s for s in sents if any(k in s for k in keys))


def dig_for(g, me, weights):
    """Library cards the learned opening-hand model rates highest for this deck (cost 4 or less)."""
    if not weights or g is None:
        return None
    from lorcana.cards import CARDS
    pl = g.players[me]
    have = {g.c(u).def_id for u in pl.hand + pl.play}
    lib = {g.c(u).def_id for u in pl.deck}
    good = sorted((w, c) for c, w in weights.items() if c in lib and c not in have and w > 0.01 and c in CARDS
                  and CARDS[c].cost <= 4)
    if not good:
        return None
    return {"topic": "Early cards to find", "text": "Rated highest by the learned opening-hand model: " + ", ".join(
        f"{CARDS[c].full_name} ({w:+.2f})" for w, c in reversed(good[-3:])) + "."}


def matchup_tips(my_deck, opp_deck=None, phase="main", weights=None, g=None, me=0):
    text = _read()
    opp = opp_deck if isinstance(opp_deck, str) else None
    mine = sections(my_deck, text)
    theirs = sections(opp, text) if opp else {}
    tips = []
    if opp:
        wr = win_rate(my_deck, opp, text)
        if wr:
            tips.append({"topic": "Sim matchup", "text": f"{my_deck} won {wr} vs {opp} in the sims (34 games, about "
                                                          f"±17 points)."})
        about = _sentences_about(mine.get("Matchups", "") + " " + mine.get("", ""), opp)
        if about:
            tips.append({"topic": "Matchup notes", "text": about})
        if theirs.get("Plan"):
            tips.append({"topic": "Their plan", "text": theirs["Plan"]})
        if theirs.get("Strongest cards when played"):
            tips.append({"topic": "Their best cards", "text": theirs["Strongest cards when played"]})
    elif my_deck:
        tips.append({"topic": "Opponent", "text": "Deck not identified yet: pick it under Settings for "
                                                  "matchup-specific tips and mulligan."})
    if phase == "mulligan":
        if mine.get("Mulligan (learned)"):
            tips.append({"topic": "Mulligan lessons", "text": mine["Mulligan (learned)"]})
    else:
        for k in ("Plan", "Best early plays (by your turn 4)", "Best early plays", "Don't ink", "Fine to ink"):
            if mine.get(k) and len(tips) < 8:
                tips.append({"topic": k.split(" (")[0], "text": mine[k]})
    if g is not None and (phase == "mulligan" or g.players[me].turns_taken <= 3):
        t = dig_for(g, me, weights)
        if t:
            tips.append(t)
    return tips

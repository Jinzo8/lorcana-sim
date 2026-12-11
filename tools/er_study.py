"""How Emerald/Ruby gets piloted: humans (duels.ink replays / overlay games) next to the bots (circle --events).

    python tools/er_study.py --human data/human                       # games.jsonl + decisions.jsonl (tools/human_games.py)
    python tools/er_study.py --bots /tmp/er/base-port/games.jsonl     # rust circle --hero-deck ... --events
    python tools/er_study.py --human data/human --bots A/games.jsonl --md out.md

A seat counts as Emerald/Ruby when the cards it showed include 5+ of the emerald-ruby deck note's signature
(rust/data/deck_notes.json), the same test the bots use. Turn numbers are the player's own turns (1 = their first).
Prints, side by side: win rate, how fast they ink, what they ink and when they play each card, quests and challenges
per turn, the combo lines (Malicious -> To Wither a Flower, Olaf / The Leviathan casts, Torn Corner draws) and,
where the hand is known, the mulligan.
"""
import argparse
import gzip
import json
import os
import sys
from collections import Counter, defaultdict

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

NOTES = json.load(open(os.path.join(ROOT, "rust", "data", "deck_notes.json")))
SIG = set(next(d for d in NOTES["decks"] if d["name"] == "emerald-ruby")["signature"])
MMS, WITHER, OLAF, LEV, RED, CORNER, PHOTO, PHILLIP = ("10-97", "13-101", "11-122", "12-125", "11-100", "14-133",
                                                       "14-132", "9-73")


def name(cid):
    try:
        from lorcana.cards import card
        c = card(cid)
        return c.name + (" - " + c.version if getattr(c, "version", "") else "")
    except Exception:
        return cid


def canon(cid):
    try:
        from lorcana.cards import canon as cn
        return cn(cid)
    except Exception:
        return cid


def is_er(cards):
    return len(SIG & {canon(c) for c in cards if c}) >= 5


def own_turn(t):
    return (int(t) + 1) // 2 if t else 0


# ---------------------------------------------------------------- one game -> a common record
# {"won": bool|None, "first": bool, "moves": [(own turn, kind, card, target)], "mull": (hand, back) | None,
#  "opp": opposing deck label, "who": "human"/bot name}

def bot_games(path):
    for line in open(path):
        g = json.loads(line)
        h = g["hero"]
        if not is_er(_bot_cards(g, h)):
            continue
        moves, mull = [], None
        for e in g.get("events", []):
            if e[0] != h:
                continue
            if e[2] == "mull":
                mull = (e[3], e[4])
            elif e[2] == "choice":
                moves.append((own_turn(e[1]), "choice:" + e[3], e[4], None))
            else:
                moves.append((own_turn(e[1]), e[2], e[3], e[4]))
        w = g["winner"]
        yield {"won": None if w is None else w == h, "first": g["first"] == h, "moves": moves, "mull": mull,
               "opp": g["decks"][1 - h], "who": g["bots"][h], "lore": g["lore"][h], "opp_lore": g["lore"][1 - h]}


def _bot_cards(g, h):
    from lorcana import decks as D
    name = g["decks"][h]
    for pool in (D.DECKS, D.EXTRA_DECKS, D.REVIEW_DECKS, D.STUDY_DECKS):
        if name in pool:
            return list(pool[name])
    return []


KIND = {"play": "play", "shift": "play", "sing": "sing", "ink": "ink", "quest": "quest", "challenge": "challenge",
        "end": "end", "ability": "ability", "boost": "boost", "move": "move", "mulligan": "mulligan"}


def human_games(folder):
    games = {}
    for line in open(os.path.join(folder, "games.jsonl")):
        r = json.loads(line)
        games[r["game_id"]] = r
    by = defaultdict(list)
    op = gzip.open if os.path.exists(os.path.join(folder, "decisions.jsonl.gz")) else open
    fn = "decisions.jsonl.gz" if op is gzip.open else "decisions.jsonl"
    with op(os.path.join(folder, fn), "rt") as f:
        for line in f:
            d = json.loads(line)
            by[d["game_id"]].append(d)
    for gid, r in games.items():
        if r.get("exclude_from_training"):
            continue
        for p in (0, 1):
            pl = r["players"][p]
            if not is_er(pl.get("deck_seen") or []):
                continue
            moves, mull = [], None
            for d in by.get(gid, []):
                a = d["action"]
                if d.get("seat") != p:
                    continue
                k = KIND.get(a.get("kind"), a.get("kind"))
                cards = [canon(c) if c else None for c in (a.get("cards") or [])]
                if k == "mulligan":
                    hand = _hand(d.get("state"), p)
                    mull = (hand, cards) if hand else None
                    continue
                moves.append((own_turn(d.get("turn")), k, cards[0] if cards else None,
                              cards[1] if len(cards) > 1 else None))
            w = r.get("winner")
            opp = r["players"][1 - p]
            yield {"won": None if w not in (0, 1) else w == p, "first": r.get("first") == p, "moves": moves,
                   "mull": mull, "opp": opp.get("deck_label") or "?", "who": "human",
                   "rating": pl.get("rating"), "focus": pl.get("focus"), "game_id": gid, "queue": r.get("queue")}


def dump_games(path, from_start=True):
    """tools/er_dump.py's name-free dump (results/er-human/er-moves.jsonl.gz)."""
    for line in gzip.open(path, "rt"):
        r = json.loads(line)
        if from_start and not (r.get("quality") or {}).get("from_start"):
            continue
        moves, mull = [], None
        for m in r["moves"]:
            k = KIND.get(m["k"], m["k"])
            cards = [canon(c) if c else None for c in (m.get("c") or [])]
            if k == "mulligan":
                hand = [canon(c) for c in (m.get("hand") or [])]
                mull = (hand, (mull[1] if mull else []) + cards) if hand or mull else None
                continue
            moves.append((own_turn(m["t"]), k, cards[0] if cards else None, cards[1] if len(cards) > 1 else None))
        yield {"won": r["won"], "first": r["first"], "moves": moves, "mull": mull, "opp": r.get("opp_label") or "?",
               "who": "human", "rating": r.get("rating"), "game_id": r["game_id"], "queue": r.get("queue")}


def _hand(state, p):
    try:
        return [canon(c.get("id") or c.get("cardId")) for c in state["players"][p]["hand"] if isinstance(c, dict)]
    except Exception:
        return None


# ---------------------------------------------------------------- stats

def stats(games):
    n = len(games)
    s = {"games": n}
    if not n:
        return s
    dec = [g for g in games if g["won"] is not None]
    s["win"] = sum(g["won"] for g in dec) / max(1, len(dec))
    ink_by = Counter()        # card -> times inked
    play_by = Counter()       # card -> times played
    play_turn = defaultdict(list)
    ink_turns = Counter()     # own turn -> games that inked that turn
    reach = Counter()         # own turn -> games that reached it
    quests = Counter()
    chals = Counter()
    combo = Counter()
    ink_total_t = defaultdict(list)  # own turn -> total inks so far
    for g in games:
        turns = defaultdict(list)
        for m in g["moves"]:
            turns[m[0]].append(m)
        last = max(turns) if turns else 0
        inks = 0
        for t in range(1, last + 1):
            reach[t] += 1
            ms = turns.get(t, [])
            ki = [m for m in ms if m[1] == "ink"]
            if ki:
                ink_turns[t] += 1
            inks += len(ki)
            ink_total_t[t].append(inks)
            quests[t] += sum(m[1] == "quest" for m in ms)
            chals[t] += sum(m[1] == "challenge" for m in ms)
            played = [m[2] for m in ms if m[1] in ("play", "sing")]
            if MMS in played and WITHER in played and played.index(MMS) < played.index(WITHER):
                combo["mms->wither"] += 1
            if PHILLIP in played and MMS in played:
                combo["mms+phillip"] += 1
        for m in g["moves"]:
            if m[1] == "ink" and m[2]:
                ink_by[m[2]] += 1
            if m[1] in ("play", "sing") and m[2]:
                play_by[m[2]] += 1
                play_turn[m[2]].append(m[0])
            if m[1] == "ability" and m[2] == CORNER or (m[1] == "gen_ability" and m[2] == CORNER):
                combo["corner uses"] += 1
            if m[1] in ("ability", "gen_ability") and m[2] == PHOTO:
                combo["photo uses"] += 1
            if m[1] in ("ability", "gen_ability") and m[2] == RED:
                combo["RED uses"] += 1
        combo["games olaf cast"] += any(m[1] == "play" and m[2] == OLAF for m in g["moves"])
        combo["games leviathan cast"] += any(m[1] == "play" and m[2] == LEV for m in g["moves"])
    s.update(ink_by=ink_by, play_by=play_by, play_turn=play_turn, ink_turns=ink_turns, reach=reach, quests=quests,
             chals=chals, combo=combo, ink_total_t=ink_total_t)
    mg = [g for g in games if g["mull"]]
    if mg:
        back = Counter(c for g in mg for c in g["mull"][1])
        seen = Counter(c for g in mg for c in g["mull"][0])
        s["mull"] = {"games": len(mg), "avg_back": sum(len(g["mull"][1]) for g in mg) / len(mg),
                     "back_rate": {c: back[c] / seen[c] for c in seen}, "seen": seen}
    return s


def report(cols, out):
    """cols: [(label, stats)]"""
    w = out.append
    labels = [c[0] for c in cols]
    w("| | " + " | ".join(labels) + " |")
    w("|---|" + "---|" * len(cols))
    w("| games | " + " | ".join(str(s["games"]) for _, s in cols) + " |")
    w("| win rate | " + " | ".join(f"{100 * s.get('win', 0):.1f}%" for _, s in cols) + " |")
    w("")
    w("**Inks so far, by own turn** (average over games that reached the turn)")
    w("")
    w("| own turn | " + " | ".join(labels) + " |")
    w("|---|" + "---|" * len(cols))
    for t in range(1, 11):
        row = []
        for _, s in cols:
            v = s.get("ink_total_t", {}).get(t, [])
            row.append(f"{sum(v) / len(v):.2f}" if v else "-")
        w(f"| {t} | " + " | ".join(row) + " |")
    w("")
    w("**Quests / challenges per game turn** (by own turn)")
    w("")
    w("| own turn | " + " | ".join(f"{l} quest | {l} chal" for l in labels) + " |")
    w("|---|" + "---|---|" * len(cols))
    for t in range(1, 11):
        row = []
        for _, s in cols:
            r = s.get("reach", {}).get(t, 0)
            row.append(f"{s['quests'][t] / r:.2f}" if r else "-")
            row.append(f"{s['chals'][t] / r:.2f}" if r else "-")
        w(f"| {t} | " + " | ".join(row) + " |")
    w("")
    w("**Per card: inked and played per game, and average own turn played**")
    w("")
    w("| card | " + " | ".join(f"{l} ink/g | {l} play/g | {l} turn" for l in labels) + " |")
    w("|---|" + "---|---|---|" * len(cols))
    allc = set()
    for _, s in cols:
        allc |= set(s.get("ink_by", {})) | set(s.get("play_by", {}))
    allc = [c for c in allc if c in SIG or any(s.get("play_by", {}).get(c, 0) + s.get("ink_by", {}).get(c, 0) >= 0.05 * max(1, s["games"]) for _, s in cols)]
    for c in sorted(allc, key=lambda c: -sum(s.get("play_by", {}).get(c, 0) / max(1, s["games"]) for _, s in cols)):
        row = []
        for _, s in cols:
            n = max(1, s["games"])
            pt = s.get("play_turn", {}).get(c, [])
            row += [f"{s.get('ink_by', {}).get(c, 0) / n:.2f}", f"{s.get('play_by', {}).get(c, 0) / n:.2f}",
                    f"{sum(pt) / len(pt):.1f}" if pt else "-"]
        w(f"| {name(c)} | " + " | ".join(row) + " |")
    w("")
    w("**Lines** (per game)")
    w("")
    keys = sorted({k for _, s in cols for k in s.get("combo", {})})
    w("| | " + " | ".join(labels) + " |")
    w("|---|" + "---|" * len(cols))
    for k in keys:
        w(f"| {k} | " + " | ".join(f"{s['combo'][k] / max(1, s['games']):.2f}" for _, s in cols) + " |")
    w("")
    if any("mull" in s for _, s in cols):
        w("**Mulligan** (games with the hand known)")
        w("")
        w("| | " + " | ".join(labels) + " |")
        w("|---|" + "---|" * len(cols))
        w("| games | " + " | ".join(str(s.get("mull", {}).get("games", 0)) for _, s in cols) + " |")
        w("| cards sent back | " + " | ".join(f"{s['mull']['avg_back']:.2f}" if "mull" in s else "-" for _, s in cols) + " |")
        mc = {c for _, s in cols if "mull" in s for c in s["mull"]["seen"]}
        for c in sorted(mc, key=name):
            if c not in SIG and not any(s.get("mull", {}).get("seen", {}).get(c, 0) >= 10 for _, s in cols):
                continue
            w(f"| send back {name(c)} | " + " | ".join(
                f"{100 * s['mull']['back_rate'].get(c, 0):.0f}% of {s['mull']['seen'].get(c, 0)}" if "mull" in s else "-"
                for _, s in cols) + " |")
        w("")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--human", action="append", default=[], help="folder with games.jsonl + decisions.jsonl")
    ap.add_argument("--dump", action="append", default=[], help="tools/er_dump.py output (from-start games only)")
    ap.add_argument("--bots", action="append", default=[], help="circle games.jsonl (with --events)")
    ap.add_argument("--min-rating", type=float, default=0)
    ap.add_argument("--md")
    a = ap.parse_args()
    cols = []
    for h in a.human:
        gs = list(human_games(h))
        if a.min_rating:
            gs = [g for g in gs if isinstance(g.get("rating"), (int, float)) and g["rating"] >= a.min_rating]
        cols.append((f"humans ({os.path.basename(h.rstrip('/'))})", stats(gs)))
    for h in a.dump:
        gs = list(dump_games(h))
        if a.min_rating:
            gs = [g for g in gs if isinstance(g.get("rating"), (int, float)) and g["rating"] >= a.min_rating]
        cols.append(("humans", stats(gs)))
    for b in a.bots:
        gs = list(bot_games(b))
        cols.append((f"{gs[0]['who'] if gs else '?'} ({os.path.basename(os.path.dirname(b))})", stats(gs)))
    out = []
    report(cols, out)
    text = "\n".join(out)
    print(text)
    if a.md:
        open(a.md, "w").write(text + "\n")


if __name__ == "__main__":
    main()

"""Turn a live game snapshot (the advisor's JSON format) into a sim Game, and back.

The browser extension maps whatever duels.ink sends into this format, so the sim never
needs to know about duels.ink. Format (fields marked ? are optional):

{
  "me": 0,                       # which player index we advise
  "active": 0,                   # whose turn it is
  "first": 0,                    # ? who went first (default: guessed from turn number)
  "turn": 7,                     # ? game turn counter, 1-based, counting both players' turns
  "phase": "main",               # "main" | "mulligan"
  "my_deck": "porfiry" | [ids],  # ? our decklist (fills our deck with the right cards)
  "opp_deck": "amber-steel-worlds" | [ids],  # ? opponent's (guessed) list
  "cards": {"<id>": {"name": "...", "type": "character", "cost": 3, "inkable": true,
                     "strength": 2, "willpower": 3, "lore": 1, "colors": ["amber"]}},  # ? stats
                     # for cards the sim doesn't know; they play as vanilla characters/actions
  "players": [
    {"lore": 3, "inked": false,          # inked = already put a card in the inkwell this turn
     "hand": ["14-9", ...],              # card ids; for the opponent use "hand_count" instead
     "hand_count": 5,
     "deck_count": 40,
     "inkwell": [{"id": "10-5", "exerted": true}, ...] or "inkwell_count"/"ink_ready",
     "play": [{"id": "14-206", "exerted": false, "damage": 1, "dry": true, "under": ["14-9"]}],
     "discard": ["13-34", ...],
     "deck": ["10-5", ...],              # ? exact remaining deck, top first (duels.ink gives ours)
     "ink_drops": 0,                     # ? extra ink from effects this turn
     "discounts": [1],                   # ? pending "next character costs N less" (Grandmother Willow)
     "discarded_turn": 2}                # ? cards put into this discard this turn (The Leviathan)
  ]
}
Card ids are duels.ink ids ("14-9", "10-D23-14"); every card entry may also be an object
{"id": ..., "ref": "<duels.ink instance id>"} so suggestions can point back at the card.
Optional: a "play" entry's "str_mod" (strength gained/lost this turn, e.g. from Support), "at" (the ref of the
location a character is at), "effects" ([{"key": "kw:rush", "value": 1, "until": seat or None}], keywords and
flags other cards granted: until the start of that seat's next turn, or None for the end of this turn), and the active
player's "chars_played" (characters played so far this turn, for "if you've played 2+ characters").
"""
import random

from lorcana.cards import CARDS, REPRINTS, CardDef
from lorcana.decks import DECKS
from lorcana.engine import CardInst, Game

PLACEHOLDER = "advisor-unknown"
# Cards the advisor registered itself, by id: "unknown" (no stats at all, a 3-cost 2/3/1 guess) or
# "vanilla" (real stats from the game, but none of its abilities).
STANDINS = {}


def canonical(cid):
    return REPRINTS.get(cid, cid)


def _unknown_def(cid):
    return CardDef(cid, f"Unknown card ({cid})", "", "character", ("amber",), 3, True, 2, 3, 1,
                   text="(stand-in: the sim doesn't know this card)")


def _ensure_card(cid, defs, unknown):
    """Make sure the sim knows card id cid; register a stand-in version when it doesn't.

    Returns the id the sim uses (a reprint maps to the printing the sim implements)."""
    cid = canonical(cid)
    info = (defs or {}).get(cid)
    kind = STANDINS.get(cid)
    if cid in CARDS and (kind is None or kind == "vanilla" or not info):
        if kind == "unknown":
            unknown.add(cid)
        return cid
    if not info:
        unknown.add(cid)
        CARDS[cid] = _unknown_def(cid)
        STANDINS[cid] = "unknown"
        return cid
    STANDINS[cid] = "vanilla"
    full = info.get("name", cid)
    name, _, version = full.partition(" - ")
    colors = info.get("colors") or ["amber"]
    if isinstance(colors, str):
        colors = colors.split(",")
    CARDS[cid] = CardDef(
        id=cid, name=name, version=info.get("version", version), type=info.get("type", "character"),
        colors=tuple(c.lower() for c in colors), cost=int(info.get("cost", 0)),
        inkable=bool(info.get("inkable", True)), strength=int(info.get("strength", 0) or 0),
        willpower=int(info.get("willpower", 0) or 0), lore=int(info.get("lore", 0) or 0),
        classifications=tuple(info.get("classifications", ())), song=bool(info.get("song", False)),
        shift=info.get("shift"), evasive=bool(info.get("evasive", False)),
        bodyguard=bool(info.get("bodyguard", False)), rush=bool(info.get("rush", False)),
        ward=bool(info.get("ward", False)), resist=int(info.get("resist", 0) or 0),
        challenger=int(info.get("challenger", 0) or 0), support=bool(info.get("support", False)),
        reckless=bool(info.get("reckless", False)), singer=info.get("singer"),
        text="(vanilla stand-in registered by the advisor)")
    return cid


def _placeholder():
    if PLACEHOLDER not in CARDS:
        CARDS[PLACEHOLDER] = CardDef(PLACEHOLDER, "Unknown card", "", "character", ("amber",), 3, True, 2, 3, 1)
        STANDINS[PLACEHOLDER] = "unknown"
    return PLACEHOLDER


def _by_name(name):
    key = name.strip().lower()
    for cid, d in CARDS.items():
        if d.full_name.lower() == key:
            return cid
    for cid, d in CARDS.items():   # base name only ("Judy Hopps") is ambiguous: take the first
        if d.name.lower() == key:
            return cid
    return "name:" + name


def _entry(x):
    if isinstance(x, dict):
        cid = x.get("id")
        if not cid and x.get("name"):
            cid = _by_name(x["name"])
        return cid, x
    if isinstance(x, str) and x not in CARDS and " " in x:
        return _by_name(x), {}
    return x, {}


def _decklist(spec, defs, unknown):
    if not spec:
        return None
    ids = DECKS[spec] if isinstance(spec, str) else spec
    return [_ensure_card(c, defs, unknown) for c in ids]


def build_game(state, policies, seed=0):
    """Returns (game, refs, unknown) where refs maps sim uid -> the extension's card ref."""
    defs = state.get("cards") or {}
    unknown = set()
    g = Game([[], []], policies, seed=seed, first=state.get("first", 0))
    me = state.get("me", 0)
    active = state.get("active", me)
    turn = int(state.get("turn") or 0)
    refs = {}
    rng = random.Random(seed)

    def add(p, cid, zone, info=None):
        uid = len(g.cards)
        cid = _ensure_card(cid, defs, unknown)
        c = CardInst(uid, cid, p, zone=zone)
        g.cards[uid] = c
        g._owned.add(uid)
        if info and info.get("ref") is not None:
            refs[uid] = info["ref"]
        return uid

    known = [[], []]
    at_refs = {}
    for p, ps in enumerate(state["players"]):
        pl = g.players[p]
        pl.lore = int(ps.get("lore", 0))
        pl.inked = bool(ps.get("inked", False))
        for x in ps.get("hand") or []:
            cid, info = _entry(x)
            if cid:
                pl.hand.append(add(p, cid, "hand", info))
                known[p].append(cid)
        # inkwell: ids if known, otherwise counts
        ink = ps.get("inkwell")
        if isinstance(ink, list):
            for x in ink:
                cid, info = _entry(x)
                u = add(p, cid or PLACEHOLDER_INK(defs, unknown), "inkwell", info)
                g.c(u).exerted = bool(info.get("exerted", False))
                pl.inkwell.append(u)
                if cid:
                    known[p].append(cid)
                    pl.revealed_ink.add(u)   # a known inkwell card was revealed when inked (CR 4.2.1.1)
        else:
            n = int(ps.get("inkwell_count", 0))
            ready = int(ps.get("ink_ready", n))
            for i in range(n):
                u = add(p, PLACEHOLDER_INK(defs, unknown), "inkwell")
                g.c(u).exerted = i >= ready
                pl.inkwell.append(u)
        for x in ps.get("play") or []:
            cid, info = _entry(x)
            u = add(p, cid, "play", info)
            c = g.c(u)
            c.exerted = bool(info.get("exerted", False))
            c.damage = int(info.get("damage", 0) or 0)
            if info.get("str_mod"):
                c.tmp["str"] = int(info["str_mod"])
            dry = info.get("dry", True)
            c.entered_turn = turn - 1 if dry else turn
            for y in info.get("under") or []:
                ucid, _ = _entry(y)
                uu = add(p, ucid, "under")
                c.under.append(uu)
                known[p].append(ucid)
            for e in info.get("effects") or []:
                # a keyword or flag another card granted: until the end of this turn (tmp), or until the start
                # of a player's next turn (mods, which the engine drops then)
                if e.get("until") is None:
                    c.tmp[e["key"]] = c.tmp.get(e["key"], 0) + int(e.get("value") or 1)
                else:
                    c.mods.append((e["key"], int(e.get("value") or 1), int(e["until"])))
            if info.get("at") is not None:
                at_refs[u] = info["at"]
            pl.play.append(u)
            known[p].append(cid)
        for x in ps.get("discard") or []:
            cid, info = _entry(x)
            pl.discard.append(add(p, cid, "discard", info))
            known[p].append(cid)

    # characters at a location ("at": the location's ref)
    by_ref = {r: u for u, r in refs.items()}
    for u, r in at_refs.items():
        loc = by_ref.get(r)
        if loc is not None and g.c(loc).d.type == "location":
            g.c(u).at = loc

    # hidden zones: fill from the decklist minus what we've seen, else from seen cards
    for p, ps in enumerate(state["players"]):
        pl = g.players[p]
        pl.ink_drops = int(ps.get("ink_drops", 0) or 0)
        pl.discounts = [int(x) for x in ps.get("discounts") or []]   # pending "next character costs N less"
        pl.discarded_turn = int(ps.get("discarded_turn", 0) or 0)    # cards put into this discard this turn
        if ps.get("deck") and not (0 if ps.get("hand") else int(ps.get("hand_count", 0))):
            # exact remaining deck (duels.ink tells us our own deck order)
            for cid in ps["deck"]:
                pl.deck.append(add(p, cid, "deck"))
            continue
        spec = state.get("my_deck") if p == me else state.get("opp_deck")
        pool = _decklist(spec, defs, unknown)
        if pool:
            pool = list(pool)
            for cid in known[p]:
                cid = canonical(cid)
                if cid in pool:
                    pool.remove(cid)
        if not pool:
            seen = [canonical(c) for c in known[p] if canonical(c) in CARDS] or [_placeholder()]
            pool = seen * 15
        rng.shuffle(pool)
        hidden_hand = 0 if ps.get("hand") else int(ps.get("hand_count", 0))
        deck_n = int(ps.get("deck_count", 30))
        need = hidden_hand + deck_n
        while len(pool) < need:
            pool += pool[:need - len(pool)]
        for cid in pool[:hidden_hand]:
            pl.hand.append(add(p, cid, "hand"))
        for cid in pool[hidden_hand:need]:
            pl.deck.append(add(p, cid, "deck"))

    g.turn = max(turn, 1)
    g.active = active
    if "first" not in state:
        # turn counts both players' turns: odd turns belong to the first player
        g.first = active if g.turn % 2 == 1 else 1 - active
    for p in (0, 1):
        g.players[p].turns_taken = (g.turn + (1 if p == g.first else 0)) // 2
    g.players[active].chars_played = int(state["players"][active].get("chars_played", 0) or 0)
    g.refresh_auras()
    return g, refs, unknown


_INK = "advisor-ink"


def PLACEHOLDER_INK(defs, unknown):
    if _INK not in CARDS:
        CARDS[_INK] = CardDef(_INK, "Inked card", "", "action", ("amber",), 9, True)
    return _INK


# ----------------------------------------------------------- export (for tests/demo)
def export_state(g, me, my_deck=None, opp_deck=None):
    """Snapshot a running sim game into the advisor format, from player `me`'s point of view."""
    out = {"me": me, "active": g.active, "first": g.first, "turn": g.turn, "phase": "main",
           "players": []}
    if my_deck:
        out["my_deck"] = my_deck
    if opp_deck:
        out["opp_deck"] = opp_deck
    for p in (0, 1):
        pl = g.players[p]
        ps = {"lore": pl.lore, "inked": pl.inked, "deck_count": len(pl.deck),
              "inkwell": [{"id": g.c(u).def_id, "exerted": g.c(u).exerted, "ref": f"c{u}"} for u in pl.inkwell],
              "play": [{"id": g.c(u).def_id, "exerted": g.c(u).exerted, "damage": g.c(u).damage,
                        "dry": g.c(u).entered_turn < g.turn, "ref": f"c{u}",
                        "under": [g.c(x).def_id for x in g.c(u).under],
                        "str_mod": g.c(u).tmp.get("str", 0)} for u in pl.play],
              "chars_played": pl.chars_played if p == g.active else 0,
              "discard": [g.c(u).def_id for u in pl.discard]}
        if p == me:
            ps["hand"] = [{"id": g.c(u).def_id, "ref": f"c{u}"} for u in pl.hand]
        else:
            ps["hand_count"] = len(pl.hand)
        out["players"].append(ps)
    return out

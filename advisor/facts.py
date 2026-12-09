"""Objective game facts for the overlay's hover info and warnings, from a raw duels.ink snapshot.

    facts(snap, my_deck=None, opp_deck=None) -> dict   (served as POST /facts)

Everything here is counting, no AI. Your own deck is exact when duels.ink sends its order
(myPlayer.deckOrder). The opponent's deck is an estimate: their deck list (from settings, or
guessed from the cards seen) minus every card of theirs seen face up. Their unknown cards (deck,
hand and face-down ink) are treated as one shuffled pool. Counts are read from the snapshot each
time, so they follow cards being shuffled back into a deck.

Shape:
  me / opp: {
    deck:    {count, exact, inkable, uninkable, p_inkable, songs (None unless the original list
              has more than 7 songs), list_songs}
    discard: {count, types: {character, action, item, location}}
    cards:   {card id: {name, in_deck, p_draw, in_discard}}   (keyed by the snapshot's ids too)
  }
    opp also has inkwell: {count, known, cards: [{name, count}]}: the cards seen going into their inkwell
  tools: {my_lethal, opp_lethal, not_inked, expect}
  sim_turn: 1 and 2 are each player's first turn (0 before play starts)
"""
from collections import Counter
from math import comb

from lorcana.cards import CARDS, REPRINTS
from lorcana.decks import DECKS

from .duels import card_def, card_id, sim_turn

TYPES = ("character", "action", "item", "location")
SONG_THRESHOLD = 7      # show songs left only when the original list has more than this many


def canon(cid):
    return REPRINTS.get(cid, cid)


def _unwrap(c):
    return c["card"] if isinstance(c, dict) and isinstance(c.get("card"), dict) else c


class Defs:
    """Card stats by id: the sim's card list, else the card object duels.ink sent."""

    def __init__(self):
        self.extra = {}

    def note(self, c):
        c = _unwrap(c)
        cid = card_id(c)
        if cid and isinstance(c, dict) and canon(cid) not in CARDS and cid not in self.extra:
            self.extra[cid] = card_def(c)
        return cid

    def get(self, cid):
        d = CARDS.get(canon(cid)) or CARDS.get(cid)
        if d:
            return {"name": d.full_name, "type": d.type, "inkable": bool(d.inkable), "song": bool(d.song),
                    "cost": d.cost, "lore": d.lore or 0}
        e = self.extra.get(cid) or {}
        return {"name": e.get("name", cid), "type": e.get("type", "character"), "inkable": e.get("inkable", True),
                "song": bool(e.get("song")), "cost": e.get("cost", 0), "lore": e.get("lore", 0)}


def _ids(defs, cards):
    return [cid for cid in (defs.note(c) for c in cards or []) if cid]


def _seen_zones(defs, p, inked=None):
    """Ids of every card of this player that is face up: play, items, discard, face-up ink, cards under.
    `inked`: ids of every card this player was seen inking this game (remembered by the extension after
    they turn face down); used instead of the inkwell's face-up cards when given."""
    seen = []
    for c in (p.get("field") or []) + (p.get("items") or []):
        seen += _ids(defs, [c])
        seen += _ids(defs, c.get("cardsUnder") or [])
    seen += _ids(defs, p.get("discard"))
    if inked is not None:
        seen += [cid for cid in inked if cid]
    else:
        seen += _face_up_ink(defs, p)
    return seen


def _face_up_ink(defs, p):
    return _ids(defs, [i for i in p.get("inkwell") or [] if isinstance(i, dict) and isinstance(i.get("card"), dict)])


def _hidden_ink(p):
    return sum(1 for i in p.get("inkwell") or [] if not (isinstance(i, dict) and isinstance(i.get("card"), dict)))


def _discard(defs, p):
    ids = _ids(defs, p.get("discard"))
    t = Counter(defs.get(c)["type"] for c in ids)
    return {"count": len(ids), "types": {k: t.get(k, 0) for k in TYPES}}


def _list_songs(defs, deck_list):
    return sum(1 for c in deck_list if defs.get(c)["song"]) if deck_list else None


def _side(defs, deck_cards, deck_count, pool, unseen, deck_list, exact, discard_ids, seen_ids):
    """Deck summary and per-card counts. Exact: deck_cards is the real remaining deck.
    Estimate: unseen (Counter) is spread over a pool of `pool` unknown cards, `deck_count` of them in the deck."""
    out_cards = {}
    disc = Counter(canon(c) for c in discard_ids)
    if exact:
        left = Counter(canon(c) for c in deck_cards)
        n = len(deck_cards)
        ink = sum(1 for c in deck_cards if defs.get(c)["inkable"])
        songs_left = sum(1 for c in deck_cards if defs.get(c)["song"])
        deck = {"count": n, "exact": True, "inkable": ink, "uninkable": n - ink,
                "p_inkable": round(ink / n, 3) if n else None}
        ids = set(left) | {canon(c) for c in seen_ids} | {canon(c) for c in deck_list or []}
        for cid in ids:
            out_cards[cid] = {"in_deck": left.get(cid, 0), "p_draw": round(left.get(cid, 0) / n, 3) if n else 0}
    elif deck_list is not None and pool > 0:
        pool = max(pool, sum(unseen.values()))    # a list that doesn't add up to the counts: spread what's unseen
        share = deck_count / pool
        ink = sum(k for c, k in unseen.items() if defs.get(c)["inkable"])
        total = sum(unseen.values()) or 1
        songs_left = sum(k for c, k in unseen.items() if defs.get(c)["song"]) * share
        deck = {"count": deck_count, "exact": False, "inkable": round(ink * share, 1),
                "uninkable": round((total - ink) * share, 1), "p_inkable": round(ink / total, 3)}
        for cid in set(unseen) | {canon(c) for c in seen_ids}:
            u = unseen.get(cid, 0)
            out_cards[cid] = {"in_deck": round(u * share, 1), "p_draw": round(u / pool, 3)}
    else:
        deck = {"count": deck_count, "exact": False, "inkable": None, "uninkable": None, "p_inkable": None}
        songs_left = None
    for cid in set(out_cards) | set(disc):
        out_cards.setdefault(cid, {"in_deck": None, "p_draw": None})
        out_cards[cid]["in_discard"] = disc.get(cid, 0)
        out_cards[cid]["name"] = defs.get(cid)["name"]
    ls = _list_songs(defs, deck_list)
    deck["list_songs"] = ls
    deck["songs"] = (round(songs_left, 1) if isinstance(songs_left, float) else songs_left) \
        if ls is not None and ls > SONG_THRESHOLD and songs_left is not None else None
    return {"deck": deck, "cards": out_cards}


def _quest_lore(defs, c):
    v = c.get("lore")
    return v if isinstance(v, (int, float)) else defs.get(card_id(c))["lore"]


def facts(snap, my_deck=None, opp_deck=None, opp_inked=None):
    """opp_inked: [{"id", "ref"?}] every card the opponent was seen inking this game (see the extension)."""
    defs = Defs()
    me_id = snap.get("viewingAs") or 1
    mp, op = snap.get("myPlayer") or {}, snap.get("opponent") or {}
    my_turn = snap.get("currentPlayer") == me_id
    playing = snap.get("status") not in ("mulligan", "finished")

    # ---- me: exact from deckOrder when present
    hand = _ids(defs, mp.get("hand"))
    my_seen = _seen_zones(defs, mp)
    order = _ids(defs, mp.get("deckOrder"))
    if isinstance(my_deck, list):   # your real list from duels.ink (roomView.mySetup.deckCardIds)
        my_list = [c for c in my_deck if isinstance(c, str)] or None
        from .advise import nearest_deck
        my_deck = nearest_deck(my_list or []) or "your deck list"
    else:
        my_list = list(DECKS[my_deck]) if my_deck in DECKS else None
    my_deck_count = mp.get("deckCount", len(order))
    if order:
        me = _side(defs, order, len(order), len(order), None, my_list, True, _ids(defs, mp.get("discard")), hand + my_seen)
    else:
        unseen = Counter(canon(c) for c in my_list or []) - Counter(canon(c) for c in hand + my_seen)
        me = _side(defs, [], my_deck_count, my_deck_count + _hidden_ink(mp), unseen, my_list, False,
                   _ids(defs, mp.get("discard")), hand + my_seen)
    if my_list is None and order:   # no list chosen: the cards we can see stand in for it (songs only)
        ls = _list_songs(defs, order + hand + my_seen)
        me["deck"]["list_songs"] = ls
        if ls <= SONG_THRESHOLD:
            me["deck"]["songs"] = None
        else:
            me["deck"]["songs"] = sum(1 for c in order if defs.get(c)["song"])
    me["discard"] = _discard(defs, mp)

    # ---- opponent: estimate from their (guessed) list
    # cards seen going into their inkwell: the extension's memory plus any face up right now, once each by ref
    inked = {}
    for i, c in enumerate(opp_inked or []):
        if isinstance(c, dict) and c.get("id"):
            inked[str(c.get("ref") or f"x{i}")] = c["id"]
    for c in op.get("inkwell") or []:
        if isinstance(c, dict) and isinstance(c.get("card"), dict):
            cid = defs.note(c)
            ref = c["card"].get("instanceId")
            if cid and (ref is None or str(ref) not in inked):
                inked[str(ref) if ref is not None else f"now{len(inked)}"] = cid
    opp_seen = _seen_zones(defs, op, list(inked.values()))
    if opp_deck not in DECKS:
        from .advise import guess_opp_deck
        opp_deck = guess_opp_deck([canon(c) for c in opp_seen]) or guess_opp_deck(opp_seen)
    opp_list = list(DECKS[opp_deck]) if opp_deck in DECKS else None
    opp_deck_count = op.get("deckCount", 0)
    hand_count = op.get("handCount", 0)
    unseen = Counter(canon(c) for c in opp_list or []) - Counter(canon(c) for c in opp_seen)
    pool = max(opp_deck_count + hand_count + _hidden_ink(op), sum(unseen.values()))
    opp = _side(defs, [], opp_deck_count, pool, unseen, opp_list, False, _ids(defs, op.get("discard")), opp_seen)
    opp["discard"] = _discard(defs, op)
    names = Counter(defs.get(c)["name"] for c in inked.values())
    opp["inkwell"] = {"count": len(op.get("inkwell") or []), "known": sum(names.values()),
                      "cards": [{"name": n, "count": k} for n, k in sorted(names.items(), key=lambda x: (-x[1], x[0]))]}

    # snapshot ids (old printings) point at the same entry as their canonical id
    for side, ids in ((me, hand + my_seen + order), (opp, opp_seen)):
        for cid in ids:
            if cid != canon(cid) and canon(cid) in side["cards"]:
                side["cards"][cid] = side["cards"][canon(cid)]

    # ---- warnings
    chars = lambda p: [c for c in p.get("field") or [] if c.get("type") in ("character", None)]
    opp_lore = op.get("lore", 0)
    opp_q = sum(_quest_lore(defs, c) for c in chars(op))       # every character can quest on their next turn
    opp_lethal = {"lore": opp_lore, "can_quest": opp_q, "total": opp_lore + opp_q} if playing and opp_lore + opp_q >= 20 else None
    my_lore = mp.get("lore", 0)
    ready = [c for c in chars(mp) if not c.get("exerted") and not c.get("justPlayed") and not c.get("hasQuestedThisTurn")]
    my_q = sum(_quest_lore(defs, c) for c in ready)
    my_lethal = {"lore": my_lore, "can_quest": my_q, "total": my_lore + my_q} \
        if playing and my_turn and my_lore + my_q >= 20 else None
    not_inked = bool(playing and my_turn and not snap.get("hasInkedThisTurn")
                     and any(defs.get(c)["inkable"] for c in hand))

    expect = None
    if opp_list is not None and playing:
        ink_next = len(op.get("inkwell") or []) + (1 if hand_count else 0)
        rows = []
        for cid, u in unseen.items():
            d = defs.get(cid)
            if u <= 0 or d["cost"] > ink_next or pool <= 0:
                continue
            p = 1 - comb(pool - u, hand_count) / comb(pool, hand_count) if hand_count else 0.0
            rows.append({"id": cid, "name": d["name"], "cost": d["cost"], "unseen": u, "p_in_hand": round(p, 3)})
        rows.sort(key=lambda r: (-r["p_in_hand"], -r["cost"], r["name"]))
        expect = {"ink": ink_next, "hand": hand_count, "deck": opp_deck, "cards": rows[:6]}

    return {"me": me, "opp": opp, "opp_deck": opp_deck, "my_deck": my_deck if my_list else None,
            "sim_turn": sim_turn(snap) if snap.get("status") == "playing" else 0,
            "tools": {"my_lethal": my_lethal, "opp_lethal": opp_lethal, "not_inked": not_inked, "expect": expect}}

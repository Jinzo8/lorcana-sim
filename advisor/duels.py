"""duels.ink game snapshots -> advisor state (advisor/state.py format), and .replay.gz files.

duels.ink sends (and records in replays) a per-player view of the game: one snapshot object, then
JSON-Patch frames that update it. Mapped from a real replay (duels-replay-v1, Dec 2026). Key fields:

  viewingAs / currentPlayer / firstPlayer   player ids 1 and 2
  turnNumber      counts each player's turns separately: the first player's turn N and the
                  second player's turn N+1 make up one round (sim turn = 2N-1 / 2N-2)
  status          "mulligan" | "playing" | "finished"; winner = player id
  hasInkedThisTurn
  myPlayer        hand (full card objects), field, items, inkwell ({hidden, exerted} or, for ink
                  added this turn, {hidden: false, card: {..., exerted}}), discard,
                  lore, inkDrops, deckCount, deckOrder (our remaining deck, bottom first: a draw takes the last)
  opponent        handCount, deckCount, field, items, inkwell, discard, lore, inkDrops
  field card      id ("14-206"), fullName, cost/strength/willpower/lore, abilities
                  ([{"ability": "Shift", "value": 2}, ...]), instanceId, damage, exerted,
                  justPlayed (= still drying), cardsUnder, hasQuestedThisTurn
  pendingPrompts  choices waiting on a player (targets, trigger order, may-abilities)
"""
import gzip
import json
import re

from lorcana.cards import CARDS, REPRINTS

KEYWORDS = {"bodyguard": "bodyguard", "evasive": "evasive", "rush": "rush", "ward": "ward",
            "support": "support", "reckless": "reckless", "alert": "alert"}


def card_id(c):
    """Card id from a duels.ink card object: replays use "id", the live game socket "definitionId";
    inkwell and under-card entries may wrap the card as {"card": {...}}."""
    if isinstance(c, dict) and isinstance(c.get("card"), dict):
        c = c["card"]
    if not isinstance(c, dict):
        return c if isinstance(c, str) else None
    return c.get("id") or c.get("definitionId")


_FULL = {}


def alias_by_name(cid, c):
    """A printing the sim doesn't list (an enchanted or promo id such as 14-238) whose full name matches a card
    it does know ("Marie - Caught in the Act" = 14-187): register it as a reprint and return the known id."""
    if not _FULL:
        for k, d in CARDS.items():
            _FULL.setdefault(d.full_name.lower(), k)
    name = ""
    if isinstance(c, dict):
        name = c.get("fullName") or (f"{c['name']} - {c['title']}" if c.get("name") and c.get("title") else c.get("name"))
    name = (name or "").strip().lower()
    known = _FULL.get(name)
    if known and known != cid:
        REPRINTS[cid] = REPRINTS.get(known, known)
        from lorcana.cards import ALIASES
        ALIASES.setdefault(cid, ALIASES.get(known, known))
        return known
    return None


# duels.ink appliedEffects that last past the current action: the sim's temporary keyword or flag
_EFFECTS = {"Rush": "kw:rush", "Evasive": "kw:evasive", "Ward": "kw:ward", "Bodyguard": "kw:bodyguard",
            "Reckless": "kw:reckless", "Alert": "kw:alert", "Support": "kw:support",
            "Challenger": "kw:challenger", "Resist": "kw:resist", "can_challenge_ready": "challenge_ready",
            "cannot_quest": "cant_quest", "cannot_challenge": "cant_challenge"}


def card_def(c):
    """Stats for a card the sim doesn't implement, from a duels.ink card object."""
    d = {"name": c.get("fullName") or c.get("name") or card_id(c), "type": c.get("type", "character"),
         "cost": c.get("cost") or 0, "inkable": c.get("inkable", True), "strength": c.get("strength") or 0,
         "willpower": c.get("willpower") or 0, "lore": c.get("lore") or 0, "colors": c.get("colors") or ["amber"],
         "classifications": c.get("subtypes") or []}
    for a in c.get("abilities") or []:
        k = str(a.get("ability", "")).lower()
        if k in KEYWORDS:
            d[KEYWORDS[k]] = True
        elif k in ("challenger", "resist"):
            d[k] = a.get("value") or 0
        elif k == "shift" and a.get("shiftCostType", "ink") == "ink":
            d["shift"] = a.get("value")
        elif k == "singer":
            d["singer"] = a.get("value")
    if d["type"] == "action" and "Song" in (c.get("subtypes") or []):
        d["song"] = True
    return d


def sim_turn(snap):
    """duels.ink turnNumber -> the sim's turn counter (both players' turns). Replays carry the counted turn
    (replay_steps): turnNumber counts rounds in some replays and single turns in others."""
    if snap.get("_simTurn"):
        return snap["_simTurn"]
    n = snap.get("turnNumber") or 1
    first = snap.get("firstPlayer") or 1
    cur = snap.get("currentPlayer") or first
    return 2 * n - 1 if cur == first else 2 * (n - 1)


def to_state(snap):
    """Map a duels.ink snapshot to the advisor format. Our seat is index 0 in the sim when we're player 1."""
    me_id = snap.get("viewingAs") or 1
    opp_id = 2 if me_id == 1 else 1
    idx = {me_id: 0, opp_id: 1} if me_id == 1 else {me_id: 1, opp_id: 0}
    me = idx[me_id]
    defs = {}

    def note(c):
        cid = card_id(c)
        if isinstance(c, dict) and isinstance(c.get("card"), dict):
            c = c["card"]
        if cid and cid not in CARDS and cid not in REPRINTS and cid not in defs:
            if alias_by_name(cid, c):
                return cid
            defs[cid] = card_def(c)
        return cid

    def hand_card(c):
        return {"id": note(c), "ref": c.get("instanceId")}

    def field_card(c):
        out = {"id": note(c), "ref": c.get("instanceId"), "exerted": bool(c.get("exerted")),
               "damage": c.get("damage") or 0, "dry": not c.get("justPlayed", False),
               "under": [note(u) for u in c.get("cardsUnder") or [] if card_id(u)],
               # this turn's strength changes, e.g. Support's +N (also on opposing characters)
               "str_mod": sum(e.get("value") or 0 for e in c.get("appliedEffects") or []
                              if e.get("type") == "strength_modifier")}
        if c.get("locationInstanceId"):
            out["at"] = c["locationInstanceId"]          # the location this character is at
        # granted keywords and flags from other cards' effects (Demona gives Rush and Evasive);
        # permanent ones come from cards in play, which the sim applies itself
        eff = []
        for e in c.get("appliedEffects") or []:
            key = _EFFECTS.get(e.get("type"))
            dur = e.get("duration")
            if key and dur in ("until_end_of_turn", "until_start_of_next_turn"):
                until = idx.get(e.get("expiresForPlayer")) if dur == "until_start_of_next_turn" else None
                eff.append({"key": key, "value": e.get("value") or 1, "until": until})
        if eff:
            out["effects"] = eff
        return out

    def ink(p):
        well = p.get("inkwell") or []
        # face-down ink is {"hidden": true, "exerted": ...}; ink added this turn is {"hidden": false, "card": {...}}
        ex = lambda i: i.get("exerted", (i.get("card") or {}).get("exerted", False))
        return {"inkwell_count": len(well), "ink_ready": sum(1 for i in well if not ex(i))}

    def discard(p):
        return [note(c) for c in p.get("discard") or [] if card_id(c)]

    current = snap.get("currentPlayer")
    inked = bool(snap.get("hasInkedThisTurn"))
    mp, op = snap.get("myPlayer") or {}, snap.get("opponent") or {}
    mine = {"lore": mp.get("lore", 0), "inked": inked and current == me_id, "ink_drops": mp.get("inkDrops", 0),
            "hand": [hand_card(c) for c in mp.get("hand") or []],
            "deck_count": mp.get("deckCount", 0),
            "play": [field_card(c) for c in mp.get("field") or [] if c.get("type") in ("character", "location", None)]
            + [field_card(c) for c in mp.get("items") or [] if card_id(c)],
            "discard": discard(mp), **ink(mp)}
    if "hand" not in mp and "handCount" in mp:
        # spectating: neither hand is visible, only its size
        del mine["hand"]
        mine["hand_count"] = mp.get("handCount", 0)
    # characters the player whose turn it is has played this turn (a shifted one shows as justPlayed too), for
    # "if you've played 2+ characters this turn" (Judy Hopps - Always Vigilant, Day Camp Instructor)
    played = lambda pp: sum(1 for c in pp.get("field") or [] if c.get("type") in ("character", None) and c.get("justPlayed"))
    if current == me_id:
        mine["chars_played"] = played(mp)
    if mp.get("deckOrder"):
        # exact remaining deck: duels.ink lists it bottom first (a draw removes the last entry)
        mine["deck"] = list(reversed(mp["deckOrder"]))
    theirs = {"lore": op.get("lore", 0), "inked": inked and current == opp_id, "ink_drops": op.get("inkDrops", 0),
              "hand_count": op.get("handCount", 0), "deck_count": op.get("deckCount", 0),
              "play": [field_card(c) for c in op.get("field") or [] if c.get("type") in ("character", "location", None)]
            + [field_card(c) for c in op.get("items") or [] if card_id(c)],
              "discard": discard(op), **ink(op)}
    if current == opp_id:
        theirs["chars_played"] = played(op)
    # cards put into each discard this turn (The Leviathan, Milo Thatch's PRACTICAL KNOWLEDGE)
    gate = (snap.get("turnGateState") or {}).get("cardsPutIntoDiscardThisTurn") or {}
    for pid, side in ((me_id, mine), (opp_id, theirs)):
        if gate.get(str(pid)):
            side["discarded_turn"] = int(gate[str(pid)])
    for pid, side in ((me_id, mine), (opp_id, theirs)):
        d = (snap.get("_discounts") or {}).get(str(pid))
        if d:
            side["discounts"] = list(d)
    if current == me_id:
        shown = shown_discount(snap)
        if shown is not None:
            had = sum(mine.get("discounts") or [])
            if shown > had:
                mine["discounts"] = list(mine.get("discounts") or []) + [shown - had]
            elif shown < had:
                mine["discounts"] = [shown] if shown else []
            if not mine.get("discounts"):
                mine.pop("discounts", None)
    players = [None, None]
    players[idx[me_id]] = mine
    players[idx[opp_id]] = theirs
    status = snap.get("status")
    ms = snap.get("mulliganState") or {}
    phase = "main"
    if status == "mulligan":
        phase = "mulligan" if (ms.get("currentMulliganPlayer") == me_id and not ms.get("myDone")) else "wait"
    elif status == "finished":
        phase = "finished"
    prompts = [p for p in snap.get("pendingPrompts") or [] if p.get("player") == me_id]
    state = {"me": me, "active": idx.get(current, me),
             "first": idx.get(snap.get("_firstPlayer") or snap.get("firstPlayer"), 0),
             "turn": sim_turn(snap), "phase": phase, "players": players, "cards": defs,
             "game_id": snap.get("id")}
    if prompts:
        state["prompt"] = {"type": prompts[0].get("type"), "message": prompts[0].get("message"),
                           "source": prompts[0].get("sourceAbility")}
    if snap.get("pendingPrompts"):
        state["prompt_any"] = True       # a choice is open, possibly the other player's (hidden from us)
    if snap.get("winner") is not None:
        state["winner"] = idx.get(snap["winner"])
    colors = (snap.get("mulliganInks") or {}).get("opponentInks")
    if colors:
        state["opp_colors"] = colors
    return state


# ---------------------------------------------------------------- replays
# "you pay N less for the next character you play this turn" isn't in a live snapshot: follow it from each
# snapshot's lastAction, per game (replays get it from their log lines in replay_steps instead)
_ON_ACTIVATE = {"9-21": 1, "9-32": 1, "12-11": 1}      # Pluto, Lantern, Hamm: {E} abilities
_ON_PLAY = {"11-29": 2, "11-13": 1}                    # Akood et Emuti; Grandmother Willow (once a turn)
_ON_QUEST = {"14-13": 1}                               # Mr. Manchas
_WILLOW, _FUNZONE = "11-13", "10-34"                  # Duckburg - Funso's Funzone: questing here, 2 less


def _canon_id(cid):
    if not isinstance(cid, str):
        return cid
    from advisor.state import canonical
    from lorcana.cards import canon
    try:
        return canon(canonical(cid))
    except Exception:
        return cid


_NEED = re.compile(r"Need (\d+) ink")


def shown_discount(snap):
    """The pending "next character costs N less" that duels.ink itself shows on our turn, or None if it shows nothing.

    duels.ink marks each hand card it can't play with "Need N ink", N the cost after every reduction. A pending
    next-character discount (Pluto - Friendly Pooch's GOOD DOG, Hamm, Lantern, Grandmother Willow) lowers every
    character alike, so it is the smallest printed-cost-minus-N over those characters. In a played game the snapshot
    carries no lastAction, so LiveDiscounts never saw an activated ability (2026-12-11: Pluto's GOOD DOG used, 1 ink
    left, the overlay offered Mickey Mouse - Best in Town for 1 and missed Grandmother Willow for 1, then Mickey free)."""
    cards = ((snap.get("availableActions") or {}).get("cards")) or {}
    hand = {c.get("instanceId"): c for c in (snap.get("myPlayer") or {}).get("hand") or [] if isinstance(c, dict)}
    gaps = []
    for ref, info in cards.items():
        c = hand.get(ref)
        if c is None or not isinstance(info, dict):
            continue
        m = _NEED.fullmatch(str(info.get("playBlockedReason") or "").strip())
        d = CARDS.get(_canon_id(card_id(c)))
        if m is None or d is None or d.type != "character":
            continue
        gaps.append(max(0, d.cost - int(m.group(1))))
    return min(gaps) if gaps else None


class LiveDiscounts:
    """Pending next-character discounts for one game, fed every snapshot in order.

    Mirrors the sim: discounts sum onto the next character played, then clear; they end with the turn; each
    Grandmother Willow gives 1 at the start of its owner's turn, or when played if that turn hasn't had it."""

    def __init__(self):
        self.disc = {}            # player id -> [n, ...]
        self.cur = None
        self.version = None
        self.willow = set()       # Willow instances that gave their discount this turn

    def _side(self, snap, pid):
        me = snap.get("viewingAs") or 1
        return (snap.get("myPlayer") if pid == me else snap.get("opponent")) or {}

    def _field(self, snap, pid):
        return [c for c in self._side(snap, pid).get("field") or [] if isinstance(c, dict)]

    def update(self, snap):
        """Returns {str(player id): [n, ...]} after this snapshot (also left in snap["_discounts"])."""
        if not isinstance(snap, dict):
            return {}
        v = snap.get("stateVersion")
        # the same snapshot can come twice (advise and log); an older one late: neither moves the game on
        fresh = not (isinstance(v, int) and isinstance(self.version, int) and v <= self.version)
        if fresh:
            self.version = v
        cur = snap.get("currentPlayer")
        if not fresh:
            cur = self.cur
        if snap.get("status") == "playing" and cur and cur != self.cur:
            self.disc, self.willow, self.cur = {}, set(), cur
            for c in self._field(snap, cur):
                if _canon_id(card_id(c)) == _WILLOW:
                    self.willow.add(c.get("instanceId"))
                    self.disc.setdefault(cur, []).append(1)
        la = snap.get("lastAction") if fresh else None
        if isinstance(la, dict) and la.get("player") == cur:
            kind, cid = la.get("type"), _canon_id(la.get("cardId"))
            pid = la.get("player")
            if kind == "PLAY_CARD":
                d = CARDS.get(cid)
                if d is not None and d.type == "character":
                    self.disc.pop(pid, None)            # spent on this character
                n = _ON_PLAY.get(cid)
                if cid == _WILLOW:
                    ref = la.get("cardInstanceId")
                    n = None if ref in self.willow else 1
                    self.willow.add(ref)
                if n:
                    self.disc.setdefault(pid, []).append(n)
            elif kind == "ACTIVATE_ABILITY" and cid in _ON_ACTIVATE:
                self.disc.setdefault(pid, []).append(_ON_ACTIVATE[cid])
            elif kind == "QUEST":
                n = _ON_QUEST.get(cid, 0)
                at = next((c.get("locationInstanceId") for c in self._field(snap, pid)
                           if c.get("instanceId") == la.get("cardInstanceId")), None)
                if at and any(c.get("instanceId") == at and _canon_id(card_id(c)) == _FUNZONE
                              for c in self._field(snap, pid)):
                    n += 2
                if n:
                    self.disc.setdefault(pid, []).append(n)
        out = {str(k): list(v) for k, v in self.disc.items() if v}
        snap.pop("_discounts", None)
        if out:
            snap["_discounts"] = out
        return out


_live_disc = {}


def track_discounts(snap):
    """LiveDiscounts for the game this snapshot belongs to (kept for the last 64 games)."""
    gid = snap.get("id") if isinstance(snap, dict) else None
    if gid is None:
        return {}
    t = _live_disc.pop(gid, None) or LiveDiscounts()
    _live_disc[gid] = t
    while len(_live_disc) > 64:
        _live_disc.pop(next(iter(_live_disc)))
    return t.update(snap)


def apply_patch(doc, ops):
    for op in ops:
        parts = [p.replace("~1", "/").replace("~0", "~") for p in op["path"].split("/")[1:]]
        o = doc
        for k in parts[:-1]:
            o = o[int(k)] if isinstance(o, list) else o.setdefault(k, {})
        last = parts[-1]
        if op["op"] == "remove":
            if isinstance(o, list):
                o.pop(int(last))
            else:
                o.pop(last, None)
        elif op["op"] == "add" and isinstance(o, list):
            if last == "-":
                o.append(op["value"])
            else:
                o.insert(int(last), op["value"])
        elif isinstance(o, list):
            o[int(last)] = op["value"]
        else:
            o[last] = op["value"]
    return doc


_DISCOUNT = re.compile(r"'s ([^']+?) you pay (\d+) less for the next character this turn")
_REDUCED = re.compile(r"\(cost \d+ → \d+, ([^)]*)\)")


def load_replay(path):
    opener = gzip.open if str(path).endswith(".gz") else open
    with opener(path, "rt", encoding="utf-8") as f:
        return json.load(f)


def replay_steps(replay):
    """Yield (frame or None, snapshot before frame, snapshot after frame, log lines of the frame)."""
    import copy
    snap = copy.deepcopy(replay["baseSnapshot"])
    logs = replay.get("logs") or []
    nlog = replay.get("baseSnapshotLogCount") or 0
    count = {"turn": 0, "cur": None, "first": None}

    def mark(s):
        # count turns ourselves: turnNumber counts rounds in some replays and turns in others, and the base
        # snapshot's firstPlayer is set before the coin toss
        if s.get("status") == "playing" and s.get("currentPlayer"):
            if count["first"] is None:
                count["first"] = s["currentPlayer"]
            if s["currentPlayer"] != count["cur"]:
                count["turn"] += 1
                count["cur"] = s["currentPlayer"]
        if count["turn"]:
            s["_simTurn"], s["_firstPlayer"] = count["turn"], count["first"]
        return s

    # "you pay N less for the next character this turn" (Grandmother Willow, Akood et Emuti) isn't in the
    # snapshot: follow it in the log, per player, until a play names it or the turn ends
    disc = {}

    def discounts(s, lines, new_turn):
        if new_turn:
            disc.clear()
        cur = s.get("currentPlayer")
        for line in lines:
            msg = line.get("message") or ""
            m = _DISCOUNT.search(msg)
            if m and cur:
                disc.setdefault(cur, []).append((m.group(1).strip(), int(m.group(2))))
            m = _REDUCED.search(msg)
            if m and cur in disc:
                used = {x.strip() for x in m.group(1).split(",")}
                disc[cur] = [x for x in disc[cur] if x[0] not in used]
        s.pop("_discounts", None)
        if any(disc.values()):
            s["_discounts"] = {str(k): [n for _, n in v] for k, v in disc.items() if v}

    mark(snap)
    for f in replay.get("frames") or []:
        before = copy.deepcopy(snap)
        apply_patch(snap, f.get("patch") or [])
        snap.pop("_simTurn", None)
        snap.pop("_firstPlayer", None)
        turn = count["turn"]
        mark(snap)
        upto = f.get("logCountAfter", nlog)
        discounts(snap, logs[nlog:upto], count["turn"] != turn)
        yield f, before, copy.deepcopy(snap), logs[nlog:upto]
        nlog = upto

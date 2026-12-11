"""Turn human games (overlay live logs, duels.ink replays) into one clean dataset, and check it in the sim.

    python tools/human_games.py                                   # data/live-games + data/replays -> data/human/
    python tools/human_games.py --live data/live-games --replays data/replays --out data/human
    python tools/human_games.py --no-sim                          # skip the sim check (faster)

Writes, under --out:
  games.jsonl      one "human-game/v1" record per game (players, decks seen, first player, winner, quality)
  decisions.jsonl  one line per move: the position before it (advisor state format, see advisor/state.py),
                   the move, who made it, and what happened when the sim made the same move
  report.md        how much usable data there is, and every place the sim disagrees with duels.ink

Sources:
  live logs  data/live-games/*.jsonl written by advisor/server.py (docs/live-game-logs.md). Files of the same
             duels.ink game (page reloads, spectating) are merged. Own games on duels.ink carry the exact move in
             state._meta.lastAction; spectated games don't, so their moves are worked out from snapshot diffs.
  replays    duels.ink .replay.gz / .json files (advisor/duels.py): every move of both players, from one seat.

The sim check builds the position before each exact move (advisor.state.build_game), makes the same move,
and compares lore, boards, inkwells and discards with the position duels.ink showed after it:
  ok         the sim ends up where duels.ink did
  diverged   the move is legal in the sim, but the result differs (a rules gap, a choice made differently
             inside an ability, or two moves logged as one)
  illegal    the sim doesn't allow this move here (a rules or mapping bug, or a card the sim doesn't know)
  unmatched  the card or target could not be found in the sim position
  skipped    not checked (turn ends draw random cards; moves worked out from diffs are not exact; moves that
             name no card, and lobby actions such as choosing who goes first)
"""
import argparse
import glob
import gzip
import hashlib
import json
import os
import re
import sys
from collections import Counter, defaultdict

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

SCHEMA = "human-game/v1"
GAME_RE = re.compile(r"/(game|spectate)/([0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12})")

# duels.ink action types -> sim action kinds
KINDS = {"ADD_TO_INK": "ink", "PLAY_CARD": "play", "QUEST": "quest", "CHALLENGE": "challenge", "ATTACK": "challenge",
         "END_TURN": "end", "SING": "sing", "SHIFT": "shift", "BOOST": "boost",
         "ACTIVATE_ABILITY": "ability", "MOVE_TO_LOCATION": "move", "MULLIGAN": "mulligan"}
HAND_MOVES = ("ink", "play", "shift", "sing")
GAME_MOVES = HAND_MOVES + ("quest", "challenge", "boost", "ability", "move")
# the log line a move writes, for moves whose replay frame doesn't name the card
LOG_TYPES = {"play": ("CARD_PLAYED",), "ability": ("ABILITY_ACTIVATED",), "boost": ("CARD_BOOSTED",),
             "quest": ("CARD_QUEST",), "ink": ("CARD_INKED",)}


def short_hash(s):
    return hashlib.sha1(s.encode("utf-8")).hexdigest()[:8] if s else None


def sim_unknown(states):
    """Card ids the overlay sent definitions for (it didn't know them) that the sim doesn't know either."""
    from advisor.state import STANDINS
    from lorcana.cards import CARDS
    ids = {c for s in states for c in (s.get("cards") or {})}
    return sorted(c for c in ids if canon(c) not in CARDS or STANDINS.get(canon(c)) in ("unknown", "vanilla"))


def canon(cid):
    """One id per card: reprints and alternate printings map to the printing the sim implements."""
    from advisor.state import canonical
    from lorcana.cards import canon as sim_canon
    return sim_canon(canonical(cid)) if isinstance(cid, str) else cid


# --------------------------------------------------------------------------- reading live logs
def read_jsonl(path):
    out = []
    with open(path, encoding="utf-8", errors="replace") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            try:
                out.append(json.loads(line))
            except json.JSONDecodeError:
                pass
    return out


def live_game_key(path, recs):
    """(game id, page kind, focus name) for a live log file."""
    url = next((r.get("url") for r in recs if r.get("type") == "start" and r.get("url")), "") or ""
    m = GAME_RE.search(url)
    focus = None
    fm = re.search(r"[?&]focus=([^&]+)", url)
    if fm:
        focus = fm.group(1)
    if m:
        return m.group(2), m.group(1), focus
    for r in recs:
        gid = ((r.get("state") or {}).get("_meta") or {}).get("gameId")
        if gid:
            return gid, "game", focus
    return "file:" + os.path.basename(path), None, focus


def group_live(paths):
    """{game id: {"files", "kind", "focus", "source", "records" (sorted by time)}}."""
    games = {}
    for path in sorted(paths):
        recs = read_jsonl(path)
        if not recs:
            continue
        gid, kind, focus = live_game_key(path, recs)
        source = next((r.get("source") for r in recs if r.get("type") == "start"), None)
        g = games.setdefault(gid, {"files": [], "kind": kind, "focus": focus, "sources": set(), "records": []})
        g["files"].append(os.path.basename(path))
        g["sources"].add(source)
        g["focus"] = g["focus"] or focus
        g["records"].extend(recs)
    for g in games.values():
        g["records"].sort(key=lambda r: r.get("t", 0))
    return games


def result_seat(rec, sources):
    """The winning seat from a 'result' record. The duels.ink reader logs the seat (0/1); the generic reader
    logs duels.ink's player id (1/2), which is seat + 1 (advisor/duels.py maps player 1 to seat 0)."""
    w = rec.get("winner")
    if w is None:
        return None
    if any(str(src).startswith("duels.ink") for src in sources if src):
        return w if w in (0, 1) else None
    return w - 1 if w in (1, 2) else None


def end_reason(msg):
    msg = (msg or "").lower()
    if "conced" in msg:
        return "concede"
    if "lore" in msg:
        return "lore"
    if "deck" in msg:
        return "deck_out"
    return None


# --------------------------------------------------------------------------- cards seen
def _ids(zone):
    for x in zone or []:
        cid = x.get("id") if isinstance(x, dict) else x
        if isinstance(cid, str):
            yield cid


def seen_cards(state):
    """{seat: {ref or (zone,i): card id}} for every face-up card in a state."""
    out = [{}, {}]
    for p, ps in enumerate(state.get("players") or []):
        for zone in ("hand", "play", "discard", "inkwell"):
            z = ps.get(zone)
            if not isinstance(z, list):
                continue
            for i, x in enumerate(z):
                cid = x.get("id") if isinstance(x, dict) else x
                if not isinstance(cid, str):
                    continue
                ref = x.get("ref") if isinstance(x, dict) else None
                out[p][ref or (zone, i, cid)] = cid
                if isinstance(x, dict):
                    for j, u in enumerate(x.get("under") or []):
                        uid = u.get("id") if isinstance(u, dict) else u
                        if isinstance(uid, str):
                            out[p][(ref, "under", j)] = uid
    return out


def deck_label(card_ids):
    """Best-matching known decklist for the distinct cards a player showed, with '?' when unsure."""
    from lorcana.decks import DECKS
    distinct = {canon(c) for c in card_ids}
    if len(distinct) < 4:
        return None
    best, best_n = None, 0
    for name, d in DECKS.items():
        n = len(distinct & {canon(c) for c in d})
        if n > best_n:
            best, best_n = name, n
    if best_n == len(distinct):
        return best
    if best_n >= 0.75 * len(distinct):
        return best + "?"
    return None


# --------------------------------------------------------------------------- actions
def action_from_duels(a):
    """Normalise a duels.ink action record (live _meta.lastAction, or a replay frame's action)."""
    t = a.get("type") or a.get("actionType") or ""
    kind = KINDS.get(t, t.lower())
    seat = a["player"] - 1 if a.get("player") in (1, 2) else None
    cards, refs, names = [], [], []

    def add(cid, ref, name):
        cards.append(cid)
        refs.append(ref)
        names.append(name)

    if kind == "challenge" and (a.get("attackerCardId") or a.get("attackerInstanceId")):
        add(a.get("attackerCardId"), a.get("attackerInstanceId"), a.get("attackerName"))
        add(a.get("defenderCardId"), a.get("defenderInstanceId"), a.get("defenderName"))
    elif kind == "move":
        add(a.get("characterCardId"), a.get("characterInstanceId"), a.get("characterName"))
        add(a.get("locationCardId"), a.get("locationInstanceId"), a.get("locationName"))
    elif a.get("cardId") or a.get("cardInstanceId"):
        add(a.get("cardId"), a.get("cardInstanceId"), a.get("cardName"))
    out = {"kind": kind, "seat": seat, "cards": cards, "refs": refs, "names": names, "source": "duels"}
    if isinstance(a.get("singers"), list) and a["singers"]:
        # a song sung instead of paid for: the characters that exerted to sing it (instance ids and names only)
        out["singers"] = [x.get("instanceId") for x in a["singers"] if isinstance(x, dict)]
        out["singer_names"] = [x.get("cardName") for x in a["singers"] if isinstance(x, dict)]
    extra = {k: a[k] for k in ("loreGained", "damageToDefender", "damageToAttacker", "defenderBanished",
                                 "attackerBanished", "abilityName", "cardType", "source") if k in a}
    if extra:
        out["detail"] = {("from" if k == "source" else k): v for k, v in extra.items()}
    return out


def _by_ref(ps, zone):
    z = ps.get(zone)
    if not isinstance(z, list):
        return {}
    return {x.get("ref"): x for x in z if isinstance(x, dict) and x.get("ref")}


def infer_actions(before, after):
    """Moves worked out from two consecutive snapshots of the same game (no exact move logged).
    Returns a list of actions (possibly several, possibly empty)."""
    acts = []
    a = before.get("active")
    if a not in (0, 1):
        return acts
    pb, pa = before["players"][a], after["players"][a]
    ob, oa = before["players"][1 - a], after["players"][1 - a]
    play_b, play_a = _by_ref(pb, "play"), _by_ref(pa, "play")
    hand_b = _by_ref(pb, "hand")

    def act(kind, cards=(), refs=()):
        return {"kind": kind, "seat": a, "cards": list(cards), "refs": list(refs), "source": "inferred"}

    def ink_n(ps):
        return len(ps["inkwell"]) if isinstance(ps.get("inkwell"), list) else int(ps.get("inkwell_count", 0) or 0)

    if ink_n(pa) == ink_n(pb) + 1:
        hand_a = _by_ref(pa, "hand")
        gone = [r for r in hand_b if r not in hand_a and r not in play_a]
        well_new = [x for r, x in _by_ref(pa, "inkwell").items() if r not in _by_ref(pb, "inkwell")]
        if well_new:
            acts.append(act("ink", [well_new[0].get("id")], [well_new[0].get("ref")]))
        elif len(gone) == 1:
            acts.append(act("ink", [hand_b[gone[0]].get("id")], gone))
        else:
            acts.append(act("ink"))
    for r, x in play_a.items():
        if r not in play_b:
            acts.append(act("shift" if x.get("under") else "play", [x.get("id")], [r]))
    disc_new = Counter(_ids(pa.get("discard"))) - Counter(_ids(pb.get("discard")))
    for cid in disc_new:
        # an action/song played from hand goes straight to the discard
        if any(x.get("id") == cid for x in hand_b.values()) or not hand_b:
            from lorcana.cards import CARDS
            d = CARDS.get(canon(cid))
            if d is not None and d.type == "action":
                acts.append(act("play", [cid], []))
    lore_gain = pa.get("lore", 0) - pb.get("lore", 0)
    newly_exerted = [r for r, x in play_a.items() if r in play_b and x.get("exerted") and not play_b[r].get("exerted")]
    opp_b, opp_a = _by_ref(ob, "play"), _by_ref(oa, "play")
    hurt = [r for r, x in opp_b.items() if r not in opp_a or (opp_a[r].get("damage", 0) > x.get("damage", 0))]
    # a newly exerted character that took damage (or died) next to a hurt opponent challenged; the rest quested
    hurt_self = [r for r, x in play_b.items() if r not in play_a or play_a[r].get("damage", 0) > x.get("damage", 0)]
    attackers = [r for r in newly_exerted + [r for r in hurt_self if r not in play_a and not play_b[r].get("exerted")]
                 if r in hurt_self] if hurt else []
    if hurt and not attackers and len(newly_exerted) == 1 and lore_gain <= 0:
        attackers = list(newly_exerted)
    for r, t in zip(attackers, hurt):
        acts.append(act("challenge", [play_b[r].get("id"), opp_b[t].get("id")], [r, t]))
    if lore_gain > 0:
        for r in newly_exerted:
            if r not in attackers:
                acts.append(act("quest", [play_b[r].get("id")], [r]))
    if after.get("active") != a and after.get("active") in (0, 1):
        acts.append(act("end"))
    return acts


# --------------------------------------------------------------------------- sim check
_POLICY = None


def _policies(seed):
    from lorcana.ai import GreedyPolicy
    # LORCANA_REPLAY_FEAT=search_targets,may_rollout checks a policy feature against the human moves
    feat = tuple(x for x in os.environ.get("LORCANA_REPLAY_FEAT", "").split(",") if x)
    return [GreedyPolicy(seed, feat=feat), GreedyPolicy(seed + 1, feat=feat)]


HIDDEN = "?"


def sim_view(g, hidden=frozenset()):
    """What the check compares, read off a sim game: per seat lore, board, inkwell size, discard.
    Cards in `hidden` (uids the sim only guessed: an unknown deck or hand) show as "?" in the discard."""
    out = {}
    for p in (0, 1):
        pl = g.players[p]
        out[f"seat{p}.lore"] = pl.lore
        out[f"seat{p}.play"] = Counter(_card_key(g.c(u).def_id, g.c(u).exerted, g.c(u).damage) for u in pl.play)
        out[f"seat{p}.inkwell"] = len(pl.inkwell)
        out[f"seat{p}.discard"] = Counter(HIDDEN if u in hidden else canon(g.c(u).def_id) for u in pl.discard)
    return out


def _wild_equal(s, d):
    """Sim change s and duels change d of a card zone, where each "?" in s (a card the sim guessed, e.g. milled
    from a deck whose order we don't know) may stand for any one card duels.ink shows."""
    if not isinstance(s, tuple) or not isinstance(d, tuple):
        return False
    sa, da = Counter(s[0]), Counter(d[0])
    wild = sa.pop(HIDDEN, 0)
    if not wild or s[1] != d[1]:
        return False
    return not (sa - da) and sum((da - sa).values()) == wild


def state_view(state):
    """The same, read off a logged state (advisor format). Fields the state doesn't have are left out."""
    out = {}
    for p, ps in enumerate(state["players"]):
        out[f"seat{p}.lore"] = int(ps.get("lore", 0) or 0)
        out[f"seat{p}.play"] = Counter(_card_key(x.get("id"), x.get("exerted"), x.get("damage"))
                                       for x in ps.get("play") or [] if isinstance(x, dict))
        out[f"seat{p}.inkwell"] = len(ps["inkwell"]) if isinstance(ps.get("inkwell"), list) \
            else int(ps.get("inkwell_count", 0) or 0)
        if isinstance(ps.get("discard"), list):
            out[f"seat{p}.discard"] = Counter(canon(c) for c in _ids(ps["discard"]))
    return out


def _card_key(cid, exerted, damage):
    k = canon(cid) + ("(ex)" if exerted else "")
    return k + (f"/{int(damage)}" if damage else "")


def _delta(a, b):
    """Change from view a to view b, per field: a number, or (added, removed) lists for card zones."""
    out = {}
    for k in b:
        if k not in a:
            continue
        if isinstance(b[k], Counter):
            add, rem = b[k] - a[k], a[k] - b[k]
            if add or rem:
                out[k] = (sorted(add.elements()), sorted(rem.elements()))
        elif b[k] != a[k]:
            out[k] = b[k] - a[k]
    return out


def _fmt_change(v):
    if v is None:
        return "nothing"
    if isinstance(v, tuple):
        add, rem = v
        return " ".join([f"+{x}" for x in add] + [f"-{x}" for x in rem]) or "nothing"
    return f"{v:+d}"


def compare_move(sim_before, sim_after, before, after):
    """How the sim's change from the move differs from duels.ink's change, as short strings.
    Comparing changes (not whole positions) keeps a mapping problem in the position from showing up
    on every later move."""
    ds, dd = _delta(sim_before, sim_after), _delta(state_view(before), state_view(after))
    keys = [k for k in state_view(after) if k in sim_after]
    diffs = []
    for k in keys:
        if ds.get(k) != dd.get(k) and not _wild_equal(ds.get(k), dd.get(k)):
            diffs.append(f"{k} sim {_fmt_change(ds.get(k))}, duels {_fmt_change(dd.get(k))}")
    return diffs


def mapping_problems(g, state):
    """Where the sim position built from a logged state already differs from it (before any move)."""
    sv, dv = sim_view(g), state_view(state)
    out = []
    for k in dv:
        if k in sv and sv[k] != dv[k]:
            if isinstance(dv[k], Counter):
                out.append(f"{k} only in sim {sorted((sv[k] - dv[k]).elements())}, "
                           f"only in duels {sorted((dv[k] - sv[k]).elements())}")
            else:
                out.append(f"{k} sim {sv[k]}, duels {dv[k]}")
    return out


def _set_card(g, uid, cid, defs):
    """Turn a hidden card into a known one (the opponent's card that was just played or inked)."""
    from advisor.state import _ensure_card
    from lorcana.cards import card as cdef
    cid = _ensure_card(cid, defs, set())
    c = g.c(uid)
    c.def_id = canon(cid)
    c.d = cdef(c.def_id)


def sim_check(before, action, after, seed=0, capture=None):
    """(status, detail, mapping problems) for one exact move; see the module docstring.
    capture: a dict that, when the move is legal in the sim (ok or diverged), receives the sim position before
    the move ("game", untouched), the seat, the sim's legal actions and the one that matches the move ("action")."""
    from advisor.state import build_game
    from lorcana.engine import GameOver
    kind = action["kind"]
    if kind in ("end", "mulligan"):
        return "skipped", "turn end / mulligan", []
    if kind not in GAME_MOVES:
        return "skipped", "not a game move", []
    if not action["cards"] or not action["cards"][0]:
        return "skipped", "the log doesn't name the card", []
    if before.get("phase") not in (None, "main") or before.get("prompt") or before.get("prompt_any"):
        return "skipped", "position is waiting on a choice", []
    if after.get("prompt") or after.get("prompt_any"):
        return "skipped", "a choice from this move was still open in the next snapshot", []
    seat = action.get("seat")
    if seat != before.get("active"):
        return "unmatched", f"move by seat {seat} but seat {before.get('active')} is active", []
    defs = dict(before.get("cards") or {})
    defs.update(after.get("cards") or {})
    state = dict(before, cards=defs)
    try:
        g, refs, _ = build_game(state, _policies(seed), seed=seed)
    except Exception as e:   # a position the sim can't build is a mapping bug worth listing
        return "unmatched", f"build_game failed: {type(e).__name__}: {e}", []
    from advisor.state import STANDINS
    try:
        g.state_check()      # settle anything the position already implies, so it isn't blamed on the move
    except GameOver:
        return "skipped", "game already over in the sim position", []
    mapping = mapping_problems(g, before)
    # cards the sim had to guess: a deck whose order we don't know, and hidden hands
    hidden = set()
    for p in (0, 1):
        pl = g.players[p]
        if not (before["players"][p].get("deck")):
            hidden.update(pl.deck)
        hidden.update(u for u in pl.hand if u not in refs)
    sim_before = sim_view(g, hidden)
    unknown = [c for c in action["cards"] if c and STANDINS.get(canon(c)) == "unknown"]
    rev = {r: u for u, r in refs.items()}
    # One set of candidate sim cards per card in the move. A move with instance ids names one card each;
    # replays from duels.ink's API name only the card id, so every copy of it in the right zone is a
    # candidate and the copy whose result matches duels.ink is picked below.
    slots = []
    for i, cid in enumerate(action["cards"]):
        ref = action["refs"][i] if i < len(action["refs"]) else None
        u = rev.get(ref) if ref else None
        if u is not None:
            if i == 0 and kind in HAND_MOVES and g.c(u).zone == "hand":
                # the sim offers one move per card name in hand, on one of the copies
                same = canon(g.c(u).def_id)
                slots.append([u] + [x for x in g.players[seat].hand if x != u and canon(g.c(x).def_id) == same])
            else:
                slots.append([u])
            continue
        if i == 0 and kind in HAND_MOVES:
            hand = g.players[seat].hand
            same = [x for x in hand if x in refs and canon(g.c(x).def_id) == canon(cid)] if cid else []
            if same:
                slots.append(same[:1])   # copies in hand are interchangeable
                continue
            if not cid:
                return "unmatched", f"card ({ref}) not found", mapping
            # the card came from a hidden hand: put it in that hand
            hidden = [x for x in hand if x not in refs]
            if not hidden:
                return "unmatched", f"{cid} not in hand and no hidden card to stand in", mapping
            u = hidden[0]
            _set_card(g, u, cid, defs)
            refs[u] = ref or f"replay:{u}"
            slots.append([u])
            continue
        zone = g.players[seat].play if i == 0 else g.players[1 - seat].play + g.players[seat].play
        same = [x for x in zone if cid and canon(g.c(x).def_id) == canon(cid)]
        if not same:
            if i > 0 and kind not in ("challenge", "move"):
                continue          # a target or singer the check doesn't need
            return "unmatched", f"card {cid} ({ref}) not found", mapping
        slots.append(same)
    uids = [sl[0] for sl in slots]
    legal = g.legal_actions()
    want = {"ink": ("ink",), "play": ("play", "shift", "sing"), "shift": ("shift",), "sing": ("sing",),
            "quest": ("quest",), "challenge": ("challenge",), "boost": ("boost",),
            "ability": ("ability", "gen_ability"), "move": ("move",)}.get(kind, (kind,))
    cands = []
    for a in legal:
        if a[0] not in want or not slots or a[1] not in slots[0]:
            continue
        if kind in ("challenge", "move") and (len(a) < 3 or len(slots) < 2 or a[2] not in slots[1]):
            continue
        cands.append(a)
    if kind == "ability" and not cands:
        # an ability another card grants, which duels.ink logs on the character using it (Dumbo - Ninth Wonder's
        # MAKING HISTORY: "{E}, 1 {I}" on your other Evasive characters); the sim lists it on the granting card
        cands = [a for a in legal if a[0] in want]
    if kind == "ink" and not cands and uids:
        # the sim offers one ink action per card name; any copy in hand will do
        same = [a for a in legal if a[0] == "ink" and canon(g.c(a[1]).def_id) == canon(g.c(uids[0]).def_id)]
        cands = same
    if not cands:
        why = sorted({a[0] for a in legal if slots and len(a) > 1 and a[1] in slots[0]})
        unknown += [c for c in action["cards"] if c and STANDINS.get(canon(c)) == "unknown"]
        if unknown:
            return "unknown_card", f"{kind} {action['cards']} not legal; the sim has no stats for {sorted(set(unknown))}", mapping
        return "illegal", f"{kind} {action['cards']} not legal (sim allows {why or 'nothing'} with this card)", mapping
    # play vs shift vs sing: pick the one that matches what duels.ink shows afterwards
    best, best_diffs = None, None
    for a in cands[:12]:
        h = g.clone()
        try:
            h.do(a)
        except GameOver:
            pass
        except Exception as e:
            return "illegal", f"sim crashed on {a[0]}: {type(e).__name__}: {e}", mapping
        d = compare_move(sim_before, sim_view(h, hidden), before, after)
        if best_diffs is None or len(d) < len(best_diffs):
            best, best_diffs = a, d
        if not d:
            break
    if best_diffs:
        # the sim's AI made the choices inside the move (a mode, a target, a "may"); try the other answers to
        # the first two questions and keep the first that ends where duels.ink did
        # cards the log names besides the first (Circle of Life's character from the discard, the character
        # using a granted ability) are the likely answers
        hints = {canon(c) for c in action["cards"][1:] + action.get("chosen", []) if c}
        if kind == "ability" and slots and not any(a[1] in slots[0] for a in cands):
            hints.add(canon(action["cards"][0]))
        for a in cands[:3]:
            probe = []
            _run_scripted(g, a, {}, probe, hints)
            tries = [(sc, hints) for sc in [{}] + _alt_scripts(probe)] if hints else []
            tries += [(sc, ()) for sc in _alt_scripts(probe)]
            for script, hint in tries:
                h = _run_scripted(g, a, script, [], hint)
                if h is None:
                    continue
                d = compare_move(sim_before, sim_view(h, hidden), before, after)
                if len(d) < len(best_diffs):
                    best, best_diffs = a, d
                if not d:
                    if capture is not None:
                        capture.update(game=g, seat=seat, legal=legal, action=a)
                    return "ok", f"{a[0]} (other choice)", mapping
    if capture is not None:
        capture.update(game=g, seat=seat, legal=legal, action=best)
    if not best_diffs:
        return "ok", best[0], mapping
    return "diverged", "; ".join(best_diffs), mapping


class _Scripted:
    """A policy that answers the n-th question of the move from `script` ({n: option index, or True/False})
    and leaves the rest to the real policy; every question asked is appended to `log` as (kind, options)."""

    def __init__(self, base, script, log, hints=()):
        self.base, self.script, self.log, self.hints = base, script, log, hints

    def choose(self, g, p, kind, options, info):
        n = len(self.log)
        self.log.append((kind, options))
        pick = self.script.get(n)
        if isinstance(pick, bool) and isinstance(options, (list, tuple)) and pick in options \
                and all(isinstance(o, bool) for o in options):
            return pick      # a yes/no asked with [True, False] options (choices hoisted out of card code)
        if isinstance(options, (list, tuple)) and options:
            if isinstance(pick, int) and not isinstance(pick, bool) and pick < len(options):
                return options[pick]
            if pick is None and self.hints:
                for o in options:
                    if isinstance(o, int) and not isinstance(o, bool) and o in g.cards \
                            and canon(g.c(o).def_id) in self.hints:
                        return o
        elif isinstance(pick, bool):
            return pick
        return self.base.choose(g, p, kind, options, info)

    def decide(self, g, p, kind, default, info):
        n = len(self.log)
        self.log.append((kind, None))
        pick = self.script.get(n)
        return pick if isinstance(pick, bool) else default

    def __getattr__(self, k):
        return getattr(self.base, k)


def _run_scripted(g, action, script, log, hints=()):
    from lorcana.engine import GameOver
    h = g.clone()
    h.policies = [_Scripted(pol, script, log, hints) for pol in h.policies]
    try:
        h.do(action)
    except GameOver:
        pass
    except Exception:
        return None
    return h


def _alt_scripts(probe, limit=24):
    """Other answers to the first two questions the move asked."""
    def answers(opts):
        return list(range(min(len(opts), 8))) if isinstance(opts, (list, tuple)) and opts else [True, False]
    out = [{0: x} for x in answers(probe[0][1])] if probe else []
    if len(probe) > 1:
        out += [{1: y} for y in answers(probe[1][1])]
        out += [{0: x, 1: y} for x in answers(probe[0][1])[:4] for y in answers(probe[1][1])[:4]]
    return out[:limit]


# --------------------------------------------------------------------------- building records
def _drop_meta(state):
    return {k: v for k, v in state.items() if k != "_meta"}


def _same_state(a, b):
    return _drop_meta(a) == _drop_meta(b)


DECOY_RE = re.compile(r'"decoy-[0-9]')


def is_decoy_game(g):
    """Since 2026-12-08 duels.ink sends spectators decoy states (card ids like "decoy-498896618-3", turn numbers
    that jump around, no live updates). Such a game is not the real one, so it is left out of the dataset."""
    return any(r.get("type") == "decoy" or DECOY_RE.search(json.dumps(r)) for r in g["records"])


def add_live_discounts(snaps):
    """Pending "pay N less for the next character" discounts, which a logged state lacks: follow them from the
    raw duels.ink snapshots' lastAction (advisor.duels.LiveDiscounts) and put them on the states' players."""
    from advisor.duels import LiveDiscounts
    t = LiveDiscounts()
    for r in snaps:
        raw = r.get("duels")
        if not isinstance(raw, dict) or not raw.get("currentPlayer"):
            continue
        out = t.update(dict(raw))
        st = r["state"]
        if out and len(st.get("players") or []) == 2:
            st = r["state"] = dict(st, players=[dict(p) for p in st["players"]])
            for pid, d in out.items():
                st["players"][int(pid) - 1]["discounts"] = list(d)


# duels.ink game log entries that are bookkeeping, not something a player did or chose
MOVE_LOG_SKIP = {"TURN_START", "TURN_READY", "TURN_SET", "TURN_DRAW", "CARD_DRAWN", "GAME_START", "GAME_END",
                 "TIMER_STARTED", "TIMER_INCREMENT", "TIMER_PAUSED", "TIMER_RESUMED", "INITIAL_HAND"}


def move_log(entries):
    """duels.ink's own move log (the overlay's "moves" records, overlay 0.7.5+) in short form, or None.
    A spectator is sent the whole log, so it also covers the turns before the overlay joined the game.
    {"entries": n, "turns": [first, last], "first": seat that took turn 1, "mulligans": {seat: cards put back},
     "moves": [[turn, seat, entry type, [card ids]], ...]} in game order."""
    if not entries:
        return None
    es = sorted(entries, key=lambda e: (e.get("timestamp") or 0, e.get("id") or ""))
    seat = lambda e: e["player"] - 1 if e.get("player") in (1, 2) else None
    ids = lambda e: [r.get("id") or r.get("definitionId") or r.get("cardId") for r in e.get("cardRefs") or [] if isinstance(r, dict)]
    turns = [e["turnNumber"] for e in es if isinstance(e.get("turnNumber"), int)]
    first = next((seat(e) for e in es if e.get("type") == "TURN_START" and e.get("turnNumber") == 1), None)
    mull = {}
    for e in es:
        if e.get("type") == "MULLIGAN" and seat(e) is not None:
            m = re.search(r"mulliganed (\d+)", str(e.get("message") or ""))
            mull[str(seat(e))] = int(m.group(1)) if m else (0 if re.search(r"kept|keep", str(e.get("message") or ""), re.I) else None)
    moves = [[e.get("turnNumber"), seat(e), e["type"], [c for c in ids(e) if c]]
             for e in es if e.get("type") and e["type"] not in MOVE_LOG_SKIP]
    return {"entries": len(es), "turns": [min(turns), max(turns)] if turns else [None, None], "first": first,
            "mulligans": mull, "moves": moves}


def build_live_game(gid, g, sim=True):
    sources = {s for s in g["sources"] if s}
    snaps, results, pending_flags, info = [], [], 0, None
    move_entries, move_ids = [], set()
    for r in g["records"]:
        t = r.get("type")
        if t == "snapshot" and isinstance(r.get("state"), dict) and r["state"].get("players"):
            # the move that led to this snapshot: the old overlay put it in state._meta, newer ones log the raw
            # duels.ink snapshot, which carries it as lastAction (spectated games: the spectator's takenAction)
            r = dict(r, _la=(r["state"].get("_meta") or {}).get("lastAction") or (r.get("duels") or {}).get("lastAction"))
            if snaps and _same_state(snaps[-1]["state"], r["state"]) and r["_la"] == snaps[-1]["_la"]:
                continue
            snaps.append(r)
        elif t == "result":
            results.append(r)
        elif t == "flag":
            pending_flags += 1
        elif t == "players":
            info = r
        elif t == "moves":
            for e in r.get("entries") or []:
                if isinstance(e, dict) and e.get("id") and e["id"] not in move_ids:
                    move_ids.add(e["id"])
                    move_entries.append(e)
    if not snaps:
        return None, []
    add_live_discounts(snaps)
    states = [s["state"] for s in snaps]
    me = next((s.get("me") for s in states if s.get("me") in (0, 1)), 0)
    pov = "spectate" if g["kind"] == "spectate" else ("self" if g["kind"] == "game" else "unknown")

    # outcome
    winner, reason, conflict = None, None, False
    seats = [result_seat(r, sources) for r in results]
    seats = [s for s in seats if s is not None]
    meta_last = next((s.get("_meta") for s in reversed(states) if (s.get("_meta") or {}).get("ended")), None) or {}
    if meta_last.get("winner") in (0, 1):
        winner = meta_last["winner"]
    elif seats:
        winner = seats[-1]
    if len(set(seats)) > 1:
        conflict = True
    for s in reversed(states):
        reason = end_reason((s.get("_meta") or {}).get("message"))
        if reason:
            break
    if winner is not None and reason is None:
        lore = [p.get("lore", 0) for p in states[-1]["players"]]
        reason = "lore" if max(lore) >= 20 else None

    # cards seen
    seen = [{}, {}]
    for s in states:
        for p, d in enumerate(seen_cards(s)):
            seen[p].update(d)

    # decisions
    decisions, last_action = [], None
    has_exact = any(s["_la"] for s in snaps)
    for i in range(1, len(states)):
        before, after = states[i - 1], states[i]
        la = snaps[i]["_la"]
        if has_exact:
            if not la and decisions and decisions[-1]["action"]["source"] == "duels" and \
                    _same_state(after, decisions[-1]["state"]):
                # the position went back to where the last move started: that move was undone
                decisions.pop()
                last_action = None
                continue
            if not la or la == last_action:
                continue
            last_action = la
            acts = [action_from_duels(la)]
        else:
            if before.get("phase") != "main" or after.get("phase") != "main":
                continue
            acts = infer_actions(before, after)
        for a in acts:
            d = {"game_id": gid, "i": len(decisions), "turn": before.get("turn"), "seat": a["seat"],
                 "focus": a["seat"] == me, "state": _drop_meta(before), "action": a}
            if sim and a["source"] == "duels" and len(acts) == 1:
                d["sim_check"], d["sim_detail"], d["sim_mapping"] = sim_check(before, a, after, seed=len(decisions))
            else:
                d["sim_check"], d["sim_detail"] = "skipped", "move worked out from snapshots" if a["source"] == "inferred" else "not run"
            decisions.append(d)

    turns = [s.get("turn") for s in states if s.get("turn")]
    first_turn, last_turn = (min(turns), max(turns)) if turns else (None, None)
    first = next((s.get("first") for s in states if s.get("first") in (0, 1)), None)
    if first is None:
        t1 = next((s for s in states if s.get("turn") == 1 and s.get("active") in (0, 1)), None)
        first = t1["active"] if t1 else None
    unknown = sim_unknown(states)
    complete = bool(first_turn is not None and first_turn <= 2 and winner is not None)
    for d in decisions:
        if winner is not None and d["seat"] in (0, 1):
            d["won"] = d["seat"] == winner
    played_at = snaps[0].get("t")
    mlog = move_log(move_entries)
    if mlog:
        # cards a player inked or played before we started watching count as seen too: per card, the larger of
        # the copies seen in the snapshots and the copies the log has them ink or play (at most 4)
        for p in (0, 1):
            logged = Counter(cards[0] for _, q, kind, cards in mlog["moves"]
                             if q == p and kind in ("CARD_INKED", "CARD_PLAYED") and cards)
            have = Counter(seen[p].values())
            for cid, n in logged.items():
                for k in range(have[cid], min(n, 4)):
                    seen[p][("log", cid, k)] = cid
        if first is None:
            first = mlog.get("first")
    rec = {
        "schema": SCHEMA, "game_id": gid, "source": "live", "pov": pov,
        "files": g["files"], "readers": sorted(sources),
        "played_at": played_at,
        "queue": (info or {}).get("queue"), "average_elo": (info or {}).get("average_elo"),
        "players": [{"seat": p, "focus": p == me,
                     "me": (p == me) if pov == "self" else False,
                     "name_hash": short_hash(((info or {}).get("players") or [{}, {}])[p].get("name")
                                             if info and ((info.get("players") or [None, None])[p] or {}).get("name")
                                             else (g["focus"] if p == me else None)),
                     "rating": (((info or {}).get("players") or [{}, {}])[p] or {}).get("mmr"),
                     "deck_seen": sorted(Counter(seen[p].values()).elements()),
                     "deck_label": deck_label(seen[p].values())} for p in (0, 1)],
        "first": first, "winner": winner, "end_reason": reason,
        "turns": [first_turn, last_turn], "snapshots": len(states),
        "unknown_cards": unknown, "flags": pending_flags,
        "move_log": mlog,
        "quality": {"complete": complete, "from_start": bool(first_turn is not None and first_turn <= 2),
                    "has_result": winner is not None, "result_conflict": conflict,
                    "exact_moves": has_exact,
                    "decisions": len(decisions),
                    "sim": dict(Counter(d["sim_check"] for d in decisions))},
    }
    return rec, decisions


def build_replay_game(path, sim=True, capture=False):
    """A duels.ink replay file -> (record, decisions). Uses advisor/duels.py's reader."""
    from advisor.duels import alias_by_name, load_replay, replay_steps, to_state
    from lorcana.cards import CARDS, REPRINTS
    rep = load_replay(path)
    gid = rep.get("gameId") or "replay:" + os.path.basename(path)
    decisions, states, last = [], [], None
    undone = set()
    steps = list(replay_steps(rep))
    for f, *_ in steps:
        t = f.get("actionType") or ""
        if t.startswith("FREE_UNDO:"):
            try:
                undone.add(int(t.split(":")[1]))
            except ValueError:
                pass
    seen = [{}, {}]
    # printings the sim doesn't list (14-238 is an enchanted Marie - Caught in the Act): match them by the
    # names in the log before any position is read, so the card never becomes a stand-in
    for line in rep.get("logs") or []:
        for r in line.get("cardRefs") or []:
            cid = r.get("id") or r.get("cardId")
            if cid and r.get("name") and cid not in CARDS and cid not in REPRINTS:
                alias_by_name(cid, {"fullName": r["name"]})
    for k, (f, before, after, logs) in enumerate(steps):
        sb, sa = to_state(before), to_state(after)
        last = sa
        # the choices a move asks for (Rivera Family Photo's mode, a target, a "may") are answered in the next
        # frames; the other player's open choice isn't in our view of the snapshot, so compare with the
        # position once they're answered
        j = k
        while j + 1 < len(steps) and (steps[j + 1][0].get("actionType") or "").startswith("RESPOND_TO_PROMPT"):
            j += 1
        resolved = to_state(steps[j][2]) if j > k else sa
        # the cards picked while answering ("You chose {card:0}"): the check prefers them for the sim's choices
        chosen = [r.get("id") or r.get("cardId") for st in steps[k + 1:j + 1] for line in st[3]
                  if "chose" in (line.get("message") or "") for r in line.get("cardRefs") or []]
        states.append(sb)
        for p, d in enumerate(seen_cards(sb)):
            seen[p].update(d)
        t = f.get("actionType") or ""
        if f.get("seq") in undone or t.startswith(("FREE_UNDO", "UNDO", "RESPOND_TO_PROMPT", "GAME_FINISH", "CONCEDE")):
            continue
        # current replays keep the move in "takenAction" (older ones in "action"); copy so setdefault below
        # doesn't change the frame
        raw = next((dict(f[k]) for k in ("action", "takenAction") if isinstance(f.get(k), dict)), None) or dict(f, type=t)
        raw.setdefault("player", f.get("player"))
        a = action_from_duels(raw)
        a["source"] = "replay"
        if chosen:
            a["chosen"] = [c for c in chosen if c]
        if not a["refs"]:
            # older replays only name the cards in the log lines; a move that opens a choice first (a play with
            # a choice of how to pay, an ability with a cost to pick) logs its line with the answer, in the
            # first RESPOND_TO_PROMPT frame after it
            mine = [l for l in logs if l.get("player") == f.get("player")]
            if a["kind"] in LOG_TYPES:
                own = lambda l: l.get("type") in LOG_TYPES[a["kind"]] and l.get("player") == f.get("player")
                typed = [l for l in mine if own(l)][:1]
                if not typed:
                    typed = next(([l] for st in steps[k + 1:j + 1] for l in st[3] if own(l)), [])
                    if typed:
                        a["named_by"] = "answer log"
                # an ability's frame may log only what it did (cards drawn): those aren't the card used
                mine = typed or ([] if a["kind"] == "ability" else mine)
            refs = [r for l in mine for r in (l.get("cardRefs") or [])]
            a["names"] = [r.get("name") for r in refs]
            a["cards"] = [r.get("id") or r.get("cardId") for r in refs]
            a["refs"] = [r.get("instanceId") for r in refs]
            if not refs and a["kind"] == "ability" and a["seat"] in (0, 1):
                # an item that banishes itself for its ability ("draw 2") logs only the draws: it's the one
                # card of the mover's that left play
                pb, pa = _by_ref(sb["players"][a["seat"]], "play"), _by_ref(sa["players"][a["seat"]], "play")
                gone = [r for r in pb if r not in pa]
                if len(gone) == 1:
                    a["cards"], a["refs"], a["names"] = [pb[gone[0]].get("id")], gone, [None]
                    a["named_by"] = "left play"
        d = {"game_id": gid, "i": len(decisions), "turn": sb.get("turn"), "seat": a["seat"],
             "focus": a["seat"] == sb.get("me"), "state": sb, "action": a}
        if sim:
            a2 = dict(a, source="duels")
            cap = {} if capture else None
            d["sim_check"], d["sim_detail"], d["sim_mapping"] = sim_check(sb, a2, resolved, seed=len(decisions), capture=cap)
            if cap:
                d["_sim"] = cap   # in-memory only (tools/human_data.py); not JSON
        else:
            d["sim_check"], d["sim_detail"] = "skipped", "sim check off"
        decisions.append(d)
    if last is not None:
        for p, dct in enumerate(seen_cards(last)):
            seen[p].update(dct)
    me = (states[0].get("me") if states else 0) or 0
    winner_id = rep.get("winner")
    winner = winner_id - 1 if winner_id in (1, 2) else None
    for d in decisions:
        if winner is not None and d["seat"] in (0, 1):
            d["won"] = d["seat"] == winner
    names = rep.get("playerNames") or {}
    rec = {
        "schema": SCHEMA, "game_id": gid, "source": "replay", "pov": "replay",
        "files": [os.path.basename(path)], "played_at": rep.get("createdAt") or rep.get("startedAt"),
        "players": [{"seat": p, "focus": p == me, "me": p == me,
                     "name_hash": short_hash(names.get(str(p + 1))),
                     "deck_seen": sorted(Counter(seen[p].values()).elements()),
                     "deck_label": deck_label(seen[p].values())} for p in (0, 1)],
        "first": (rep["baseSnapshot"].get("firstPlayer") or 1) - 1 if rep.get("baseSnapshot") else None,
        "winner": winner, "end_reason": (rep.get("victoryReason") or "").lower() or None,
        "turns": [1, rep.get("turnCount")], "snapshots": len(states),
        "unknown_cards": sim_unknown(states),
        "quality": {"complete": winner is not None, "from_start": True, "has_result": winner is not None,
                    "result_conflict": False, "exact_moves": True, "decisions": len(decisions),
                    "sim": dict(Counter(d["sim_check"] for d in decisions))},
    }
    return rec, decisions


# --------------------------------------------------------------------------- duels.ink match history
# The replay downloader saves match-history.json (a list, one entry per game you played) next to the replays.
# It is the only reliable format label: a replay's roomView.gameFormat says "CoreConstructed" for ranked Set 14
# games, and queue_name says "Core Set 14 BO1" for older seasons too. It also knows who went first, which the
# replay's baseSnapshot.firstPlayer gets wrong about half the time.
def history_queue(h):
    """match-history entry -> queue label in the spectate list's style: S14-BO1 / S14-BO3 (ranked Core Set 14),
    S14-QP (quick play Core + Set 14), else duels.ink's queue_id (core-bo1, infinity-bo1, ...) or None."""
    season, q = h.get("season_name") or "", h.get("queue_id") or ""
    if q == "quick-play-core-set14":
        return "S14-QP"
    if "Set 14" in season and "infinity" not in (season + q).lower():
        return "S14-" + str(h.get("match_format") or "bo1").upper()
    return q or None


def load_history(folder):
    """{replay file name or game id: entry} from every match-history.json under folder."""
    out = {}
    for path in glob.glob(os.path.join(folder, "**", "match-history.json"), recursive=True):
        try:
            with open(path, encoding="utf-8") as f:
                entries = json.load(f)
        except (OSError, ValueError) as e:
            print(f"skipped {path}: {e}", file=sys.stderr)
            continue
        for h in entries if isinstance(entries, list) else []:
            if not isinstance(h, dict) or not h.get("game_id"):
                continue
            if h.get("replay_filename"):
                out[h["replay_filename"]] = h
            out.setdefault(h["game_id"], h)
    return out


def history_for(history, path, gid=None):
    name = os.path.basename(path)
    return history.get(name) or history.get(gid or name.split("_p")[0])


def apply_history(rec, h):
    """Fill a replay record's format, first player, ratings and own deck from its match-history entry."""
    me = (h.get("your_player") or 0) - 1
    rec["queue"] = history_queue(h)
    rec["ranked"] = h.get("ranked")
    if me not in (0, 1):
        return rec
    opp = 1 - me
    for p in (0, 1):
        rec["players"][p]["focus"] = rec["players"][p]["me"] = p == me
    if isinstance(h.get("went_first"), bool):
        rec["first"] = me if h["went_first"] else opp
    rec["players"][me]["rating"] = h.get("mmr_before")
    rec["players"][opp]["rating"] = h.get("opp_mmr_before")
    rec["players"][me]["colors"] = h.get("your_deck_colors")
    rec["players"][opp]["colors"] = h.get("opp_deck_colors")
    if h.get("your_decklist"):
        rec["players"][me]["decklist"] = {c["cardId"]: c.get("count", 1) for c in h["your_decklist"] if c.get("cardId")}
    r = [x for x in (h.get("mmr_before"), h.get("opp_mmr_before")) if isinstance(x, (int, float))]
    rec["average_elo"] = round(sum(r) / 2) if len(r) == 2 else None
    rec["history"] = {k: h.get(k) for k in ("queue_id", "season_name", "match_format", "mode", "result",
                                             "end_reason", "went_first", "your_player", "turns")}
    return rec


def queue_ok(queue, prefix):
    return not prefix or str(queue or "").upper().startswith(prefix.upper())


# --------------------------------------------------------------------------- report
def report(games, decisions):
    from lorcana.cards import CARDS
    L = []
    n = len(games)
    complete = [g for g in games if g["quality"]["complete"]]
    by_pov = Counter(g["pov"] for g in games)
    L.append("# Human game data report")
    L.append("")
    L.append(f"{n} games ({', '.join(f'{v} {k}' for k, v in sorted(by_pov.items()))}), "
             f"{len(complete)} complete (from turn 1 or 2 to a result), {len(decisions)} moves.")
    exact = [d for d in decisions if d["action"]["source"] in ("duels", "replay")]
    L.append("Formats: " + ", ".join(f"{k or 'unknown'} {v}" for k, v in
                                     Counter(g.get("queue") for g in games).most_common()) + ".")
    L.append(f"{len(exact)} moves are exact (duels.ink logged them); {len(decisions) - len(exact)} were worked out "
             "from snapshot diffs.")
    L.append("")
    L.append("## Games")
    L.append("")
    L.append("| Game | Seen as | Files | Turns | Moves | Winner | End | Decks seen | Sim check |")
    L.append("| --- | --- | --- | --- | --- | --- | --- | --- | --- |")
    for g in sorted(games, key=lambda g: (g["pov"], g["game_id"])):
        q = g["quality"]
        decks = " vs ".join((p["deck_label"] or "?") for p in g["players"])
        sim = ", ".join(f"{k} {v}" for k, v in sorted(q["sim"].items()))
        win = "-" if g["winner"] is None else f"seat {g['winner']}" + (" (conflict)" if q["result_conflict"] else "")
        tr = g["turns"]
        L.append(f"| `{g['game_id'][:8]}` | {g['pov']} | {len(g['files'])} | {tr[0]}-{tr[1]} | {q['decisions']} | "
                 f"{win} | {g['end_reason'] or '-'} | {decks} | {sim or '-'} |")
    L.append("")
    checked = [d for d in decisions if d["sim_check"] != "skipped"]
    L.append("## Sim check")
    L.append("")
    if checked:
        cols = ["ok", "diverged", "illegal", "unknown_card", "unmatched"]
        L.append("| Move | Checked | " + " | ".join(c.replace("_", " ") for c in cols) + " |")
        L.append("| --- " * (len(cols) + 2) + "|")
        by = defaultdict(Counter)
        for d in checked:
            by[d["action"]["kind"]][d["sim_check"]] += 1
        tot = Counter()
        for k in sorted(by):
            c = by[k]
            tot += c
            L.append(f"| {k} | {sum(c.values())} | " + " | ".join(str(c[x]) for x in cols) + " |")
        L.append(f"| **all** | {sum(tot.values())} | " + " | ".join(str(tot[x]) for x in cols) + " |")
        L.append("")
        bad = [d for d in checked if d["sim_check"] != "ok"]
        if bad:
            L.append("### Moves where the sim and duels.ink disagree")
            L.append("")
            L.append("Compared as the change each move makes (lore, boards as card/exerted/damage, inkwell size, "
                     "discards), so a position problem is listed once below instead of on every move.")
            L.append("")
            L.append("| Game | Move | Turn | Status | Cards | What differed |")
            L.append("| --- | --- | --- | --- | --- | --- |")
            for d in bad:
                a = d["action"]
                cards = ", ".join(x for x in (a.get("names") or []) if x) or ", ".join(x for x in a["cards"] if x)
                det = (d.get("sim_detail") or "").replace("|", "/")
                L.append(f"| `{d['game_id'][:8]}` | {d['i']} | {d['turn']} | {d['sim_check'].replace('_', ' ')} | "
                         f"{cards} | {det[:300]} |")
            L.append("")
        maps = Counter()
        where = {}
        for d in checked:
            for m in d.get("sim_mapping") or []:
                key = (d["game_id"][:8], m)
                maps[key] += 1
                where.setdefault(key, d["turn"])
        if maps:
            L.append("### Positions the sim rebuilds differently")
            L.append("")
            L.append("The position before a move, rebuilt in the sim, already differs from duels.ink (before the "
                     "sim settles it). Usually a card whose stats or effects the sim reads differently.")
            L.append("")
            L.append("| Game | First turn | Moves affected | Difference |")
            L.append("| --- | --- | --- | --- |")
            for (gid, m), k in sorted(maps.items(), key=lambda x: (x[0][0], where[x[0]])):
                L.append(f"| `{gid}` | {where[(gid, m)]} | {k} | {m.replace('|', '/')[:240]} |")
            L.append("")
    else:
        L.append("No exact moves to check.")
        L.append("")
    unk = Counter(c for g in games for c in g["unknown_cards"])
    if unk:
        L.append("## Cards the sim doesn't implement")
        L.append("")
        L.append("Played as plain stand-ins. Number of games each showed up in:")
        L.append("")
        L.append("| Card | Name | Games |")
        L.append("| --- | --- | --- |")
        for c, k in unk.most_common():
            d = CARDS.get(c)
            L.append(f"| {c} | {d.full_name if d else '?'} | {k} |")
        L.append("")
    return "\n".join(L)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--live", default="data/live-games", help="folder of overlay live logs")
    ap.add_argument("--replays", default="data/replays", help="folder of duels.ink .replay.gz / .json files")
    ap.add_argument("--out", default="data/human")
    ap.add_argument("--no-sim", action="store_true", help="skip the sim check")
    ap.add_argument("--queue", default="", help="keep only games whose duels.ink queue starts with this, e.g. S14 "
                    "(Core Set 14: S14-BO1, S14-BO3, S14-QP quick play). Replays get their format from match-history.json. "
                    "Games with no known format are dropped too. Default: all games")
    args = ap.parse_args()
    games, decisions = [], []
    live = group_live(glob.glob(os.path.join(args.live, "*.jsonl")))
    decoys = 0
    for gid, g in live.items():
        if is_decoy_game(g):
            decoys += 1
            continue
        rec, ds = build_live_game(gid, g, sim=not args.no_sim)
        if rec:
            games.append(rec)
            decisions += ds
    if decoys:
        print(f"live logs skipped: {decoys} spectated games with duels.ink decoy (fake) data", file=sys.stderr)
    history = load_history(args.replays)
    paths = sorted(set(glob.glob(os.path.join(args.replays, "**", "*.replay.gz"), recursive=True) +
                       glob.glob(os.path.join(args.replays, "*.json"))))
    skipped = Counter()
    seen = {g["game_id"] for g in games}
    from lorcana import rust
    fast = rust.replays(args.replays, sim=not args.no_sim) if rust.usable([], name="replays") else {}
    if fast:
        print(f"[rust] {len(fast)} replays read and checked on the Rust engine", file=sys.stderr, flush=True)
    for path in paths:
        name = os.path.basename(path)
        if name == "match-history.json":
            continue
        if re.search(r"_p[3-9]\.replay\.gz$", name):   # not a 2-player game
            skipped["not 2-player"] += 1
            continue
        h = history_for(history, path)
        if args.queue and not queue_ok(h and history_queue(h), args.queue):
            skipped["other or unknown format"] += 1
            continue
        r = rust.from_replays(fast, path)
        if r is not None and "error" in r:
            print(f"skipped {path}: {r['error']}", file=sys.stderr)
            continue
        if r is not None:   # the Rust engine's result, identical to build_replay_game + apply_history below
            rec, ds = r["rec"], r["decisions"]
        else:
            try:
                rec, ds = build_replay_game(path, sim=not args.no_sim)
                if h:
                    apply_history(rec, h)
            except Exception as e:
                print(f"skipped {path}: {type(e).__name__}: {e}", file=sys.stderr)
                continue
        # a replay beats a live log of the same game
        if rec["game_id"] in seen:   # only scan the lists when this game is already there (was quadratic)
            games = [g for g in games if g["game_id"] != rec["game_id"]]
            decisions = [d for d in decisions if d["game_id"] != rec["game_id"]]
        seen.add(rec["game_id"])
        games.append(rec)
        decisions += ds
    if skipped:
        print("replays skipped: " + ", ".join(f"{v} {k}" for k, v in skipped.items()), file=sys.stderr)
    if args.queue:
        keep = {g["game_id"] for g in games if queue_ok(g.get("queue"), args.queue)}
        print(f"--queue {args.queue}: kept {len(keep)} of {len(games)} games "
              f"({sum(1 for g in games if not g.get('queue'))} have no known queue)", file=sys.stderr)
        games = [g for g in games if g["game_id"] in keep]
        decisions = [d for d in decisions if d["game_id"] in keep]
    os.makedirs(args.out, exist_ok=True)
    with open(os.path.join(args.out, "games.jsonl"), "w", encoding="utf-8") as f:
        for g in games:
            f.write(json.dumps(g) + "\n")
    with open(os.path.join(args.out, "decisions.jsonl"), "w", encoding="utf-8") as f:
        for d in decisions:
            f.write(json.dumps(d) + "\n")
    md = report(games, decisions)
    with open(os.path.join(args.out, "report.md"), "w", encoding="utf-8") as f:
        f.write(md + "\n")
    print(md)


if __name__ == "__main__":
    main()

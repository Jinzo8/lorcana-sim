"""Strategy ideas borrowed from Magic: The Gathering writing, as numbers both AIs can use.

Each helper answers one question a strong player asks, using only what a real player knows: their own
deck, the opponent's cards seen so far matched against the known meta lists (lorcana/opponent.py), and
the public board. Nothing here peeks at hidden cards.

- role_edge     "Who's the beatdown?" (Mike Flores) and "inevitability" (Zvi Mowshowitz): does the longer
                game favour us in this matchup? > 0 = we should play control, < 0 = we are the beatdown.
                From lorcana/data/role_table.json (tools/role_table.py).
- wipe_prob     "Playing ahead": the chance the opponent holds a board wipe right now (Malicious, Mean, and
                Scary, Prince Phillip, Don Karnage, ...), so we don't overextend into it.
- kill_curve    The "high-water mark" (Philosophy of Fire): for each willpower, the share of the
                opponent's characters strong enough to banish it in one challenge.
- is_draw       Sequencing: cards that draw or look at cards, which should come before inking.
"""
import json
import os
import re
from collections import Counter
from math import comb

from .decks import DECKS
from .cards import card as _cdef
from .opponent import deck_posterior, seen_cards

_ROLE_FILE = os.path.join(os.path.dirname(__file__), "data", "role_table.json")
try:
    with open(_ROLE_FILE) as _f:
        ROLE = {k: v for k, v in json.load(_f).items() if not k.startswith("_")}
except OSError:
    ROLE = {}

_WIPE_RE = re.compile(r"EACH OPPOSING|ALL OPPOSING|ANY NUMBER OF CHOSEN OPPOSING")
_DRAW_RE = re.compile(r"\bDRAWS? (A|\d|TWO|THREE|CARDS?)|LOOK AT THE TOP")
_wipe_cache, _draw_cache = {}, {}


def is_wipe(def_id):
    v = _wipe_cache.get(def_id)
    if v is None:
        d = _cdef(def_id)
        v = _wipe_cache[def_id] = bool(_WIPE_RE.search((d.text or "").upper()))
    return v


def is_draw(def_id):
    v = _draw_cache.get(def_id)
    if v is None:
        d = _cdef(def_id)
        v = _draw_cache[def_id] = bool(_DRAW_RE.search((d.text or "").upper()))
    return v


def _all_ids(g, p):
    pl = g.players[p]
    out = []
    for z in (pl.deck, pl.hand, pl.play, pl.discard, pl.inkwell):
        for u in z:
            out.append(g.cr(u).def_id)
            out += [g.cr(x).def_id for x in getattr(g.cr(u), "under", ())]
    return out


_own_cache = {}


def own_deck(g, p):
    """The meta list closest to p's own 60 cards (p knows its own deck)."""
    ids = _all_ids(g, p)
    key = tuple(sorted(ids))
    name = _own_cache.get(key)
    if name is None:
        have = Counter(ids)
        name = max(DECKS, key=lambda k: sum((have & Counter(DECKS[k])).values()))
        _own_cache[key] = name
    return name


def opp_posterior(g, p, prior=None):
    return deck_posterior(seen_cards(g, g.opp(p)), DECKS, prior)


def role_edge(g, p, prior=None, post=None):
    """Expected inevitability edge for p against the opponent's likely decks, in [-1, 1]."""
    mine = ROLE.get(own_deck(g, p))
    if not mine:
        return 0.0
    post = post or opp_posterior(g, p, prior)
    return sum(w * mine.get(k, 0.0) for k, w in post.items())


_DMG_RE = re.compile(r"(\d+) DAMAGE(?: COUNTERS?)? (?:TO|ON) EACH OPPOSING (DAMAGED )?CHARACTER")
_reach_cache = {}


def wipe_reach(def_id):
    """Remaining willpower a board wipe card can clear: N for "N damage to each opposing character" (N + 1 when it
    only hits damaged characters, since it is cast after a ping), 99 for a wipe that banishes."""
    v = _reach_cache.get(def_id)
    if v is None:
        t = (_cdef(def_id).text or "").upper()
        m = _DMG_RE.search(t)
        v = 99 if not m else int(m.group(1)) + (1 if m.group(2) else 0)
        _reach_cache[def_id] = v
    return v


def max_wipe_reach(g, p, prior=None, post=None):
    """The most willpower any board wipe the opponent could hold can clear (0 = none possible). A character with
    more willpower left survives every wipe they might cast, so it isn't overextending into one."""
    o = g.opp(p)
    op = g.players[o]
    best = 0
    for u in op.hand:
        if u in op.known_hand and is_wipe(g.cr(u).def_id):
            best = max(best, wipe_reach(g.cr(u).def_id))
    if len(op.known_hand & set(op.hand)) == len(op.hand):
        return best
    post = post or opp_posterior(g, p, prior)
    seen = Counter(seen_cards(g, o))
    for k, w in post.items():
        if w < 0.01:
            continue
        for d, c in Counter(DECKS[k]).items():
            if is_wipe(d) and c > seen.get(d, 0):
                best = max(best, wipe_reach(d))
    return best


def wipe_prob(g, p, prior=None, post=None):
    """P(the opponent holds at least one board wipe now), from the cards they could hold."""
    o = g.opp(p)
    op = g.players[o]
    if any(is_wipe(g.cr(u).def_id) for u in op.hand if u in op.known_hand):
        return 1.0
    hidden = [u for u in op.hand if u not in op.known_hand]
    h = len(hidden)
    if h == 0:
        return 0.0
    post = post or opp_posterior(g, p, prior)
    seen = Counter(seen_cards(g, o))
    n = h + len(op.deck)
    tot = 0.0
    for k, w in post.items():
        if w < 0.01:
            continue
        wipes = sum(c for d, c in Counter(DECKS[k]).items() if is_wipe(d)) - sum(c for d, c in seen.items() if is_wipe(d))
        wipes = max(0, min(wipes, n))
        if wipes == 0:
            continue
        tot += w * (1.0 - comb(n - wipes, h) / comb(n, h))
    return tot


def kill_curve(g, p, prior=None, post=None, maxwp=12):
    """kc[x] = share of the opponent's characters (their deck list and their board) with strength >= x,
    i.e. how likely a character with x willpower left is to meet something that banishes it in one hit."""
    o = g.opp(p)
    post = post or opp_posterior(g, p, prior)
    strs = Counter()
    for k, w in post.items():
        if w < 0.01:
            continue
        for d in DECKS[k]:
            cd = _cdef(d)
            if cd.type == "character":
                strs[cd.strength] += w
    for u in g.chars(o):
        strs[g.cr(u).d.strength] += 1.0
    total = sum(strs.values()) or 1.0
    kc = []
    for x in range(maxwp + 1):
        kc.append(sum(c for s, c in strs.items() if s >= x) / total)
    return kc


def my_kill_curve(g, p, maxwp=12):
    """Same as kill_curve, for our own characters against the opponent's (we know our own deck)."""
    strs = Counter()
    for d in _all_ids(g, p):
        cd = _cdef(d)
        if cd.type == "character":
            strs[cd.strength] += 1
    total = sum(strs.values()) or 1.0
    return [sum(c for s, c in strs.items() if s >= x) / total for x in range(maxwp + 1)]


def context(g, p, prior=None, want=("edge", "wipe", "kill")):
    """Everything one decision needs, computed once (the evaluation reads it many times)."""
    post = opp_posterior(g, p, prior)
    ctx = {}
    if "edge" in want:
        ctx["edge"] = role_edge(g, p, post=post)
    if "wipe" in want:
        ctx["wipe_p"] = wipe_prob(g, p, post=post)
        ctx["wipe_reach"] = max_wipe_reach(g, p, post=post) if ctx["wipe_p"] > 0.05 else 0
    if "kill" in want:
        ctx["kc_me"] = kill_curve(g, p, post=post)     # threat to our characters
        ctx["kc_op"] = my_kill_curve(g, p)            # our threat to theirs
    return ctx


# ------------------------------------------------------------------ play or draw (P9)
_PD_FILE = os.path.join(os.path.dirname(__file__), "data", "play_draw.json")
_pd_cache = []

# measured going-first edges (win points) when there is no per-matchup table yet (README, 600 Bo3 matches)
FIRST_EDGE = {"amber-steel-worlds": 22.0, "lilo-stitch-songs": 16.0, "porfiry": 3.0, "circle-of-life-worlds": 1.0}


def first_edge(my_deck, opp_deck):
    """Win points my_deck gains by going first rather than second against opp_deck."""
    if not _pd_cache:
        try:
            with open(_PD_FILE) as f:
                _pd_cache.append({k: v for k, v in json.load(f).items() if not k.startswith("_")})
        except (OSError, ValueError):
            _pd_cache.append({})
    t = _pd_cache[0]
    if my_deck in t and opp_deck in t[my_deck]:
        return t[my_deck][opp_deck]
    return FIRST_EDGE.get(my_deck, 4.0)


def play_or_draw(my_deck, belief):
    """The choice the loser of a game makes for the next one (tournament rules): "play" or "draw", by the
    going-first edge averaged over what we believe the opponent plays ({deck: probability})."""
    edge = sum(w * first_edge(my_deck, d) for d, w in belief.items())
    return "play" if edge >= 0 else "draw"

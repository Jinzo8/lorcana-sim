"""Rules-only filters for moves that can never help (shared by both AIs; no card text, no weights).

- A quest worth 0 lore (e.g. a damaged character while Don Karnage is exerted) that changes nothing but exerting the
  character. A 0-lore quest that does something else (Support, a "whenever this character quests" trigger) is kept.
- A challenge where the attacker is banished and the defender takes no damage and stays in play, and
  nothing else changes for the attacker's side (hand, inkwell, lore, ink drops): a pure loss.
- A challenge by a character with 0 strength (e.g. Thomas - Wide-Eyed Recruit, or a -2 strength debuff) that
  deals no damage and changes nothing else for the attacker's side: it only exerts and damages the attacker.
  (A challenge that deals 0 because a shield prevented it, like Lilo - Bundled Up's, needs strength > 0, so
  shield pops stay allowed.)
- A challenge that makes you discard from hand (Peter Pan - Created by the Vine's CLEVER TRICK) while a
  character, item or location in hand is castable now: play it first (the challenge stays available after).
- Playing (or singing) an action that changes nothing but moving itself to the discard, e.g. Petrify with no
  opposing character to exert. Likewise an activated ability that changes nothing but its own cost.
- A 0-damage challenge on a location that changes nothing else, and moving a character back to a location it
  left this turn.
"""
import random


class _Quiet:
    """Stand-in policy for the trial copy: takes the first option, and takes 'may' effects, so a move whose only
    benefit is an optional trigger (e.g. 'you may draw a card') still shows that benefit and isn't pruned."""
    def choose(self, g, p, kind, options, info):
        return options[0] if options else None

    def choose_action(self, g, p, actions):
        return ("end",)

    def mulligan(self, g, p, hand):
        return []


def _snapshot(g, skip):
    """Everything a move can change, except the exerted state of card `skip`."""
    pls = tuple((q.lore, len(q.hand), len(q.inkwell), len(q.deck), len(q.discard), q.ink_drops, tuple(q.play))
                for q in g.players)
    cs = tuple((u, c.damage, c.exerted if u != skip else None, tuple(sorted(c.tmp.items())) if c.tmp else (),
                len(c.mods) if c.mods else 0)
               for q in g.players for u in q.play for c in (g.cards[u],))
    return pls, cs, len(g.turn_fx) if g.turn_fx else 0


def zero_quest(g, a):
    """A quest for 0 lore that does nothing else: only the quester gets exerted."""
    try:
        if a[0] != "quest" or g.lore_value(a[1]) > 0:
            return False
        before = _snapshot(g, a[1])
        h = g.clone()
        h.policies = [_Quiet(), _Quiet()]
        h.rng = random.Random(0)
        h.do(a)
        return _snapshot(h, a[1]) == before
    except Exception:
        return False


def wasted_challenge(g, p, a):
    if a[0] != "challenge":
        return False
    att, dfn = a[1], a[2]
    try:
        if g.c(dfn).d.type != "character":
            return False
        pl = g.players[p]
        before = (len(pl.hand), len(pl.inkwell), pl.lore, pl.ink_drops, g.c(dfn).damage)
        h = g.clone()
        h.policies = [_Quiet(), _Quiet()]
        h.rng = random.Random(0)
        h.do(a)
        q = h.players[p]
        nothing = (h.c(dfn).zone == "play" and h.c(dfn).damage <= before[4]
                   and (len(q.hand), len(q.inkwell), q.lore, q.ink_drops) == before[:4])
        if not nothing:
            return False
        if h.c(att).zone != "play":
            return True
        from .abilities import strength
        return strength(g, att, challenging=True) <= 0
    except Exception:
        return False


def _board(g, p, skip):
    """Everything an action can change except the caster's hand, discard and ink (paying for it moves those)."""
    o = g.players[1 - p]
    pls = tuple((q.lore, len(q.deck), q.ink_drops, tuple(q.play), len(q.discounts), len(q.class_discounts), tuple(sorted(q.type_discounts.items())),
                 q.no_actions_until, q.no_challenges_until) for q in g.players) + \
        ((len(o.hand), len(o.discard), len(o.inkwell)),)
    # the source's per-turn use counters ("acts0", generic.activated_actions) only record paying for it
    cs = tuple((u, c.damage, c.exerted if u not in skip else None,
                tuple(sorted((k, v) for k, v in c.tmp.items() if not (u in skip and k.startswith("acts"))))
                if c.tmp else (),
                len(c.mods) if c.mods else 0, c.at, len(c.under))
               for q in g.players for u in q.play for c in (g.cards[u],))
    return pls, cs, len(g.turn_fx) if g.turn_fx else 0, len(g.players[p].hand) - 1


def cares_about_plays(t, song=True):
    """Card text (lower case) with a condition on what was played this turn ("if you've played a song this turn",
    "if you've played 2 or more cards this turn", "if you played an action this turn"): the one thing that makes
    an action worth casting that the trial in empty_action cannot see. "Whenever you play a song" abilities need
    no exemption (the trial resolves them and the board shows what they did), and text that only mentions a song
    or an action ("when you play this character, ... discards an action card") does not count. Text about songs
    counts only when the card played is a song (`song`)."""
    i = t.find("played")
    while i >= 0:
        seg = t[i:i + 40].split(",")[0].split(".")[0]
        if (song and "song" in seg) or "action" in seg or "card" in seg:
            return True
        i = t.find("played", i + 1)
    return False


def empty_action(g, p, a):
    """Playing or singing an action card that does nothing: the board, both decks, the opponent's hand and the
    caster's hand (less the card itself) are unchanged afterwards."""
    try:
        if a[0] not in ("play", "sing") or g.c(a[1]).d.type != "action":
            return False
        # cards that count what you played this turn (Enigmatic Inkcaster's "if you've played 2 or more cards")
        # can make an empty action worth casting: keep it then
        song = g.cr(a[1]).d.song
        if any(cares_about_plays(g.cr(u).d.text.lower(), song) for u in g.players[p].play):
            return False
        skip = set(a[2]) if a[0] == "sing" else set()
        before = _board(g, p, skip)
        h = g.clone()
        h.policies = [_Quiet(), _Quiet()]
        h.rng = random.Random(0)
        h.do(a)
        after = _board(h, p, skip)
        return after[:3] == before[:3] and after[3] + 1 == before[3]
    except Exception:
        return False


def empty_ability(g, p, a):
    """Using an activated ability that does nothing: the board, both decks, the opponent's hand and the user's
    hand are unchanged afterwards, apart from paying for it (exerting the source, the user's ink). E.g. Scream
    Canister's ERRATIC SCREAMS with no opposing character of 2 strength or less (g03 round 2): it exerted the
    whole inkwell for nothing."""
    try:
        if a[0] not in ("ability", "gen_ability"):
            return False
        # cards that care about your inkwell being exerted (Randall Boggs - Scary Smart's DEVIOUS PLAN)
        if any("inkwell are exerted" in g.cr(u).d.text for u in g.players[p].play):
            return False
        skip = {a[1]}
        before = _board(g, p, skip)
        h = g.clone()
        h.policies = [_Quiet(), _Quiet()]
        h.rng = random.Random(0)
        h.do(a)
        after = _board(h, p, skip)
        return after == before
    except Exception:
        return False


def location_challenge_for_nothing(g, p, a):
    """A challenge on a location by a character that deals it no damage (0 strength) and changes nothing else for
    the attacker's side: it only exerts the attacker (g08 T23 round 2: Boo challenged Central Station for 0 instead
    of questing for 1 lore)."""
    if a[0] != "challenge":
        return False
    try:
        dfn = a[2]
        if g.c(dfn).d.type != "location":
            return False
        pl = g.players[p]
        before = (len(pl.hand), len(pl.inkwell), pl.lore, pl.ink_drops, g.c(dfn).damage)
        h = g.clone()
        h.policies = [_Quiet(), _Quiet()]
        h.rng = random.Random(0)
        h.do(a)
        q = h.players[p]
        return (h.c(dfn).zone == "play" and h.c(dfn).damage <= before[4]
                and (len(q.hand), len(q.inkwell), q.lore, q.ink_drops) == before[:4])
    except Exception:
        return False


def back_and_forth(g, a):
    """Moving a character to a location it already left, or to the one it moved from, this turn: it gains nothing
    from the trip (g08 round 2: Scrooge moved between two Central Stations 7 times, 1 ink a move)."""
    if a[0] != "move":
        return False
    try:
        return ("moved_from", a[2]) in g.c(a[1]).used
    except Exception:
        return False


def discard_first(g, p, a, actions):
    """A challenge that costs the challenger a card from hand while a permanent in hand could be played first."""
    if a[0] != "challenge":
        return False
    try:
        pl = g.players[p]
        hand = set(pl.hand)
        if not any(b[0] in ("play", "shift") and b[1] in hand and g.c(b[1]).d.type != "action" for b in actions):
            return False
        h = g.clone()
        h.policies = [_Quiet(), _Quiet()]
        h.rng = random.Random(0)
        h.do(a)
        return any(u in hand for u in h.players[p].discard[len(pl.discard):])
    except Exception:
        return False


def prune(g, p, actions, challenges=True, futile=False):
    keep = [a for a in actions if not zero_quest(g, a) and not (challenges and wasted_challenge(g, p, a))
            and not (challenges and futile and futile_challenge(g, p, a))
            and not empty_action(g, p, a) and not discard_first(g, p, a, actions)
            and not empty_ability(g, p, a) and not back_and_forth(g, a)
            and not (challenges and location_challenge_for_nothing(g, p, a))]
    return keep or actions


def futile_challenge(g, p, a):
    """A challenge where the attacker is banished and the defender survives, and the other characters that can
    still challenge this turn don't have the strength left to finish the defender: it only loses a card.
    (Wider than wasted_challenge, which only catches challenges that deal no damage.)"""
    if a[0] != "challenge":
        return False
    att, dfn = a[1], a[2]
    try:
        if g.c(dfn).d.type != "character":
            return False
        h = g.clone()
        h.policies = [_Quiet(), _Quiet()]
        h.rng = random.Random(0)
        h.do(a)
        h.state_check()
        if h.c(att).zone == "play" or h.c(dfn).zone != "play":
            return False
        left = h.willpower(dfn) - h.c(dfn).damage
        others = sum(h.strength(x) for x in {b[1] for b in h.legal_actions() if b[0] == "challenge" and b[2] == dfn})
        return others < left
    except Exception:
        return False


def chip_sets_up_kill(g, p, a):
    """A suicide chip challenge that leaves the defender within reach of the rest of our board next turn: the
    damage stays, and its remaining willpower is at most the total strength of our other characters in play.
    That is how a smaller character takes down a bigger one, so the soft penalty doesn't apply to it."""
    if a[0] != "challenge":
        return False
    att, dfn = a[1], a[2]
    try:
        h = g.clone()
        h.policies = [_Quiet(), _Quiet()]
        h.rng = random.Random(0)
        h.do(a)
        h.state_check()
        if h.c(dfn).zone != "play":
            return True
        left = h.willpower(dfn) - h.c(dfn).damage
        return left <= sum(max(0, h.strength(x)) for x in h.chars(p) if x != att)
    except Exception:
        return False


def _removed_cost(g, h, q):
    """Total cost of player q's characters in play in g that are gone in h."""
    return sum(g.c(u).d.cost for u in g.chars(q) if h.c(u).zone != "play")


def _seq(g, p, first, second):
    """Play `first`, then `second` if it is still legal, on a copy; None if `first` fails."""
    h = g.clone()
    h.policies = [_Quiet(), _Quiet()]
    h.rng = random.Random(0)
    try:
        h.do(first)
        h.state_check()
        if not h.ended and second in h.legal_actions():
            h.do(second)
            h.state_check()
    except Exception:
        return None
    return h


def challenge_first(g, p, a, actions):
    """Playing an action card (or singing it) whose effect banishes more if a challenge goes first: e.g. To Wither
    a Flower ("deal 2 damage to each opposing damaged character") after a challenge that damages its target
    (2026-12-09 sim: Megatron cast Wither, then challenged Dale with Meilin; Meilin died and Dale lived, the other
    order banishes Dale). Returns the challenge to make first (the one that gains the most), or None.
    Judged by the cost of characters banished on each side, then lore; card choices take the first option."""
    try:
        if a[0] not in ("play", "sing") or g.c(a[1]).d.type != "action":
            return None
        chals = [c for c in actions if c[0] == "challenge" and g.c(c[2]).d.type == "character"]
        if not chals:
            return None
        o = 1 - p

        def val(h):
            return (_removed_cost(g, h, o) - _removed_cost(g, h, p), h.players[p].lore - h.players[o].lore)

        alone = _seq(g, p, a, ("__none__",))
        if alone is None:
            return None
        base = val(alone)
        best, gain = None, (0, 0)
        for c in chals:
            ac, ca = _seq(g, p, a, c), _seq(g, p, c, a)
            if ac is None or ca is None:
                continue
            # the action must still have been cast after the challenge
            if g.c(a[1]).zone == "hand" and ca.c(a[1]).zone == "hand":
                continue
            va, vc = max(val(ac), base), val(ca)
            d = (vc[0] - va[0], vc[1] - va[1])
            if d > gain:
                best, gain = c, d
        return best
    except Exception:
        return None


def _sig(h):
    """What a turn's moves leave behind, for comparing two orders of the same moves."""
    out = []
    for q in h.players:
        out.append((q.lore, len(q.hand), len(q.discard), len(q.inkwell), h.ink_available(h.players.index(q)),
                    tuple(sorted((h.c(u).def_id, h.c(u).damage, h.c(u).exerted) for u in q.play))))
    return tuple(out), h.ended, h.winner


def order_free(g, p, first, second):
    """True when doing `first` then `second` leaves exactly the same position as the other order (lore, hands,
    discards, ink, every card in play with its damage and exerted state), on copies with the same dice."""
    a, b = _seq(g, p, first, second), _seq(g, p, second, first)
    if a is None or b is None:
        return False
    # both moves must have happened in both orders
    if g.c(second[1]).zone == "hand" and (a.c(second[1]).zone == "hand" or b.c(second[1]).zone == "hand"):
        return False
    return _sig(a) == _sig(b)


def play_before_challenge(g, p, a, actions, close_enough):
    """People play their cards first and challenge after (78% of S14 turns with both). When the search picked a
    challenge, return a play the search rates within its margin of it (close_enough(play) is True) and whose order
    with the challenge changes nothing (order_free), so the AI plays first; else None (2026-12-09, opt-in)."""
    try:
        if a[0] != "challenge":
            return None
        plays = [b for b in actions if b[0] == "play" and close_enough(b)]
        for b in plays:
            if order_free(g, p, b, a):
                return b
    except Exception:
        return None
    return None


def char_before_after_char(g, p, a, actions, close_enough):
    """A "when you play this character, if you played another character this turn" card (lorcana.ai.AFTER_CHAR:
    Judy Hopps - Day Camp Instructor and Always Vigilant, Clawhauser, Nick Wilde - Toy Drive Officer) picked as the
    first character of the turn wastes its ability. Return another character play the search rates within its
    margin (close_enough(play) is True) after which `a` is still affordable, so the AI plays that one first;
    else None. (2026-12-10 overlay: suggested Day Camp Judy, then Higgins; the human move prior likes the 2-drop
    first and doesn't know the condition.)"""
    try:
        from .ai import AFTER_CHAR
        if a[0] not in ("play", "shift") or g.players[p].chars_played:
            return None
        d = g.c(a[1]).d
        if d.type != "character" or d.full_name not in AFTER_CHAR:
            return None
        for b in actions:
            if b[0] not in ("play", "shift") or b[1] == a[1] or not close_enough(b):
                continue
            db = g.c(b[1]).d
            if db.type != "character" or db.full_name in AFTER_CHAR:
                continue
            h = _seq(g, p, b, a)
            if h is not None and h.c(a[1]).zone == "play" and h.players[p].chars_played >= 2:
                return b
    except Exception:
        return None
    return None


# ---------------------------------------------------------------- information first (Hayden 2026-12-10)
# A move that draws or looks at cards (a quest trigger like Judy Hopps - Uncovering Clues' THOROUGH INVESTIGATION,
# an on-play draw, a draw action or song) should come first in the turn: what it finds can change the rest of the
# turn. The overlay's plan builders (advisor/advise.py, rust/src/bin/advise.rs) move such a move to the front when
# the plan makes it later anyway; the Rust port is bot/sanity.rs info_move. Conditional triggers ("if you played
# another character this turn", "if you have ...") are left where the search put them: moving them can break the
# condition (Day Camp Judy, Stitch - Carefree Snowboarder).
_INFO_WORDS = ("DRAW", "LOOK AT THE TOP", "REVEAL THE TOP")
_QUEST_WORDS = ("THIS CHARACTER QUESTS", "SHE QUESTS", "HE QUESTS")


def info_text(text, kind):
    """True if card text has an unconditional draw / look / reveal for `kind`: "quest" (a trigger when this
    character quests), "char" (when you play this character) or "action" (an action or song's effect)."""
    for seg in (text or "").upper().split(" / "):
        if " IF " in seg or not any(w in seg for w in _INFO_WORDS):
            continue
        if kind == "action" or (kind == "quest" and any(w in seg for w in _QUEST_WORDS)) or \
                (kind == "char" and "WHEN YOU PLAY THIS CHARACTER" in seg):
            return True
    return False


def info_move(g, p, a):
    """A move whose effect draws or looks at cards (see info_text)."""
    try:
        if a[0] == "quest":
            return info_text(g.c(a[1]).d.text, "quest")
        if a[0] in ("play", "shift", "sing"):
            d = g.c(a[1]).d
            return info_text(d.text, "char" if d.type == "character" else "action")
    except Exception:
        return False
    return False

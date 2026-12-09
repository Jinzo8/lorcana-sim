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
  opposing character to exert.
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
    pls = tuple((q.lore, len(q.deck), q.ink_drops, tuple(q.play), len(q.discounts), tuple(sorted(q.type_discounts.items())),
                 q.no_actions_until, q.no_challenges_until) for q in g.players) + \
        ((len(o.hand), len(o.discard), len(o.inkwell)),)
    cs = tuple((u, c.damage, c.exerted if u not in skip else None, tuple(sorted(c.tmp.items())) if c.tmp else (),
                len(c.mods) if c.mods else 0, c.at, len(c.under))
               for q in g.players for u in q.play for c in (g.cards[u],))
    return pls, cs, len(g.turn_fx) if g.turn_fx else 0, len(g.players[p].hand) - 1


def empty_action(g, p, a):
    """Playing or singing an action card that does nothing: the board, both decks, the opponent's hand and the
    caster's hand (less the card itself) are unchanged afterwards."""
    try:
        if a[0] not in ("play", "sing") or g.c(a[1]).d.type != "action":
            return False
        # cards that care about what you played this turn ("whenever you play an action", Enigmatic Inkcaster's
        # "if you've played 2 or more cards") can make an empty action worth casting: keep it then
        if any("play" in t and ("played" in t or "action" in t or "song" in t)
               for u in g.players[p].play for t in (g.cr(u).d.text.lower(),)):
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


def prune(g, p, actions, challenges=True):
    keep = [a for a in actions if not zero_quest(g, a) and not (challenges and wasted_challenge(g, p, a))
            and not empty_action(g, p, a) and not discard_first(g, p, a, actions)]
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

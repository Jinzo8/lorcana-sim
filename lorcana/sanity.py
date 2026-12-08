"""Rules-only filters for moves that can never help (shared by both AIs; no card text, no weights).

- A quest worth 0 lore (e.g. a damaged character while Don Karnage is exerted): it only exerts the character.
- A challenge where the attacker is banished and the defender takes no damage and stays in play, and
  nothing else changes for the attacker's side (hand, inkwell, lore, ink drops): a pure loss.
- A challenge by a character with 0 strength (e.g. Thomas - Wide-Eyed Recruit, or a -2 strength debuff) that
  deals no damage and changes nothing else for the attacker's side: it only exerts and damages the attacker.
  (A challenge that deals 0 because a shield prevented it, like Lilo - Bundled Up's, needs strength > 0, so
  shield pops stay allowed.)
"""
import random


class _Quiet:
    """Stand-in policy for the trial copy: takes the first option, declines 'may' effects."""
    def choose(self, g, p, kind, options, info):
        if info.get("may"):
            return None
        return options[0] if options else None

    def choose_action(self, g, p, actions):
        return ("end",)

    def mulligan(self, g, p, hand):
        return []


def zero_quest(g, a):
    try:
        return a[0] == "quest" and g.lore_value(a[1]) <= 0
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


def prune(g, p, actions, challenges=True):
    keep = [a for a in actions if not zero_quest(g, a) and not (challenges and wasted_challenge(g, p, a))]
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

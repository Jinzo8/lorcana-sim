"""Rules-only filters for moves that can never help (shared by both AIs; no card text, no weights).

- A quest worth 0 lore (e.g. a damaged character while Don Karnage is exerted): it only exerts the character.
- On-board lethal: when lore + the lore of every character that can quest now reaches 20, quest (biggest first).
  Search scores "win now" and "win next turn" the same (both are a won game in the playouts), so without this
  both AIs sometimes challenge or develop instead and hand the opponent extra turns (deep Bo3 study, 2026-12-08).
- A challenge where the attacker is banished and the defender takes no damage and stays in play, and
  nothing else changes for the attacker's side (hand, inkwell, lore, ink drops): a pure loss.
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
        return (h.c(att).zone != "play" and h.c(dfn).zone == "play" and h.c(dfn).damage <= before[4]
                and (len(q.hand), len(q.inkwell), q.lore, q.ink_drops) == before[:4])
    except Exception:
        return False


def take_win(g, p, actions):
    """The quest to make now if questing everything that can quest reaches 20 lore this turn, else None."""
    from .engine import WIN_LORE
    try:
        qs = [(g.lore_value(a[1]), a) for a in actions if a[0] == "quest"]
        if qs and g.players[p].lore + sum(v for v, _ in qs) >= WIN_LORE:
            return max(qs, key=lambda x: x[0])[1]
    except Exception:
        pass
    return None


def prune(g, p, actions, challenges=True):
    keep = [a for a in actions if not zero_quest(g, a) and not (challenges and wasted_challenge(g, p, a))]
    return keep or actions

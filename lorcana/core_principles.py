"""Shared principles for KRISTON and STARSCREEN (Hayden, 2026-12-10): the parts of docs/fundamentals.md that
helped at every weight in the KRISTON v2 tests (results/kriston-v2/), as one module the two bots share. Every other
bot is unchanged (kw core = 0). Rust: rust/src/bot/core.rs, which also has the payoff-condition check
(bot/conditions.rs, Rust only).

    Ink 1-2   when to ink past the usual stop and when to keep the last card; which card to ink (ink_choice)
    11        a play that covers new opposing questers (could banish them next turn): +0.3 each
    12        turn order: a quest by a character that has a good challenge to make first -0.5; an action, song or
              ability that draws before we quest +0.3

bonuses() is in lore units; the policy multiplies by its `core` weight (logit per lore).
"""
from .engine import WIN_LORE
from .principles import (Assessment2, _after, _after_aimed, board_rate, can_banish, exchange, make_assessment,
                         own_turn)


def bonuses(g, p, actions, A=None):
    """The shared principles' nudge for every action, in lore units. A: the caller's version-2 assessment if it has
    one (KRISTON); otherwise one is made here (STARSCREEN)."""
    if not isinstance(A, Assessment2):
        A = make_assessment(g, p, 2)
    o = 1 - p
    best_ch = {}
    for a in actions:
        if a[0] == "challenge":
            x = exchange(g, p, a, A)
            best_ch[a[1]] = max(best_ch.get(a[1], -99.0), x)
    has_quest = any(a[0] == "quest" for a in actions)
    out = []
    for a in actions:
        k = a[0]
        b = 0.0
        if k == "quest":
            u = a[1]
            lv = g.lore_value(u)
            me = g.players[p].lore
            if lv and not (me + lv >= WIN_LORE or me + board_rate(g, p) >= WIN_LORE):
                if A.posture != "flip" and best_ch.get(u, -99.0) > 0.5:
                    b = -0.5     # 12: settle the fight before committing this body to lore
        elif k in ("play", "shift") and g.cr(a[1]).d.type == "character":
            h = _after(g, a)
            if h is not None:
                cov = sum(1 for v in h.chars(o) if h.lore_value(v) and can_banish(h, v, p))
                b = 0.3 * max(0, cov - A.covered)    # 11: the quests it makes unsafe
        elif k in ("play", "sing", "ability", "gen_ability"):
            if has_quest:
                h = _after_aimed(g, a)
                if h is not None:
                    base = len(g.players[p].hand) - (1 if k in ("play", "sing") else 0)
                    if len(h.players[p].hand) > base:
                        b = 0.3  # 12: draw first, information before committing
        out.append(b)
    return out


def ink_choice(g, p, inks, actions):
    """Ink 1 and 2. Returns ("force", inks) to ink even past the usual stop, ("skip", None) to keep the card, or
    ("ink", inks) with the inks narrowed to the cards we'll need least."""
    hand = g.players[p].hand
    own = own_turn(g, p)
    rest = [a for a in actions if a[0] != "ink"]
    if 4 <= own <= 6 and len(hand) == 1 and rest:
        return "skip", None        # Ink 1: the last card is the only possible next threat
    cheap = sum(1 for u in hand if g.cr(u).d.cost <= 2)
    if cheap >= 3:
        keep = [a for a in inks if g.cr(a[1]).d.cost < 5]
        if keep:
            inks = keep            # Ink 2: with early plays to spare, ink a spare cheap card, not the top end
    lead = g.players[p].lore - g.players[1 - p].lore
    if own >= 7 and lead <= -3 and len(hand) >= 3:
        return "force", inks       # Ink 1: behind, ink buys the bigger turn that changes the race
    return "ink", inks



"""Habits competent players share, used by both AIs as guards around their search (2026-12-09, "play like humans").

Measured with tools/human_gap.py (Megatron and Optimus on Amethyst/Steel CCQ vs Amethyst/Ruby Glasgow, pilots
swapped on the same deals): both AIs stopped inking at 5 with 6-drops in the deck (skipping the ink on 24-42% of
their turns 5-7), and both ended turns with characters at home that could have quested for free.

- ink_target   players ink every turn until they can cast the top of their curve: the highest cost that at least
               4 cards of their own decklist reach (songs left out, they are sung), between 4 and 7
- ink_first    below that target, the ink comes before the turn's plays (except card draw, which finds a better
               card to ink), so playing out the hand never leaves nothing to ink
- free_quest   a ready character that can quest for lore, that no opposing character could banish next turn
               (rules arithmetic, exposed below), quests rather than stay home when the turn ends
"""

def ink_target(g, p):
    """The inkwell size p's deck wants: highest cost reached by 4+ of its own cards (not songs), clamped to 4..7.
    Only p's own cards are read (its decklist is known to it)."""
    pl = g.players[p]
    costs = []
    for z in (pl.deck, pl.hand, pl.play, pl.inkwell, pl.discard):
        for u in z:
            c = g.cr(u)
            costs += [g.cr(x).d.cost for x in [u] + list(getattr(c, "under", ())) if not g.cr(x).d.song]
    costs.sort(reverse=True)
    return max(4, min(7, costs[3] if len(costs) >= 4 else 4))


def below_target(g, p):
    pl = g.players[p]
    return not pl.inked and len(pl.inkwell) < ink_target(g, p)


def ink_first(g, p, actions):
    """Below the ink target and not inked yet: inks, card draw and moves that don't use a card from hand.
    Returns the narrowed list, or the original when there is no ink to make."""
    if not any(a[0] == "ink" for a in actions) or not below_target(g, p):
        return actions
    from .strategy import is_draw
    keep = [a for a in actions if a[0] not in ("play", "shift", "sing", "end", "boost")
            or (a[0] in ("play", "sing") and is_draw(g.cr(a[1]).def_id))]
    return keep or actions


def exposed(g, p, u):
    """Could an opposing character challenge u next turn, banish it and survive? Rules arithmetic (strength,
    willpower, damage, Resist, Evasive) as lorcana/mcts.exposed_quest, except that only printed Evasive protects u:
    "during your turn, this character gains Evasive" (Jafar - Royal Vizier) is gone on the opponent's turn."""
    from .mcts import challenge_damage
    try:
        o = g.opp(p)
        rem = g.willpower(u) - g.cr(u).damage
        my_str = g.strength(u)
        ev = g.cr(u).d.evasive
        for t in g.chars(o):
            if ev and not (g.has_evasive(t) or g.has_alert(t) or g.cr(t).d.evasive or g.cr(t).d.alert):
                continue
            if challenge_damage(g, t, challenging=True) - g.resist(u) >= rem and my_str < g.willpower(t) - g.cr(t).damage:
                return True
    except Exception:
        return True
    return False


def free_quests(g, p, actions):
    """Quests worth lore that no opposing character could punish next turn, best lore first."""
    out = []
    for a in actions:
        if a[0] != "quest":
            continue
        try:
            lv = g.lore_value(a[1])
        except Exception:
            continue
        if lv > 0 and not exposed(g, p, a[1]):
            out.append((lv, a))
    out.sort(key=lambda x: -x[0])
    return [a for _, a in out]


def instead_of_end(g, p, actions):
    """What to do rather than end the turn: a free quest, else None."""
    fq = free_quests(g, p, actions)
    return fq[0] if fq else None

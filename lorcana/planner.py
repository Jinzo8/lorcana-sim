"""P14: a multi-turn combo planner (Optimus, opt-in: LookaheadPolicy(planner=True) or tcg=True).

Chess engines and the look-ahead AI judge a move by the position a turn or two later, so a combo that needs
pieces collected over several turns (Circle of Life -> Prince Phillip, Malicious, Mean, and Scary -> Phillip or
To Wither a Flower) only shows up once it is nearly there. The planner tracks, for each combo the deck holds,
the chance of having every piece and the ink for it within `HORIZON` turns:

    P(assemble) = P(enough ink by then) * prod over missing pieces of P(draw at least one copy in the draws left)

using the exact counts left in our own deck (we know our list, not its order: hypergeometric). Two uses:
- keep_bonus(g, p, u): inking card u loses it; the drop in P(assemble) * value is added to its keep value.
- plan_bonus(g, p, a): an action that spends a set-up piece when the finisher can't follow soon, or that draws
  cards toward a combo, changes P(assemble); the change * value is added to the action's look-ahead score.
"""
from math import comb

HORIZON = 3   # turns ahead (draws) the planner looks

# set-up pieces, the finisher, the ink the finisher line needs, and what assembling it is worth (score units)
COMBOS = [
    {"name": "circle-phillip", "setup": ["9-26"], "finisher": "9-73", "finisher_zones": ("hand", "discard"), "ink": 8, "value": 6.0},
    {"name": "malicious-phillip", "setup": ["10-97"], "finisher": "9-73", "finisher_zones": ("hand",), "ink": 9, "value": 5.0},
    {"name": "malicious-wither", "setup": ["10-97"], "finisher": "13-101", "finisher_zones": ("hand",), "ink": 7, "value": 3.0},
]


def _p_draw_one(copies_left, deck_size, draws):
    """P(at least one of copies_left in the next draws cards of a deck of deck_size)."""
    if copies_left <= 0 or draws <= 0 or deck_size <= 0:
        return 0.0
    draws = min(draws, deck_size)
    return 1.0 - comb(deck_size - copies_left, draws) / comb(deck_size, draws)


def _ids(g, zone):
    return [g.c(u).def_id for u in zone]


def p_assemble(g, p, combo, hand=None, extra_draws=0, horizon=HORIZON):
    """Chance p has the combo's pieces and ink within `horizon` turns."""
    pl = g.players[p]
    hand = _ids(g, pl.hand) if hand is None else hand
    deck = _ids(g, pl.deck)
    n = len(deck)
    draws = horizon + extra_draws
    pieces = list(combo["setup"]) + [combo["finisher"]]
    have_zone = {"hand": hand, "discard": _ids(g, pl.discard), "play": _ids(g, pl.play)}
    p_all = 1.0
    for c in pieces:
        zones = combo["finisher_zones"] if c == combo["finisher"] else ("hand",)
        if any(c in have_zone[z] for z in zones):
            continue
        p_all *= _p_draw_one(deck.count(c), n, draws)
    ink_by_then = len(pl.inkwell) + horizon
    if ink_by_then < combo["ink"]:
        p_all *= 0.0
    return p_all


def _in_deck(g, p, combo):
    pl = g.players[p]
    ids = set(_ids(g, pl.deck + pl.hand + pl.discard + pl.play))
    return combo["finisher"] in ids and any(s in ids for s in combo["setup"])


def keep_bonus(g, p, u):
    """How much worse our combo chances get if card u leaves the hand (inked), in score units."""
    did = g.c(u).def_id
    hand = _ids(g, g.players[p].hand)
    out = 0.0
    for combo in COMBOS:
        if did not in combo["setup"] and did != combo["finisher"]:
            continue
        if not _in_deck(g, p, combo):
            continue
        before = p_assemble(g, p, combo, hand)
        rest = list(hand)
        rest.remove(did)
        # ink grows by one either way; the planner only charges for the lost piece
        after = p_assemble(g, p, combo, rest)
        out += combo["value"] * max(0.0, before - after)
    return out


def plan_bonus(g, p, a):
    """Change in combo value from action a (score units): spending a set-up piece while the finisher can't
    follow within a turn costs; drawing cards toward a missing piece gains."""
    if a[0] not in ("play", "sing", "shift"):
        return 0.0
    did = g.c(a[1]).def_id
    hand = _ids(g, g.players[p].hand)
    out = 0.0
    from .strategy import is_draw
    for combo in COMBOS:
        if not _in_deck(g, p, combo):
            continue
        if did in combo["setup"]:
            ready_now = p_assemble(g, p, combo, hand, horizon=1)
            if ready_now >= 0.99:
                continue   # the finisher follows: this is the combo, the look-ahead scores it
            before = p_assemble(g, p, combo, hand)
            rest = list(hand)
            rest.remove(did)
            after = p_assemble(g, p, combo, rest)
            out -= combo["value"] * max(0.0, before - after)
        elif is_draw(did):
            before = p_assemble(g, p, combo, hand)
            after = p_assemble(g, p, combo, hand, extra_draws=1)
            out += combo["value"] * max(0.0, after - before)
    return out

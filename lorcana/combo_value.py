"""Combo value: what a multi-card combo is worth before it is assembled, as a soft term in the evaluation of
both AIs (Optimus `evaluate`, Megatron playout `score`). No rules about what to ink or keep: a position that
has thrown away a combo piece simply scores lower, so the search learns to hold the pieces by itself.

    value = sum over turns t = 1..HORIZON of  P(line ready on turn t, not before) * payoff * DISC^(t-1)

- P(ready by turn t): every missing piece drawn (hypergeometric, exact counts left in our own deck: we know
  our list, not its order) and enough ink by then (inkwell + one ink a turn).
- payoff: what the finisher would do to the opponent's board now, valued by the caller's own character value
  (Optimus: char_value in score units; Megatron: board lore), so the term grows with the board it answers.

Lines (data, add more here): The Leviathan wipe, by Retro Evolution Device banishing Olaf (Olaf costs 1 less
per action in our discard) or hard-cast for 10. Leviathan banishes opposing characters with total strength
10 or less (if 2+ cards went to our discard that turn; Olaf's banish is one of them, so a small discount).

Built to sit beside a value net: it is one additive feature per side, `potential(g, p, val)`, which a net can
take as an input or which can be blended with the net's win chance like the other evaluation terms.
"""
from math import comb

from .abilities import strength as _strength

OLAF, LEVIATHAN, RETRO = "11-122", "12-125", "11-100"
HORIZON = 3
DISC = 0.75
WIPE_STRENGTH = 10
DISCARD_OK = 0.85   # the wipe needs a 2nd card into the discard that turn (an action, a song): usually there

def _p_draw(copies, deck, draws):
    if copies <= 0 or draws <= 0 or deck <= 0:
        return 0.0
    draws = min(draws, deck)
    return 1.0 - comb(deck - copies, draws) / comb(deck, draws)


def wipe_payoff(g, p, val):
    """Value of the best set of opposing characters with total strength <= 10 (greedy by value per strength)."""
    o = 1 - p
    items = []
    for u in g.chars(o):
        s = max(0, _strength(g, u))
        items.append((val(g, u), s))
    items.sort(key=lambda x: -x[0] / (x[1] + 0.5))
    left, out = WIPE_STRENGTH, 0.0
    for v, s in items:
        if s <= left and v > 0:
            out += v
            left -= s
    return out


def _body(d):
    return d.type == "character" and d.cost >= 8 and d.id != LEVIATHAN


def _ready_by(t, need_draw, deck_ids, n, ink_now, ink_need):
    """P(all missing pieces drawn and the ink there by turn t)."""
    if ink_now + t < ink_need:
        return 0.0
    pr = 1.0
    for c in need_draw:
        pr *= _p_draw(deck_ids.count(c), n, t)
    return pr


def potential(g, p, val, horizon=HORIZON):
    """Expected combo payoff for p over the next `horizon` turns (0 if the deck has no line)."""
    pl = g.players[p]
    if not g.chars(1 - p):
        return 0.0
    hand = [g.cr(u).def_id for u in pl.hand]
    play = [g.cr(u).def_id for u in pl.play]
    if LEVIATHAN in play:
        return 0.0
    deck = [g.cr(u).def_id for u in pl.deck]
    if LEVIATHAN not in hand and LEVIATHAN not in deck:
        return 0.0
    n = len(deck)
    ink_now = len(pl.inkwell)
    actions_disc = sum(1 for u in pl.discard if g.cr(u).d.type == "action")
    olaf_cost = max(0, 9 - actions_disc)
    lev_missing = [] if LEVIATHAN in hand else [LEVIATHAN]

    # Device line body: a character of ours costing 8+ (Olaf, Prince Phillip, Stegmutt) to banish into Leviathan
    def body_cost(d):
        return olaf_cost if d.id == OLAF else d.cost
    bodies_deck = sum(1 for u in pl.deck if _body(g.cr(u).d))
    in_play = any(_body(g.cr(u).d) for u in pl.play)
    hand_bodies = [body_cost(g.cr(u).d) for u in pl.hand if _body(g.cr(u).d)]
    best = [0.0] * (horizon + 1)   # P(ready by turn t), best of the two lines
    for t in range(1, horizon + 1):
        pr = _ready_by(t, lev_missing, deck, n, ink_now, 0)
        dev_in = RETRO in play
        dev_cost = 0 if dev_in else 3
        p_dev_piece = 1.0 if (dev_in or RETRO in hand) else _p_draw(deck.count(RETRO), n, t)
        if in_play:
            o_cost, p_body = 0, 1.0
        elif hand_bodies:
            o_cost, p_body = min(hand_bodies), 1.0
        else:
            o_cost, p_body = olaf_cost, _p_draw(bodies_deck, n, t)
        # one turn: everything at once; two or more: the Device (and the body) can go down earlier
        need = dev_cost + o_cost + 1 if t == 1 else max(dev_cost, o_cost + 1, 1)
        p_dev = pr * p_dev_piece * p_body if ink_now + t >= need else 0.0
        p_hard = pr if ink_now + t >= 10 else 0.0
        best[t] = max(p_dev, p_hard, best[t - 1])
    pay = wipe_payoff(g, p, val)
    if pay <= 0:
        return 0.0
    out = 0.0
    for t in range(1, horizon + 1):
        out += (best[t] - best[t - 1]) * DISC ** (t - 1)
    return out * pay * DISCARD_OK

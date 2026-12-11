"""State and action encodings for the learned value and policy nets (phase 3).

A position is encoded from one player's side, using only what that player can see:
- dense: the learned model's 19 me-minus-them features (lorcana/learned.py), plus the turn number and both
  race clocks (the beatdown/control signal: who is the faster deck right now);
- cards: a bag of (zone, card) indices: my hand, my characters/items/locations in play, the opponent's cards
  in play, and the opponent's discard (what they have already used). The opponent's hand is never encoded.
Each (zone, card) pair gets its own learned weights in the first layer, which is the same as summing one
learned vector per card and zone (a "deep set").

An action is encoded as its kind, the card it uses and, for challenges, the defending card.
"""
import json
import os

from .engine import WIN_LORE

ZONES = ("my_hand", "my_play", "opp_play", "opp_discard")
KINDS = ("end", "play", "quest", "challenge", "sing", "shift", "ability", "gen_ability", "boost", "move", "ink", "other")
_VOCAB = None


def vocab():
    """Card id -> index (0 = unknown card). Built from every deck list, stable order."""
    global _VOCAB
    if _VOCAB is None:
        from .decks import DECKS
        ids = sorted({d for deck in DECKS.values() for d in deck})
        _VOCAB = {d: i + 1 for i, d in enumerate(ids)}
    return _VOCAB


def n_cards():
    return len(vocab()) + 1


def n_sparse():
    return len(ZONES) * n_cards()


def dense(g, p):
    from .learned import features
    f = list(features(g, p))
    me, op = g.players[p], g.players[1 - p]

    def clock(q):
        pl = g.players[q]
        need = max(0, WIN_LORE - pl.lore)
        lore = sum(g.lore_value(u) for u in g.chars(q))
        return min(10.0, need / (lore + 0.6)) if need else 0.0
    f += [min(g.turn, 30) / 10.0, clock(p), clock(1 - p), len(me.deck) / 30.0, len(op.hand)]
    return f


N_DENSE = 19 + 5


def sparse(g, p):
    v = vocab()
    nc = len(v) + 1
    me, op = g.players[p], g.players[1 - p]
    cr = g.cr
    idx = []
    for z, cards in enumerate((me.hand, me.play, op.play, op.discard)):
        base = z * nc
        for u in cards:
            idx.append(base + v.get(cr(u).def_id, 0))
    return idx


def encode(g, p):
    return dense(g, p), sparse(g, p)


# ------------------------------------------------------------------ IR features (roadmap step 8)
# What the cards on each side do, from their typed effect IR (lorcana/ir.py tags), not which cards they are: a
# card the vocabulary has never seen still contributes. Not part of N_DENSE, so trained nets are unchanged; a new
# net opts in by appending ir_dense() to dense().
IR_ZONES = ("my_hand", "my_play", "opp_play")
_TAG_VEC = {}


def card_tags(def_id):
    """The card's IR tag weights as a vector in ir.TAGS order (cached per card)."""
    v = _TAG_VEC.get(def_id)
    if v is None:
        from . import ir
        try:
            t = ir.tags(ir.card_ir(def_id))
        except Exception:
            t = {}
        v = _TAG_VEC[def_id] = [min(4.0, t.get(k, 0.0)) for k in ir.TAGS]
    return v


def n_ir():
    from . import ir
    return len(IR_ZONES) * len(ir.TAGS)


def ir_dense(g, p):
    """Summed tag vectors of my hand, my cards in play and the opponent's cards in play, scaled by 1/4."""
    from . import ir
    n = len(ir.TAGS)
    out = [0.0] * (len(IR_ZONES) * n)
    me, op = g.players[p], g.players[1 - p]
    for z, cards in enumerate((me.hand, me.play, op.play)):
        base = z * n
        for u in cards:
            for i, x in enumerate(card_tags(g.cr(u).def_id)):
                if x:
                    out[base + i] += x / 4.0
    return out


def action_kind(a):
    return KINDS.index(a[0]) if a[0] in KINDS else KINDS.index("other")


def action_cards(g, a):
    """(card index of the acting card, card index of the target) -- 0 when there is none."""
    v = vocab()
    c = t = 0
    if len(a) > 1 and isinstance(a[1], int) and a[1] in g.cards:
        c = v.get(g.cr(a[1]).def_id, 0)
    if a[0] == "challenge" and len(a) > 2 and isinstance(a[2], int) and a[2] in g.cards:
        t = v.get(g.cr(a[2]).def_id, 0)
    return c, t


def encode_action(g, a):
    c, t = action_cards(g, a)
    return action_kind(a), c, t


def save_json(path, obj):
    tmp = path + ".tmp"
    with open(tmp, "w") as f:
        json.dump(obj, f)
    os.replace(tmp, path)

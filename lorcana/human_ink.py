"""How readily real players ink each card, fitted by tools/human_ink.py from duels.ink games
(lorcana/data/human_ink.json). Used by GreedyPolicy.keep_values when the "human_ink" weight is set:
a card players usually ink gets a lower keep value, one they usually keep a higher one.

The model is a choice logit over the inkable cards in hand: score = pref[card] + feat_w . features(card, hand, ink),
where the features describe the card in its position (spare copies, how far its cost is from the next ink level)."""
import json
import os

_FILE = os.path.join(os.path.dirname(__file__), "data", "human_ink.json")
_PREF = None
FEATURES = ("spare_copies", "cost_above_next", "cost_is_next", "cost_is_next2", "cost_below_next", "cost_7plus")
_W = [0.0] * len(FEATURES)


def features(cost, copies, ink):
    """copies: copies of this card in hand (incl. itself); ink: cards in the inkwell before this ink."""
    nxt = ink + 1
    return (min(copies - 1, 2), max(0, cost - nxt - 1), float(cost == nxt), float(cost == nxt + 1),
            float(cost < nxt), float(cost >= 7))


def _load():
    global _PREF, _W
    if _PREF is None:
        try:
            with open(_FILE) as f:
                data = json.load(f)
        except (OSError, ValueError):
            data = {}
        _PREF = data.get("pref", {})
        _W = data.get("feat_w") or _W
    return _PREF


def ink_pref(card_id):
    """> 0: players ink this card more than the average card; < 0: they keep it. 0 when unknown."""
    from .cards import REPRINTS
    pref = _load()
    return pref.get(card_id, pref.get(REPRINTS.get(card_id, card_id), 0.0))


def ink_score(card_id, cost, copies, ink):
    """How readily players ink this card in this position (card preference + position features)."""
    p = ink_pref(card_id)
    return p + sum(w * x for w, x in zip(_W, features(cost, copies, ink)))

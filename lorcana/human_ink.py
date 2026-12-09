"""How readily real players ink each card, fitted by tools/human_ink.py from duels.ink games
(lorcana/data/human_ink.json). Used by GreedyPolicy.keep_values when the "human_ink" weight is set:
a card players usually ink gets a lower keep value, one they usually keep a higher one."""
import json
import os

_FILE = os.path.join(os.path.dirname(__file__), "data", "human_ink.json")
_PREF = None


def _load():
    global _PREF
    if _PREF is None:
        try:
            with open(_FILE) as f:
                _PREF = json.load(f).get("pref", {})
        except (OSError, ValueError):
            _PREF = {}
    return _PREF


def ink_pref(card_id):
    """> 0: players ink this card more than the average card; < 0: they keep it. 0 when unknown."""
    from .cards import REPRINTS
    pref = _load()
    return pref.get(card_id, pref.get(REPRINTS.get(card_id, card_id), 0.0))

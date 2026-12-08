"""P11: matchup-aware card values.

lorcana/data/card_values.json (written by tools/card_values.py) holds, for each deck, opposing deck and card,
how much having the card among the first 10 cards (opening 7 + first 3 draws) moved the win rate, in win
points (shrunk toward 0 when there are few games). The first 10 cards are a fixed-size sample, so the number is
not biased by long games drawing more cards.

card_value(g, p, def_id) is that number for p's deck, averaged over p's belief about the opponent's deck
(lorcana/opponent.py), divided by 10 so a 10-point card is worth about 1 keep-value point (lorcana/ai.py).
Optimus uses it when picking which card to ink (a card that matters in this matchup stays in hand).
"""
import json
import os

_FILE = os.path.join(os.path.dirname(__file__), "data", "card_values.json")
_table = []


def table():
    if not _table:
        try:
            with open(_FILE) as f:
                _table.append({k: v for k, v in json.load(f).items() if not k.startswith("_")})
        except (OSError, ValueError):
            _table.append({})
    return _table[0]


def card_value(g, p, def_id, prior=None):
    t = table()
    if not t:
        return 0.0
    from .strategy import own_deck, opp_posterior
    mine = t.get(own_deck(g, p))
    if not mine:
        return 0.0
    post = opp_posterior(g, p, prior)
    v = 0.0
    for opp, w in post.items():
        if w < 0.02:
            continue
        v += w * mine.get(opp, {}).get(def_id, 0.0)
    return v / 10.0

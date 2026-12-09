"""Fixes from the 2026-12-09 league audit (seed 60000)."""
from tests.test_core_cards import make_game, find

AURORA, MICKEY, CINDERELLA = "9-6", "14-23", "14-138"


def test_aurora_discount_only_for_princess_or_queen():
    g = make_game(p0_play=[AURORA], p0_hand=[MICKEY, CINDERELLA])
    aur, mick, cin = find(g, 0, AURORA), find(g, 0, MICKEY, "hand"), find(g, 0, CINDERELLA, "hand")
    g.do(("quest", aur))                       # ROYAL WELCOME
    assert g.char_cost(0, mick, 1) == 1        # Mickey is no Princess or Queen: full price
    assert g.char_cost(0, cin, 2) == 1
    g.do(("play", mick))
    assert g.char_cost(0, cin, 2) == 1         # playing Mickey doesn't use up the Princess discount
    g.do(("play", cin))
    assert g.players[0].class_discounts == []

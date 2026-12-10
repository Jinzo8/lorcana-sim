"""Fixes from the 2026-12-10 log audit (results/rules-audit/REPORT.md)."""
from lorcana.generic import abil
from tests.test_core_cards import make_game, find

SHERE, PEPITA, LUISA, JAFAR = "14-195", "14-40", "12-62", "9-181"   # Pepita 2/3 Challenger +2, Luisa 0/3 Challenger +2


def _setup(active):
    g = make_game(p0_play=[SHERE, PEPITA], p1_play=[LUISA, PEPITA])
    g.active = active
    for u in g.chars(1 - active):
        g.c(u).exerted = True
    return g


def test_shere_khan_parse():
    ab = abil(SHERE).by_trigger["your_banishes"][0]
    assert ab.trigger == ("your_banishes", None, True) and ab.cond == ("my_turn",) and ab.once


def test_other_character_banishes_on_your_turn_gives_drop():
    g = _setup(0)
    g.do(("challenge", find(g, 0, PEPITA), find(g, 1, LUISA)))   # 4 damage banishes Luisa (3 W)
    assert g.players[0].ink_drops == 1


def test_shere_khan_banishing_himself_gives_no_drop():
    g = _setup(0)
    g.do(("challenge", find(g, 0, SHERE), find(g, 1, LUISA)))    # 4 damage banishes Luisa
    assert g.players[0].ink_drops == 0


def test_no_drop_on_opponents_turn():
    # P1's Luisa (0 S, Challenger +2) challenges P0's exerted Jafar (3/2): each banishes the other on P1's turn
    g = make_game(p0_play=[SHERE, JAFAR], p1_play=[LUISA])
    g.active = 1
    g.c(find(g, 0, JAFAR)).exerted = True
    g.do(("challenge", find(g, 1, LUISA), find(g, 0, JAFAR)))
    assert not g.chars(1)                  # Jafar did banish Luisa
    assert g.players[0].ink_drops == 0

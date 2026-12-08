"""Bodyguard forcing and lorcana/combat.py exceptions."""
from lorcana.combat import adjust
from tests.test_core_cards import make_game, find


def test_quest_risk_waived_when_quest_reaches_lethal():
    g = make_game(p0_play=["14-23"], p1_play=["13-15"])   # Mickey Best in Town (2 lore) vs Gaston (3 str)
    g.players[0].lore = 18
    mickey = find(g, 0, "14-23")
    assert adjust(g, 0, ("quest", mickey), {"q_risk": 1.0}) == 0.0

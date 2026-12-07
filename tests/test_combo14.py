"""Set 14 (Hyperia City) combo look-ahead (feature "combo14", docs/set14-combos.md)."""
from lorcana.ai import GreedyPolicy, combo14_payoff
from lorcana.cards import CARDS
from tests.test_core_cards import make_game, find

JUDY_VIGILANT, POOCH, BIG = "14-206", "9-21", "10-128"   # Judy Always Vigilant, Pluto Friendly Pooch, 8-cost Shere Khan


def _judy_state():
    ink = CARDS[JUDY_VIGILANT].cost + CARDS[POOCH].cost
    g = make_game(p0_hand=[JUDY_VIGILANT, POOCH], p1_play=[BIG], ink=(ink, 7))
    return g, find(g, 0, POOCH, "hand")


def test_cheap_character_sets_up_judy():
    g, pooch = _judy_state()
    assert CARDS[BIG].strength >= 5
    assert combo14_payoff(g, 0, ("play", pooch)) is not None
    judy = find(g, 0, JUDY_VIGILANT, "hand")
    assert combo14_payoff(g, 0, ("play", judy)) is None   # Judy first has no other character played


def test_combo_score_sees_the_banish():
    g, pooch = _judy_state()
    ai = GreedyPolicy(1, feat=("combo14",))
    plain = GreedyPolicy(1)
    a = ("play", pooch)
    assert ai._with_w(ai.score_action, g, 0, a) > plain._with_w(plain.score_action, g, 0, a) + 3


def test_no_payoff_in_hand_means_no_combo():
    g = make_game(p0_hand=[POOCH], p1_play=[BIG])
    assert combo14_payoff(g, 0, ("play", find(g, 0, POOCH, "hand"))) is None

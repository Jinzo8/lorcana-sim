"""Set 14 (Hyperia City) combo look-ahead (feature "combo14", docs/set14-combos.md)."""
from lorcana.ai import GreedyPolicy, combo14_payoff, toulouse_lock_value
from lorcana.cards import CARDS
from tests.test_core_cards import make_game, find

JUDY_VIGILANT, POOCH, BIG = "14-206", "9-21", "10-128"   # Judy Always Vigilant, Pluto Friendly Pooch, 8-cost Shere Khan
COURIER, KARNAGE, TOULOUSE = "14-70", "14-88", "14-182"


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
    plain = GreedyPolicy(1, feat=("no_combo14",))
    a = ("play", pooch)
    assert ai._with_w(ai.score_action, g, 0, a) > plain._with_w(plain.score_action, g, 0, a) + 3


def test_no_payoff_in_hand_means_no_combo():
    g = make_game(p0_hand=[COURIER], p1_play=[BIG])
    assert combo14_payoff(g, 0, ("play", find(g, 0, COURIER, "hand"))) is None


def test_courier_then_karnage_shift():
    g = make_game(p0_hand=[COURIER, KARNAGE], p1_play=[BIG])
    pay = combo14_payoff(g, 0, ("play", find(g, 0, COURIER, "hand")))
    assert pay is not None
    h = g.clone()
    h.do(("play", find(h, 0, COURIER, "hand")))
    assert any(pay(h, b) for b in h.legal_actions())


def test_toulouse_lock_counts_opponent_actions():
    g = make_game(p0_hand=[TOULOUSE], p1_hand=["10-97"])
    h = g.clone()
    h.do(("play", find(h, 0, TOULOUSE, "hand")))
    assert h.players[1].no_actions_until == 0
    assert toulouse_lock_value(h, 0) == 0.0          # no actions seen in their discard yet
    h.move(find(h, 1, "10-97", "hand"), "discard")
    assert toulouse_lock_value(h, 0) > 0

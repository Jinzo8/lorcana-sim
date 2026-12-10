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


DAY_CAMP, HIGGINS = "14-PD1-13", "10-5"   # Judy Hopps - Day Camp Instructor (2), Higgins - Undercover Officer (1)


def test_day_camp_judy_needs_another_character_first():
    """LEND A PAW: "if you played another character this turn" put the top card of your deck into your inkwell."""
    from lorcana.sanity import char_before_after_char
    for first, ink_gain in ((DAY_CAMP, 0), (HIGGINS, 1)):
        g = make_game(p0_hand=[DAY_CAMP, HIGGINS], ink=(3, 3))
        second = HIGGINS if first == DAY_CAMP else DAY_CAMP
        ink0 = len(g.players[0].inkwell)
        g.do(("play", find(g, 0, first, "hand")))
        g.do(("play", find(g, 0, second, "hand")))
        assert len(g.players[0].inkwell) == ink0 + ink_gain
    # picking Day Camp Judy first: play Higgins first instead (both still fit in 3 ink)
    g = make_game(p0_hand=[DAY_CAMP, HIGGINS], ink=(3, 3))
    judy, higgins = ("play", find(g, 0, DAY_CAMP, "hand")), ("play", find(g, 0, HIGGINS, "hand"))
    assert char_before_after_char(g, 0, judy, [judy, higgins], lambda a: True) == higgins
    assert char_before_after_char(g, 0, judy, [judy, higgins], lambda a: False) is None
    assert char_before_after_char(g, 0, higgins, [judy, higgins], lambda a: True) is None
    # not enough ink for both: Judy alone is fine
    g = make_game(p0_hand=[DAY_CAMP, HIGGINS], ink=(2, 3))
    judy, higgins = ("play", find(g, 0, DAY_CAMP, "hand")), ("play", find(g, 0, HIGGINS, "hand"))
    assert char_before_after_char(g, 0, judy, [judy, higgins], lambda a: True) is None

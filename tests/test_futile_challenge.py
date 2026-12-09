"""Optimus's 'futile' option: no suicide chip challenges that nobody can follow up this turn.

    python -m pytest tests/test_futile_challenge.py
"""
from lorcana.sanity import futile_challenge, prune
from tests.test_sim_review_fixes import game, one

URSULA, HADES, ALADDIN, POCAHONTAS = "9-90", "10-56", "13-85", "13-12"   # 1/3, 3/4 (exerted), 3/2, 2/3


def test_lone_chip_challenge_that_loses_the_attacker_is_futile():
    g = game(p0=[URSULA], p1=[{"id": HADES, "dry": True, "exerted": True}])
    a = ("challenge", one(g, 0, URSULA), one(g, 1, HADES))
    assert a in g.legal_actions() and futile_challenge(g, 0, a)
    assert a not in prune(g, 0, g.legal_actions(), futile=True)
    assert a in prune(g, 0, g.legal_actions())               # off unless asked for


def test_chip_challenge_with_a_follow_up_kill_is_kept():
    g = game(p0=[URSULA, ALADDIN], p1=[{"id": HADES, "dry": True, "exerted": True}])
    a = ("challenge", one(g, 0, URSULA), one(g, 1, HADES))   # Ursula 1 + Aladdin 3 = Hades' 4 willpower
    assert not futile_challenge(g, 0, a)



def test_optimus_penalises_futile_challenges_instead_of_banning_them():
    from lorcana.ai import LookaheadPolicy
    g = game(p0=[URSULA], p1=[{"id": HADES, "dry": True, "exerted": True}])
    futile = ("challenge", one(g, 0, URSULA), one(g, 1, HADES))
    quest = ("quest", one(g, 0, URSULA))
    pol = LookaheadPolicy(1)
    pol._wp = 0.0
    assert "futile" not in pol.feat                                  # not pruned: still a legal choice
    assert futile in g.legal_actions()
    assert pol._futile_pens(g, 0, [quest, futile]) == {1: pol.futile_pen}
    pol.futile_pen = 0
    assert pol._futile_pens(g, 0, [quest, futile]) == {}


def test_chip_that_sets_up_a_kill_next_turn_is_not_penalised():
    from lorcana.ai import LookaheadPolicy
    # Pocahontas (2 strength) was just played: she can't challenge now, but next turn she can finish a 3/4 Hades on 3
    g = game(p0=[URSULA, {"id": POCAHONTAS, "dry": False}], p1=[{"id": HADES, "dry": True, "exerted": True, "damage": 1}])
    a = ("challenge", one(g, 0, URSULA), one(g, 1, HADES))
    assert futile_challenge(g, 0, a)
    pol = LookaheadPolicy(1)
    pol._wp = 0.0
    assert pol._futile_pens(g, 0, [a]) == {}

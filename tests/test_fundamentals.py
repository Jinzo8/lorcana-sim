"""The six fundamentals as move nudges (lorcana/fundamentals.py, MOOO's `fund` option).

    python -m pytest tests/test_fundamentals.py
"""
from lorcana import fundamentals as F
from tests.test_sim_review_fixes import game, one

URSULA, HADES, ALADDIN, POCAHONTAS = "9-90", "10-56", "13-85", "13-12"   # 1/3, 3/4, 3/2, 2/3


def test_clock_counts_turns_at_board_rate():
    g = game(p0=[HADES, ALADDIN])
    r = F.rate(g, 0)
    assert r == g.lore_value(one(g, 0, HADES)) + g.lore_value(one(g, 0, ALADDIN)) > 0
    assert F.clock(g, 0) == -(-20 // r)
    assert F.clock(g, 1) == 99                     # an empty board never gets there


def test_clean_kill_is_a_threat_a_trade_is_not():
    g = game(p0=[URSULA, POCAHONTAS], p1=[HADES, ALADDIN])
    urs, poc = one(g, 0, URSULA), one(g, 0, POCAHONTAS)
    assert one(g, 1, HADES) in F.threats(g, urs)    # Hades 3 kills Ursula (3 wp) and takes 1 of 4
    assert one(g, 1, ALADDIN) not in F.threats(g, poc)   # Aladdin kills Pocahontas but dies to her 2


def test_passing_with_ink_and_a_play_up_is_penalised():
    g = game(p0=[URSULA], hand0=[POCAHONTAS], ink0=5)
    acts = g.legal_actions()
    sc = dict(zip(acts, F.logits(g, 0, acts)))
    assert sc[("end",)] < 0
    assert sc[("play", one(g, 0, POCAHONTAS, "hand"))] > 0


def test_clean_kill_beats_losing_the_attacker():
    g = game(p0=[HADES, ALADDIN], p1=[{"id": POCAHONTAS, "dry": True, "exerted": True}])
    poc = one(g, 1, POCAHONTAS)
    clean = F.challenge_value(g, 0, one(g, 0, HADES), poc)      # Hades kills and survives
    trade = F.challenge_value(g, 0, one(g, 0, ALADDIN), poc)    # Aladdin kills and dies
    assert clean > trade


def test_mooo_uses_the_fundamentals():
    from lorcana.bots import bot_config
    assert bot_config("mooo")["kw"]["fund"] > 0


def test_position_counts_an_exposed_character_for_one_turn():
    safe = game(p0=[URSULA], p1=[HADES])
    exposed = game(p0=[{"id": URSULA, "dry": True, "exerted": True}], p1=[HADES])
    assert F.position(exposed, 0) < F.position(safe, 0)     # Hades can banish the exerted Ursula next turn


def test_zach_uses_the_fundamentals_and_looks_further():
    from lorcana.bots import bot_config
    kw = bot_config("zach")["kw"]
    assert kw["fund"] > 0 and kw["extra_turns"] >= 1

"""lorcana/principles.py: the start-of-turn principles assessment (docs/fundamentals.md) and KRISTON."""
import h2h_all as H
from lorcana.bots import bot_config
from lorcana.principles import Assessment, Assessment2, bonus, bonuses, clock, exchange, make_assessment, mulligan_v2
from lorcana.core_principles import bonuses as core_bonuses, ink_choice
from tests.test_core_cards import make_game, find


def test_clock_counts_whole_turns_at_the_board_rate():
    g = make_game(p0_play=["14-23"], p1_play=["13-15"])   # Mickey Best in Town (2 lore) vs Gaston (1 lore)
    g.players[0].lore, g.players[1].lore = 10, 10
    assert clock(g, 0) == 4      # 10 / 2.6 -> 4 turns
    assert clock(g, 1) == 7      # 10 / 1.6 -> 7 turns
    A = Assessment(g, 0)
    assert A.posture == "race"   # our clock is faster


def test_safe_quest_is_encouraged_and_unsafe_quest_charged_when_defending():
    # Mickey (4 willpower) survives Gaston (3 strength); Simba (1 willpower, 3 lore) does not
    g = make_game(p0_play=["14-23", "9-105"], p1_play=["13-15", "9-161", "9-161"])
    g.players[1].lore = 12
    A = Assessment(g, 0)
    mickey, simba = find(g, 0, "14-23"), find(g, 0, "9-105")
    assert A.safe[mickey] and not A.safe[simba]
    assert A.posture == "defend"   # their clock (8 / 5.6 -> 2) beats ours (20 / 5.6 -> 4), and Simba is exposed
    assert bonus(g, 0, ("quest", mickey), A) > 0
    assert bonus(g, 0, ("quest", simba), A) < 0


def test_quest_charge_waived_on_lethal():
    g = make_game(p0_play=["9-105"], p1_play=["13-15"])
    g.players[0].lore, g.players[1].lore = 17, 15
    A = Assessment(g, 0)
    assert bonus(g, 0, ("quest", find(g, 0, "9-105")), A) == 0.0


def test_clean_kill_of_a_quester_beats_a_trade():
    g = make_game(p0_play=["13-15", "9-7"], p1_play=["9-105"])   # Gaston 3/4, The Queen 2/2 vs Simba 1/1, 3 lore
    simba = find(g, 1, "9-105")
    g.cards[simba].exerted = True
    A = Assessment(g, 0)
    gaston, queen = find(g, 0, "13-15"), find(g, 0, "9-7")
    clean = exchange(g, 0, ("challenge", gaston, simba), A)
    assert clean > 0
    assert exchange(g, 0, ("challenge", queen, simba), A) > 0   # Queen survives Simba's 1 damage too


def test_kriston_is_the_first_zach_plus_principles():
    # KRISTON is the ZACH of 2026-12-09 (2 candidates, no fund term) plus the principles; ZACH has moved on since
    v1, k = bot_config("kriston-v1"), bot_config("kriston")
    assert {kk: v for kk, v in k["kw"].items() if kk not in ("pv", "core")} == v1["kw"]
    assert k["kw"]["pv"] == 2 and k["kw"]["core"] == 1.0 and "pv" not in v1["kw"] and "core" not in v1["kw"]
    assert H.make(k, 1).principles == 1.0 and H.make(bot_config("zach"), 1).principles == 0.0
    assert H.make(k, 1).pv == 2 and H.make(v1, 1).pv == 1


def test_v2_assessment_answers_the_new_questions():
    # Gaston (3 strength) can banish Simba (1 willpower, 3 lore): principle 11's coverage and principle 9's exposure
    g = make_game(p0_play=["13-15"], p1_play=["9-105"])
    A = make_assessment(g, 0, 2)
    assert isinstance(A, Assessment2) and A.covered == 1
    B = make_assessment(g, 1, 2)
    assert B.exposed          # Gaston can banish Simba, the whole board of P1
    # principle 10 + 11: value counts the questers a character covers, not its cost
    gaston = find(g, 0, "13-15")
    assert A.value(g, gaston) > Assessment(g, 0).value(g, gaston) - 0.1 * g.cr(gaston).d.cost


def test_core_quest_waits_for_a_good_challenge():
    # principle 12 (shared core, lorcana/core_principles.py): Gaston has a clean kill on an exerted Simba, so
    # questing with him first is charged
    g = make_game(p0_play=["13-15"], p1_play=["9-105"])
    simba = find(g, 1, "9-105")
    g.cards[simba].exerted = True
    gaston = find(g, 0, "13-15")
    g.players[0].lore = 16        # racing (not the flip window, where scoring comes first)
    A = make_assessment(g, 0, 2)
    assert A.posture == "race"
    acts = [("quest", gaston), ("challenge", gaston, simba), ("end",)]
    assert bonuses(g, 0, acts, A, 2)[1] > 0
    assert core_bonuses(g, 0, acts, A)[0] == -0.5
    assert core_bonuses(g, 0, acts, None)[0] == -0.5     # STARSCREEN: no assessment of its own


def test_v1_bonuses_are_the_old_bonus():
    g = make_game(p0_play=["14-23", "9-105"], p1_play=["13-15", "9-161", "9-161"])
    g.players[1].lore = 12
    A = Assessment(g, 0)
    acts = [("quest", find(g, 0, "14-23")), ("quest", find(g, 0, "9-105")), ("end",)]
    assert bonuses(g, 0, acts, A, 1) == [bonus(g, 0, a, A, acts) for a in acts]


def test_mulligan_v2_keeps_one_uninkable_when_the_ink_floor_is_met():
    g = make_game()
    hand = list(g.players[0].hand)[:7]
    D = lambda u: g.cr(u).d
    unink = [u for u in hand if not D(u).inkable]
    back = mulligan_v2(g, 0, hand, unink)
    if unink and sum(1 for u in hand if D(u).inkable) >= 4:
        assert len(back) == len(unink) - 1
    else:
        assert back == unink


def test_core_ink_keeps_the_last_card_mid_game():
    g = make_game(p0_play=["13-15"])
    me = g.players[0]
    if not me.hand:
        u = me.deck.pop()
        g.cards[u].zone = "hand"
        me.hand.append(u)
    del me.hand[1:]
    g.turn = 9 if g.first == 0 else 10     # own turn 5
    inks = [("ink", u) for u in me.hand]
    assert ink_choice(g, 0, inks, inks + [("end",)])[0] == "skip"

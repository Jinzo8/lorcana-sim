"""lorcana/principles.py: the start-of-turn principles assessment (docs/fundamentals.md) and KRISTON."""
import h2h_all as H
from lorcana.bots import bot_config
from lorcana.principles import Assessment, bonus, clock, exchange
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


def test_kriston_is_zach_plus_principles():
    z, zp = bot_config("zach"), bot_config("kriston")
    assert {k: v for k, v in zp["kw"].items() if k != "principles"} == z["kw"]
    assert H.make(zp, 1).principles == 1.0 and H.make(z, 1).principles == 0.0

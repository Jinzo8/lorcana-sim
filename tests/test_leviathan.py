"""Emerald/Ruby Leviathan plan for Optimus (lorcana/leviathan.py)."""
from lorcana.ai import LookaheadPolicy
from lorcana.engine import GameOver
from lorcana.leviathan import OLAF, LEVIATHAN, RETRO, combo_turn, is_leviathan_deck
from tests.test_core_cards import make_game, find

IMPROVISE, INNER = "9-96", "12-129"
FANG, HIGGINS, NICK = "11-10", "10-5", "14-RPH-5"   # 4 + 2 + 3 strength: Leviathan can banish all three


def wipe_board(ink=2):
    """P0: Olaf (dry) and Retro Evolution Device in play, Leviathan and two cheap actions in hand."""
    g = make_game(p0_play=[OLAF, RETRO], p0_hand=[LEVIATHAN, IMPROVISE, INNER], p1_play=[FANG, HIGGINS, NICK],
                  ink=(ink, 7))
    return g


def play_turn(g, pol):
    g.policies = [pol, g.policies[1]]
    try:
        for _ in range(60):
            a = pol.choose_action(g, 0, g.legal_actions())
            if a[0] == "end":
                break
            g.do(a)
            g.state_check()
    except GameOver:
        pass


def test_deck_detected():
    g = wipe_board()
    assert is_leviathan_deck(g, 0) and not is_leviathan_deck(g, 1)


def test_combo_line_found():
    g = wipe_board()
    pol = LookaheadPolicy(1)
    a = combo_turn(pol, g, 0, g.legal_actions())
    assert a is not None
    # Olaf is about to be banished by the Device: it quests first
    assert a == ("quest", find(g, 0, OLAF))


def test_turn_wipes_board():
    for seed in range(1, 4):
        g = wipe_board()
        play_turn(g, LookaheadPolicy(seed))
        assert not g.chars(1), seed
        assert any(g.cr(u).def_id == LEVIATHAN for u in g.chars(0))
        assert g.players[0].lore >= 2   # Olaf quested before turning into Leviathan


def test_no_wipe_without_fuel():
    """With no ink for the cantrips, only Olaf goes to the discard: Leviathan's ability doesn't trigger, so no line."""
    g = wipe_board(ink=0)
    assert combo_turn(LookaheadPolicy(1), g, 0, g.legal_actions()) is None


def test_off_switch():
    g = wipe_board()
    pol = LookaheadPolicy(1, er_plan=False)
    pol.choose_action(g, 0, g.legal_actions())
    assert "er_plan" not in pol.w
    on = LookaheadPolicy(1)
    on.choose_action(g, 0, g.legal_actions())
    assert on.w.get("er_plan") and on.w.get("er_seat") == 0

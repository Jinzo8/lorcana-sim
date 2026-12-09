"""Play-like-people guards shared by both AIs (lorcana/humanlike.py, 2026-12-09).

    python -m pytest tests/test_humanlike.py
"""
from lorcana.ai import LookaheadPolicy
from lorcana.decks import EXTRA_DECKS
from lorcana.engine import Game
from lorcana.humanlike import ink_target, ink_first, instead_of_end
from lorcana.mcts import MCTSPolicy
from tests.test_core_cards import make_game, find


def test_ink_target_is_the_curve_top():
    g = Game([EXTRA_DECKS["amethyst-steel-ccq"], EXTRA_DECKS["amethyst-ruby-glasgow"]],
             [MCTSPolicy(1), LookaheadPolicy(2)], seed=1, first=0)
    assert ink_target(g, 0) == 6   # 4 Demona - Scourge of the Wyvern Clan
    assert ink_target(g, 1) == 6


def test_ink_comes_before_plays_below_the_target():
    g = make_game(p0_hand=["14-40", "9-181"], ink=(3, 3))   # Pepita, Jafar: both castable, both inkable
    acts = g.legal_actions()
    assert any(a[0] == "play" for a in acts)
    kept = ink_first(g, 0, acts)
    assert kept and all(a[0] == "ink" for a in kept)
    g.players[0].inked = True   # inked already: no change
    acts = g.legal_actions()
    assert ink_first(g, 0, acts) == acts


def test_free_quest_instead_of_ending():
    g = make_game(p0_play=["9-181"])   # Jafar 3/2, nothing on the other side
    q = instead_of_end(g, 0, g.legal_actions())
    assert q == ("quest", find(g, 0, "9-181"))


def test_no_free_quest_into_a_punisher():
    g = make_game(p0_play=["9-181"], p1_play=["12-49"])   # Mrs. Incredible 5/6 banishes Jafar and survives
    assert instead_of_end(g, 0, g.legal_actions()) is None

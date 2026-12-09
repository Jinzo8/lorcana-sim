"""Stronger-than-human options built on the human policy net: human_k (extra search candidates),
human_floor (clipped prior) and human_roll (HumanGreedy replies inside the rollouts)."""
from lorcana.ai import GreedyPolicy, HumanGreedy, LookaheadPolicy
from lorcana.decks import DECKS
from lorcana.engine import Game, GameOver


def _game(pols, seed=3):
    names = list(DECKS)
    return Game([DECKS[names[0]], DECKS[names[2]]], pols, seed=seed)


def test_human_greedy_plays_a_whole_game():
    g = _game([HumanGreedy(1, c=3.0), HumanGreedy(2, c=3.0)])
    g.play_game()
    assert g.ended


def _turns(g, n):
    g.setup()
    try:
        for _ in range(n):
            if g.ended:
                break
            g.take_turn()
    except GameOver:
        pass


class _Check(LookaheadPolicy):
    def choose_action(self, g, p, actions):
        a = super().choose_action(g, p, actions)
        assert a in actions
        return a


def test_lookahead_options_play_legal_moves():
    for kw in ({"human_k": 2}, {"human_floor": -2.0}, {"human_roll": 3.0}, {"human_roll": 3.0, "human_roll_both": True}):
        g = _game([_Check(1, **kw), GreedyPolicy(2)], seed=5)
        _turns(g, 6)
        assert g.turn >= 1

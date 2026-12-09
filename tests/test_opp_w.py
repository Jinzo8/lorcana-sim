"""LookaheadPolicy(opp_w=...): the rollout opponent plays with other weights."""
from lorcana.ai import HUMAN_OPP_W, LookaheadPolicy
from lorcana.decks import DECKS
from lorcana.engine import Game


def test_human_opponent_model_plays_a_game():
    assert LookaheadPolicy(1, opp_w="human").opp_w == HUMAN_OPP_W
    assert LookaheadPolicy(1).opp_w is None
    names = list(DECKS)[:2]
    g = Game([DECKS[names[0]], DECKS[names[1]]], [LookaheadPolicy(1, opp_w="human", samples=1, top_k=2),
                                                  LookaheadPolicy(2, samples=1, top_k=2)], seed=3, first=0)
    g.play_game()
    assert g.ended

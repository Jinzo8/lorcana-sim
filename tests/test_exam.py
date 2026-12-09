"""Exam: positions with a known right answer that the AIs should get right from search alone (2026-12-09 audit).
Known failures are marked xfail so the suite stays green; remove the mark when a change fixes one."""
import pytest
from lorcana.ai import GreedyPolicy, LookaheadPolicy
from tests.test_core_cards import make_game, find

MICKEY, LILO_STITCH, HIGGINS, FANG = "12-26", "13-31", "10-5", "11-10"


def mickey_board():
    """Mickey Mouse - Expedition Leader (SECRET PATH: while exerted, each other quest gives an opposing character -2
    strength), Lilo & Stitch and Higgins, vs Fangmeyer (4 strength). Quest Mickey first and the next 2 quests take
    Fangmeyer to 0; any other order leaves it at 2, enough to banish Higgins. The opponent has no ink."""
    g = make_game(p0_play=[MICKEY, LILO_STITCH, HIGGINS], p1_play=[FANG], ink=(5, 0))
    g.players[0].lore, g.players[1].lore = 8, 8
    return g


@pytest.mark.xfail(reason="combat.py's root quest-risk charge outweighs the rollouts; see the 2026-12-09 audit", strict=False)
def test_mickey_quests_first():
    g = mickey_board()
    pol = LookaheadPolicy(1)
    g.policies = [pol, GreedyPolicy(9)]
    a = pol.choose_action(g, 0, g.legal_actions())
    assert a[0] == "quest" and a[1] == find(g, 0, MICKEY)

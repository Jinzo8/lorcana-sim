"""Rush lets a character challenge the turn it is played, not quest or sing (rules 8.9)."""
from tests.test_core_cards import make_game, find

TARAN = "11-44"       # Taran - Magically Armed (Rush)
TARGET = "14-23"      # Mickey Mouse - Best in Town (0 strength)


def test_rush_can_challenge_but_not_quest_when_played():
    g = make_game(p0_hand=[TARAN], p1_play=[TARGET])
    tgt = find(g, 1, TARGET)
    g.cards[tgt].exerted = True
    taran = find(g, 0, TARAN, "hand")
    g.do(("play", taran))
    acts = [a for a in g.legal_actions() if len(a) > 1 and a[1] == taran]
    assert any(a[0] == "challenge" for a in acts)
    assert not any(a[0] == "quest" for a in acts)
    assert not g.is_dry(taran) and g.can_challenge_now(taran)

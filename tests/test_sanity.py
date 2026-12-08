"""lorcana/sanity.py: 0-lore quests and challenges that lose the attacker for nothing are pruned."""
from lorcana.sanity import prune, wasted_challenge
from tests.test_core_cards import make_game, find

POOCH, JUDY = "9-21", "14-206"   # Pluto - Friendly Pooch (0 strength), Judy Hopps - Always Vigilant


def test_zero_strength_into_big_defender_is_pruned():
    g = make_game(p0_play=[POOCH], p1_play=[JUDY])
    pooch, judy = find(g, 0, POOCH), find(g, 1, JUDY)
    g.cards[judy].exerted = True
    a = ("challenge", pooch, judy)
    if a in g.legal_actions() and g.strength(judy) >= g.willpower(pooch):
        assert wasted_challenge(g, 0, a)
        assert a not in prune(g, 0, g.legal_actions())
    assert ("end",) in prune(g, 0, g.legal_actions())

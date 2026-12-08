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


THOMAS, AURORA, HIGGINS, LILO_BUNDLED = "11-1", "9-6", "10-5", "11-195"


def test_zero_strength_challenge_that_survives_is_pruned():
    # Thomas - Wide-Eyed Recruit (0/4) into Aurora - Holding Court (1/2): Thomas lives, deals 0, gains nothing
    g = make_game(p0_play=[THOMAS], p1_play=[AURORA])
    thomas, aurora = find(g, 0, THOMAS), find(g, 1, AURORA)
    g.cards[aurora].exerted = True
    a = ("challenge", thomas, aurora)
    assert a in g.legal_actions()
    assert wasted_challenge(g, 0, a)
    assert a not in prune(g, 0, g.legal_actions())


def test_shield_pop_is_kept():
    # Higgins (2 strength) into Lilo - Bundled Up: EXTRA LAYERS prevents the damage, but the shield is used up
    g = make_game(p0_play=[HIGGINS], p1_play=[LILO_BUNDLED])
    hig, lilo = find(g, 0, HIGGINS), find(g, 1, LILO_BUNDLED)
    g.cards[lilo].exerted = True
    a = ("challenge", hig, lilo)
    assert a in g.legal_actions()
    assert not wasted_challenge(g, 0, a)


def test_megatron_discard_defaults():
    from lorcana.mcts import default_options
    g = make_game(p0_hand=[THOMAS, "13-81", "10-235"])   # costs 1, 3, 6
    hand = list(g.players[0].hand)
    cheap = [u for u in hand if g.cards[u].def_id == THOMAS]
    assert default_options(g, 0, "discard_own", hand, discard="cheap") == cheap
    assert set(default_options(g, 0, "discard_own", hand, discard="notmax")) == {u for u in hand if g.cards[u].def_id != "10-235"}
    assert default_options(g, 0, "discard_own", hand) == []   # off by default

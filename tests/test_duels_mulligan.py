from lorcana import duels_mulligan as DM
from lorcana.decks import DECKS


def test_deck_key_matches_our_lists():
    for name in ("porfiry", "amber-steel-worlds", "circle-of-life-worlds", "detectives-worlds"):
        assert DM.deck_key(DECKS[name]) == name


def test_keeps_what_players_keep():
    # Higgins is kept ~81% of the time, Fangmeyer ~4%
    hand = ["10-5", "11-10"]
    assert DM.choose_bottom(hand, "porfiry", True) == [1]


def test_no_data_returns_none():
    assert DM.choose_bottom(["10-5"], "porfiry-v1", True) is None

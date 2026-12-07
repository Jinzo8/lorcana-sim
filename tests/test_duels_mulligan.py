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


def test_whole_hand_keeps_good_and_bottoms_fangmeyer():
    import random
    from collections import Counter
    deck = DECKS["porfiry"]
    hand = ["10-5", "14-9", "14-PD1-13", "14-RPH-5", "10-D23-14", "11-10", "11-10"]
    lib = list((Counter(deck) - Counter(hand)).elements())
    back = DM.choose_bottom_hand(hand, lib, True, "porfiry", model_deck="porfiry", rng=random.Random(1))
    assert 0 in [i for i in range(7) if i not in back]   # Higgins kept
    assert 5 in back and 6 in back                     # both Fangmeyers bottomed

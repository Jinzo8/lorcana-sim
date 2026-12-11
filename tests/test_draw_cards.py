"""To-hand cards the generic parser used to skip, found by replaying full-hand human games
(results/spectate-2026-12-10/draw.md)."""
from tests.test_core_cards import make_game, find

HFIG, TRAMP, LADY, THOMAS, MOWGLI = "3-161", "7-10", "7-28", "11-1", "10-19"


def test_how_far_ill_go_takes_one_and_inks_the_other():
    g = make_game(p0_hand=[HFIG])
    pl = g.players[0]
    top2 = pl.deck[:2]
    hand, ink, deck = len(pl.hand), len(pl.inkwell), len(pl.deck)
    g.do(("play", find(g, 0, HFIG, "hand")))
    assert len(pl.hand) == hand - 1 + 1 and len(pl.inkwell) == ink + 1 and len(pl.deck) == deck - 2
    took = [u for u in top2 if u in pl.hand]
    inked = [u for u in top2 if u in pl.inkwell]
    assert len(took) == 1 and len(inked) == 1 and g.c(inked[0]).exerted


def test_tramp_draws_and_discards_per_other_character():
    g = make_game(p0_play=[THOMAS, MOWGLI], p0_hand=[TRAMP, THOMAS])
    pl = g.players[0]
    deck, discard, hand = len(pl.deck), len(pl.discard), len(pl.hand)
    g.do(("play", find(g, 0, TRAMP, "hand")))
    assert len(pl.deck) == deck - 2 and len(pl.discard) == discard + 2 and len(pl.hand) == hand - 1


def test_lady_returns_two_cheap_characters():
    g = make_game(p0_play=[THOMAS, MOWGLI, THOMAS], p0_hand=[LADY])
    pl = g.players[0]
    for u in list(pl.play):      # three characters with cost 2 or less, straight to the discard
        g.move(u, "discard")
    hand = len(pl.hand)
    g.do(("play", find(g, 0, LADY, "hand")))
    assert len(pl.discard) == 1 and len(pl.hand) == hand - 1 + 2

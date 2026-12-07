"""Fixes found by Megatron vs Optimus logs on the newest decks (Princess Aggro, Emerald/Ruby Leviathan,
Emerald/Amethyst Retro Evolution Device), 2026-12-07.

    python -m pytest tests/
"""
from lorcana import duels_mulligan as DM
from lorcana.cards import canon
from lorcana.decks import DECKS
from tests.test_core_cards import make_game, find


def _to_discard(g, p, did, n):
    from lorcana.engine import CardInst
    pl = g.players[p]
    uid = max(g.cards) + 1
    for i in range(n):
        g.cards[uid + i] = CardInst(uid + i, did, p, zone="discard", entered_turn=0)
        g._owned.add(uid + i)
        pl.discard.append(uid + i)


def test_olaf_and_stegmutt_cost_less_per_card_in_discard():
    g = make_game(p0_hand=["11-122", "11-79"])
    olaf, steg = find(g, 0, "11-122", "hand"), find(g, 0, "11-79", "hand")
    assert (g.char_cost(0, olaf, 9), g.char_cost(0, steg, 8)) == (9, 8)
    _to_discard(g, 0, "9-96", 4)       # Improvise (action)
    _to_discard(g, 0, "11-100", 3)     # Retro Evolution Device (item)
    assert (g.char_cost(0, olaf, 9), g.char_cost(0, steg, 8)) == (5, 5)


def test_calming_words_stops_every_character_challenging():
    from lorcana.generic import abil
    eff = abil("11-22").by_trigger["play"][0].effects[0]
    assert eff[0] == "cant" and eff[1]["scope"] == "each" and "side" not in eff[1]


def test_retro_device_needs_an_upgrade_in_hand():
    g = make_game(p0_play=["11-100", "13-81"])                 # device + Tod (3)
    dev = find(g, 0, "11-100")
    assert not any(a[0] == "gen_ability" and a[1] == dev for a in g.legal_actions())
    g = make_game(p0_play=["11-100", "13-81"], p0_hand=["10-56"])   # + Hades (5) in hand
    dev = find(g, 0, "11-100")
    act = next(a for a in g.legal_actions() if a[0] == "gen_ability" and a[1] == dev)
    g.do(act)
    assert g.cards[find(g, 0, "10-56")].zone == "play"


def test_retro_device_picks_the_biggest_upgrade():
    g = make_game(p0_play=["11-100", "13-81", "11-122"], p0_hand=["10-56", "12-125"])  # Tod, Olaf; Hades, Leviathan
    dev = find(g, 0, "11-100")
    g.do(next(a for a in g.legal_actions() if a[0] == "gen_ability" and a[1] == dev))
    assert g.cards[find(g, 0, "12-125")].zone == "play"       # Olaf (9) -> The Leviathan (10)


def test_princess_aggro_is_not_mulliganed_as_amber_steel():
    assert DM.deck_key([canon(c) for c in DECKS["princess-aggro-worlds"]]) is None
    for name in ("porfiry", "porfiry-v1", "amber-steel-worlds", "circle-of-life-worlds", "detectives-worlds"):
        assert DM.deck_key([canon(c) for c in DECKS[name]]) is not None
    for name in ("princess-aggro-worlds", "emerald-ruby-worlds", "emerald-amethyst-red"):
        assert DM.panel_values([canon(c) for c in DECKS[name]])

"""ink_v2: actions, songs and combo pieces valued fairly when inking / discarding, and Sing Together groups."""
from lorcana.ai import (CIRCLE, MMS, PHILLIP, LookaheadPolicy, char_value_static, combo_keep_bonus,
                        ink_card_value)
from lorcana.cards import CARDS
from tests.test_core_cards import find, make_game

KARNAGE, CHERNABOG, MEILIN, TOD = "14-88", "11-77", "13-16", "13-81"


def test_action_valued_like_a_character_of_its_cost():
    mms, tod = CARDS[MMS], CARDS[TOD]           # both cost 3
    assert char_value_static(mms) < char_value_static(tod) - 1       # the old bias: 1.9 vs 3.25
    assert ink_card_value(mms, {}) >= ink_card_value(tod, {})        # now an average 3-cost card (4.6)


def test_combo_bonus_needs_partner_and_splits_copies():
    g = make_game(p0_hand=[CIRCLE, PHILLIP, TOD])
    with_partner = combo_keep_bonus(g, 0, find(g, 0, CIRCLE, "hand"), g.players[0].hand)
    g2 = make_game(p0_hand=[CIRCLE, TOD])
    alone = combo_keep_bonus(g2, 0, find(g2, 0, CIRCLE, "hand"), g2.players[0].hand)
    assert with_partner > alone > 0
    g3 = make_game(p0_hand=[CIRCLE, CIRCLE, PHILLIP])
    spare = combo_keep_bonus(g3, 0, find(g3, 0, CIRCLE, "hand"), g3.players[0].hand)
    assert spare < with_partner / 2
    assert combo_keep_bonus(g, 0, find(g, 0, TOD, "hand"), g.players[0].hand) == 0.0


def ink_pick(g, feat):
    pol = LookaheadPolicy(1, feat=feat)
    pol.simulating = True     # skip the value-net term: test the keep values alone
    acts = g.legal_actions()
    inks = [a for a in acts if a[0] == "ink"]
    return g.cards[pol.choose_ink(g, 0, inks, acts)[1]].def_id


def test_circle_kept_with_partner_but_not_banned():
    g = make_game(p0_hand=[CIRCLE, PHILLIP, TOD, MEILIN], ink=(2, 2))
    assert ink_pick(g, ("ink_v2",)) != CIRCLE
    g = make_game(p0_hand=[CIRCLE, "13-101"], ink=(2, 2))   # To Wither a Flower is uninkable
    assert ink_pick(g, ("ink_v2",)) == CIRCLE     # the only inkable card still goes in: a soft value, not a ban


def test_sing_together_offers_cheap_groups():
    g = make_game(p0_play=[KARNAGE, CHERNABOG, MEILIN], p0_hand=[CIRCLE], ink=(0, 0))
    opts = g.singer_options(0, CARDS[CIRCLE])
    assert opts, opts
    lore = [sum(g.lore_value(u) for u in o) for o in opts]
    kar = find(g, 0, KARNAGE)
    assert any(kar not in o for o in opts)        # Chernabog + Meilin is enough; Karnage can quest
    assert min(lore) < sum(g.lore_value(u) for u in (kar, find(g, 0, CHERNABOG)))

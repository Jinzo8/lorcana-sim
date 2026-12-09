"""Second pass of the 2026-12-09 hard-rules audit."""
from lorcana.ai import GreedyPolicy, LookaheadPolicy
from lorcana.hardrules import opp_threat
from lorcana.strategy import wipe_reach
from tests.test_core_cards import make_game, find

HIGGINS, NICK, FANG, RECKLESS_GASTON = "10-5", "14-RPH-5", "11-10", "9-115"
MMS, WITHER, PHILLIP, DON = "10-97", "13-101", "9-73", "14-88"


def test_wipe_reach():
    assert wipe_reach(MMS) == 1          # 1 damage to each opposing character
    assert wipe_reach(DON) == 1
    assert wipe_reach(WITHER) == 3       # 2 damage to damaged characters, after a ping
    assert wipe_reach(PHILLIP) == 99     # banishes


def test_songs_and_shifts_looked_ahead_by_default():
    assert set(LookaheadPolicy(1).all_kinds) == {"sing", "shift"}


def test_exert_effect_skips_exerted_targets():
    g = make_game(p1_play=[FANG, HIGGINS])
    fang, hig = find(g, 1, FANG), find(g, 1, HIGGINS)
    g.cards[fang].exerted = True
    pol = GreedyPolicy(1)
    assert pol.choose(g, 0, "debuff", [fang, hig], {"exert": True, "may": False}) == hig
    assert pol.choose(g, 0, "debuff", [fang, hig], {"may": False}) == fang   # other debuffs: most valuable


def test_opp_threat_skips_reckless():
    g = make_game(p1_play=[RECKLESS_GASTON, HIGGINS])
    g.players[1].lore = 10
    assert opp_threat(g, 0) == 11


def test_ink_from_hand_uses_keep_values():
    g = make_game(p0_hand=[HIGGINS, NICK, FANG])
    pol = GreedyPolicy(1)
    hand = list(g.players[0].hand)
    kv = pol.keep_values(g, 0, hand, len(g.players[0].inkwell))
    assert pol.choose(g, 0, "ink_from_hand", hand, {"may": True}) == min(hand, key=kv)

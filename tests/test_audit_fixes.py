"""Fixes from the 2026-12-09 audit of hard rules that block human-like play."""
from lorcana.ai import GreedyPolicy, threatened, _attackers
from lorcana.hardrules import lethal_defense
from tests.test_core_cards import make_game, find

FANG, GASTON, NICK, HIGGINS, STITCH, MICKEY = "11-10", "13-15", "14-RPH-5", "10-5", "13-180", "12-26"
CLAWHAUSER, CIRCLE, RECKLESS_GASTON = "14-15", "9-26", "9-115"


def test_even_trade_is_not_a_threat():
    # Nick (3/2) can banish an exerted Higgins (2/2) but dies doing it, and Nick is worth more: no threat
    g = make_game(p0_play=[HIGGINS], p1_play=[NICK])
    h = find(g, 0, HIGGINS)
    g.cards[h].exerted = True
    assert not threatened(g, h)
    assert threatened(g, h, old=True)       # the first version counted it


def test_free_kill_is_a_threat():
    g = make_game(p0_play=[HIGGINS], p1_play=[FANG])
    h = find(g, 0, HIGGINS)
    g.cards[h].exerted = True
    assert threatened(g, h)


def test_exerted_bodyguard_protects():
    g = make_game(p0_play=[HIGGINS, CLAWHAUSER], p1_play=[FANG])
    h, bg = find(g, 0, HIGGINS), find(g, 0, CLAWHAUSER)
    g.cards[h].exerted = True
    assert threatened(g, h)                  # Clawhauser ready: no protection
    g.cards[bg].exerted = True
    assert not threatened(g, h)


def test_attackers_shape():
    g = make_game(p0_play=[HIGGINS], p1_play=[FANG])
    (a, reach, dmg, left, res), = _attackers(g, 1)
    assert dmg == 4 and left == 4 and res == 0


def test_sing_together_offers_cheap_groups():
    g = make_game(p0_play=[FANG, GASTON, MICKEY, NICK, HIGGINS, STITCH], p0_hand=[CIRCLE])
    song = find(g, 0, CIRCLE, zone="hand")
    groups = [a[2] for a in g.legal_actions() if a[0] == "sing" and a[1] == song]
    assert len(groups) > 1
    fang = find(g, 0, FANG)
    assert any(fang not in grp for grp in groups)    # the 2-lore Fangmeyer can stay ready to quest
    assert len({frozenset(grp) for grp in groups}) == len(groups)
    for grp in groups:
        vals = [g.cards[u].d.cost for u in grp]
        assert sum(vals) >= 8 and sum(vals) - min(vals) < 8              # no member to spare
    # least lore exerted first
    lore = [sum(g.cards[u].d.lore for u in grp) for grp in groups]
    assert lore == sorted(lore)


def test_reckless_must_challenge():
    g = make_game(p0_play=[RECKLESS_GASTON], p1_play=[HIGGINS])
    assert ("end",) in g.legal_actions()     # nothing to challenge
    g.cards[find(g, 1, HIGGINS)].exerted = True
    acts = g.legal_actions()
    assert ("end",) not in acts and any(a[0] == "challenge" for a in acts)


def test_lethal_defense_uses_the_cheapest_plan():
    """P1 at 17 with Mickey (2 lore, exerted) and Stitch (1, exerted): 20 next turn. One challenge on Mickey is
    enough; Gaston (1 lore) should take it, keeping Fangmeyer (2 lore) to quest, and no overkill on Stitch."""
    g = make_game(p0_play=[GASTON, FANG], p1_play=[MICKEY, STITCH])
    g.players[0].lore, g.players[1].lore = 5, 17
    for d in (MICKEY, STITCH):
        g.cards[find(g, 1, d)].exerted = True
    a = lethal_defense(g, 0, g.legal_actions())
    assert a is not None and a[0] == "challenge"
    assert a[1] == find(g, 0, GASTON) and a[2] == find(g, 1, MICKEY)


def test_optional_ink_cost_declined_when_it_blocks_a_play():
    g = make_game(p0_hand=[FANG])          # 7 ink, Fangmeyer costs 5
    pol = GreedyPolicy(1)
    pol.simulating = True                  # heuristic path (no effect list to try)
    assert pol.choose(g, 0, "may_pay", [True, False], {"amount": 3}) is False
    assert pol.choose(g, 0, "may_pay", [True, False], {"amount": 2}) is True

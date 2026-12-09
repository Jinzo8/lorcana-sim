"""Rules fixes from the 2026-12-09 random-deck playtest.

    python -m pytest tests/test_playtest_fixes.py
"""
from lorcana import abilities as A
from tests.test_sim_review_fixes import game, names, one

DONALD, BROM, KHAN_STADIUM, TOD = "10-121", "10-127", "14-136", "11-90"   # Brom: ruby 5/4/1; Tod: emerald
DAISY, LI_SHANG = "10-158", "10-145"                                       # Li Shang - Seasoned: sapphire
MINNIE, TINK, VIRANA = "10-35", "13-56", "9-82"                            # Tinker Bell: amethyst 2/2; Virana 5/5
PLUTO, LI_SHANG_STEEL = "10-191", "9-193"
GOOFY = "10-91"
WASABI, PIZZA_PLANET, QUEEN = "14-125", "12-102", "9-23"


# ------------------------------------------------ ink-color "Champion" filters match the card's ink
def test_donald_ruby_champion_buffs_other_ruby_characters():
    g = game(p0=[DONALD, BROM, TOD])
    assert g.strength(one(g, 0, BROM)) == 6
    assert g.strength(one(g, 0, TOD)) == 2           # emerald: no bonus
    assert g.strength(one(g, 0, DONALD)) == 4        # "other"
    assert g.lore_value(one(g, 0, BROM)) == 1        # 6 strength: under 7


def test_donald_ruby_champion_lore_at_7_strength():
    g = game(p0=[DONALD, BROM, KHAN_STADIUM])
    brom = one(g, 0, BROM)
    g.c(brom).at = one(g, 0, KHAN_STADIUM)           # +2 S here
    assert g.strength(brom) == 8
    assert g.lore_value(brom) == 2


def test_daisy_sapphire_champion_grants_resist():
    g = game(p0=[DAISY, LI_SHANG])
    assert A.resist(g, one(g, 0, LI_SHANG)) == 1
    assert A.resist(g, one(g, 0, DAISY)) == 0


def test_goofy_emerald_champion_grants_ward():
    g = game(p0=[GOOFY, TOD, BROM])
    assert A._kw(g, one(g, 0, TOD), "ward")
    assert not A._kw(g, one(g, 0, BROM), "ward")


def test_minnie_amethyst_champion_draws_when_amethyst_banished_in_challenge():
    g = game(p0=[MINNIE, TINK], p1=[{"id": VIRANA, "exerted": True}])
    hand = len(g.players[0].hand)
    g.do(("challenge", one(g, 0, TINK), one(g, 1, VIRANA)))
    assert "Tinker Bell - Finding a Way" in names(g, 0, "discard")
    assert len(g.players[0].hand) == hand + 1


def test_pluto_steel_champion_gains_lore_on_steel_banish():
    g = game(p0=[PLUTO, LI_SHANG_STEEL], p1=[{"id": TINK, "exerted": True}])
    g.do(("challenge", one(g, 0, LI_SHANG_STEEL), one(g, 1, TINK)))
    assert g.players[0].lore == 2


# ------------------------------------------------ Wasabi TWIN BLADES: only damage to a character
def test_twin_blades_does_not_fire_on_a_location():
    g = game(p0=[WASABI], p1=[PIZZA_PLANET, QUEEN])
    g.do(("challenge", one(g, 0, WASABI), one(g, 1, PIZZA_PLANET)))
    assert "Queen of Hearts - Wonderland Empress" in names(g, 1, "play")
    assert g.cr(one(g, 1, QUEEN)).damage == 0


def test_twin_blades_fires_on_a_character():
    g = game(p0=[WASABI], p1=[{"id": TINK, "exerted": True}, QUEEN])
    g.do(("challenge", one(g, 0, WASABI), one(g, 1, TINK)))
    assert "Queen of Hearts - Wonderland Empress" in names(g, 1, "discard")


# ------------------------------------------------ AI fixes
from lorcana.ai import GreedyPolicy, LookaheadPolicy   # noqa: E402
from lorcana.sanity import discard_first, empty_action   # noqa: E402

PETRIFY, PETER_VINE, ALMA, KAA = "13-66", "13-89", "12-58", "10-79"


def test_cant_ready_goes_on_an_exerted_character():
    g = game(p1=[VIRANA, {"id": TINK, "exerted": True}])
    pol = GreedyPolicy(1)
    opts = list(g.chars(1))
    pick = pol.choose(g, 0, "debuff", opts, {"may": False, "cant": ("ready",)})
    assert g.cr(pick).def_id == TINK
    assert g.cr(pol.choose(g, 0, "debuff", opts, {"may": False})).def_id == VIRANA   # other debuffs: best target


def test_action_with_no_target_is_pruned():
    g = game(hand0=[PETRIFY])
    a = ("play", one(g, 0, PETRIFY, "hand"))
    assert a in g.legal_actions()
    assert empty_action(g, 0, a)
    g2 = game(hand0=[PETRIFY], p1=[VIRANA])
    assert not empty_action(g2, 0, ("play", one(g2, 0, PETRIFY, "hand")))


def test_play_before_a_challenge_that_discards():
    g = game(p0=[LI_SHANG_STEEL], hand0=[TINK], p1=[{"id": PETER_VINE, "exerted": True}])
    acts = g.legal_actions()
    ch = ("challenge", one(g, 0, LI_SHANG_STEEL), one(g, 1, PETER_VINE))
    assert ch in acts and discard_first(g, 0, ch, acts)
    g.do(("play", one(g, 0, TINK, "hand")))
    assert not discard_first(g, 0, ch, g.legal_actions())    # nothing left to cast: the challenge is fine


def test_does_not_ink_the_only_castable_card():
    g = game(hand0=[ALMA, KAA], ink0=5)
    acts = g.legal_actions()
    inks = [a for a in acts if a[0] == "ink"]
    pick = LookaheadPolicy(1).choose_ink(g, 0, inks, acts)
    assert pick != ("ink", one(g, 0, ALMA, "hand"))

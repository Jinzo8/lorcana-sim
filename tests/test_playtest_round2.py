"""Fixes from the 2026-12-09 random-deck playtest, round 2.

    python -m pytest tests/test_playtest_round2.py
"""
from lorcana.ai import GreedyPolicy
from lorcana.mcts import always_yes, default_options
from lorcana.sanity import back_and_forth, empty_ability, location_challenge_for_nothing
from tests.test_sim_review_fixes import Pick, game, names, one

COBRA, WOODY, KEVIN, COPPER, HEIHEI = "11-14", "12-3", "13-88", "11-84", "11-58"
RANDALL, URSULA_DEAL, HADES, THREE_ARROWS = "13-153", "12-161", "9-151", "12-197"
ARMOR, DANGEROUS_PLAN, CANISTER, BOO, STATION, PLUTO_RESCUE = "13-204", "12-133", "13-139", "13-127", "14-203", "9-16"
SNOWMAN = "11-61"


# ------------------------------------------------------------------ rules
def test_cobra_bubbles_target_must_quest():
    g = game(p0=[COBRA], p1=[WOODY])
    w = one(g, 1, WOODY)
    g.do(("quest", one(g, 0, COBRA)))
    assert ("must_quest", 1, 0) in g.c(w).mods and ("cant_challenge", 1, 0) in g.c(w).mods


def test_must_quest_blocks_ending_the_turn():
    g = game(p0=[WOODY])
    g.c(one(g, 0, WOODY)).mods.append(("must_quest", 1, 1))
    acts = g.legal_actions()
    assert ("end",) not in acts and ("quest", one(g, 0, WOODY)) in acts


def test_randall_must_ink_a_character_of_yours():
    g = game(p0=[WOODY], hand0=[RANDALL])
    ink = len(g.players[0].inkwell)
    g.do(("play", one(g, 0, RANDALL, "hand")))
    assert len(g.players[0].inkwell) == ink + 1
    assert len(g.players[0].play) == 1


def test_ursula_deal_maker_inks_a_character_at_end_of_turn_when_exerted():
    g = game(p0=[{"id": URSULA_DEAL, "exerted": True, "dry": True}, WOODY])
    ink = len(g.players[0].inkwell)
    from lorcana.generic import end_of_turn
    end_of_turn(g, 0)
    assert len(g.players[0].inkwell) == ink + 1


def test_hades_inks_the_opposing_character_ready():
    g = game(hand0=[HADES], p1=[COPPER], pols=[Pick(1, may_effect=lambda g, o: True), GreedyPolicy(2)])
    g.do(("play", one(g, 0, HADES, "hand")))
    ink = g.players[1].inkwell
    c = one(g, 1, COPPER, "inkwell")
    assert c in ink and not g.c(c).exerted


def test_three_arrows_second_target_is_another_character():
    offered = []

    def dmg(g, opts):
        offered.append(list(opts))
        return opts[0]
    g = game(hand0=[THREE_ARROWS], p1=[COPPER, KEVIN],
             pols=[Pick(1, damage=dmg, may_effect=lambda g, o: True), GreedyPolicy(2)])
    g.do(("play", one(g, 0, THREE_ARROWS, "hand")))
    assert len(offered) == 2 and offered[0][0] not in offered[1]
    assert sorted(g.c(u).damage for u in g.players[1].play) == [1, 2]


def test_discarded_armor_needs_a_discard_from_hand():
    g = game(p0=[ARMOR, WOODY], hand0=[THREE_ARROWS], p1=[COPPER])
    armor = one(g, 0, ARMOR)
    g.do(("play", one(g, 0, THREE_ARROWS, "hand")))       # the action goes to the discard: not a discard
    assert g.players[0].discarded_turn >= 1 and g.players[0].hand_discarded_turn == 0
    assert not any(a[0] == "gen_ability" and a[1] == armor for a in g.legal_actions())
    x = g.players[0].deck[0]
    g.move(x, "hand")
    g.move(x, "discard")                                   # a real discard from hand
    assert g.players[0].hand_discarded_turn == 1
    assert any(a[0] == "gen_ability" and a[1] == armor for a in g.legal_actions())


# ------------------------------------------------------------------ AI
def test_megatron_heals_a_damaged_character():
    g = game(p0=[PLUTO_RESCUE, {"id": WOODY, "damage": 1}])
    opts = list(g.chars(0))
    assert default_options(g, 0, "heal", opts) == [one(g, 0, WOODY)]
    g2 = game(p0=[PLUTO_RESCUE, WOODY])
    assert default_options(g2, 0, "heal", list(g2.chars(0)) + [None]) == [None]


def test_megatron_damage_prefers_the_costliest_kill():
    g = game(p1=[COPPER, KEVIN, WOODY])
    opts = list(g.chars(1))
    assert default_options(g, 0, "damage", opts, info={"amount": 3}) == [one(g, 1, KEVIN)]
    assert set(default_options(g, 0, "damage", opts, info={"amount": 1})) == set(opts)   # no kill: any


def test_free_inkwell_card_is_always_taken():
    assert always_yes("may_effect", {"effects": [("ink_self",)]})
    assert not always_yes("may_effect", {"effects": [("draw", "you", 1)]})


def test_scream_canister_with_no_target_is_pruned():
    g = game(p0=[CANISTER], p1=[COPPER])                  # Copper has 3 strength: no legal target
    acts = [a for a in g.legal_actions() if a[0] in ("ability", "gen_ability") and a[1] == one(g, 0, CANISTER)]
    assert acts and all(empty_ability(g, 0, a) for a in acts)
    g2 = game(p0=[CANISTER], p1=[WOODY])                  # Woody has 2 strength
    acts2 = [a for a in g2.legal_actions() if a[0] in ("ability", "gen_ability") and a[1] == one(g2, 0, CANISTER)]
    assert acts2 and not any(empty_ability(g2, 0, a) for a in acts2)


def test_zero_strength_location_challenge_is_pruned():
    g = game(p0=[BOO], p1=[STATION])
    a = ("challenge", one(g, 0, BOO), one(g, 1, STATION))
    assert a in g.legal_actions() and location_challenge_for_nothing(g, 0, a)
    g2 = game(p0=[WOODY], p1=[STATION])
    assert not location_challenge_for_nothing(g2, 0, ("challenge", one(g2, 0, WOODY), one(g2, 1, STATION)))


def test_no_moving_back_to_a_location_left_this_turn():
    g = game(p0=[WOODY, STATION, STATION])
    w = one(g, 0, WOODY)
    a, b = [u for u in g.players[0].play if g.c(u).def_id == STATION]
    g.c(w).at = a
    g.do(("move", w, b))
    assert ("move", w, a) in g.legal_actions() and back_and_forth(g, ("move", w, a))


def test_snowman_asks_the_opponent():
    asked = []

    def mode(g, opts):
        asked.append(opts)
        return 1
    g = game(hand0=[SNOWMAN], p1=[COPPER, WOODY], pols=[GreedyPolicy(1), Pick(2, choose_mode=mode)])
    g.do(("play", one(g, 0, SNOWMAN, "hand")))
    assert asked and g.players[0].lore == 0
    assert names(g, 1, "play") == ["Copper - Champion of the Forest"]

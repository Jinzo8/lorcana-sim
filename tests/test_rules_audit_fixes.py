"""Rules fixes from the 2026-12-09 engine audit (bugs 2-6 of the report).

    python -m pytest tests/test_rules_audit_fixes.py
"""
from lorcana.ai import GreedyPolicy
from tests.test_sim_review_fixes import Pick, game, names, one

LESTER, KUZCO_LIKE_TARGET = "14-87", "11-7"     # Lester the Possum (0/3); Stitch - Carefree Snowboarder (4/5)
OLAF, STITCH_1WP, MILO = "10-57", "11-70", "12-82"
AMBER_SMALL = "10-16"                            # Sebastian - Loyal Crab (amber, 1 willpower, vanilla)


# ------------------------------------------------ 2: "challenged and banished" means the defender
def test_challenged_and_banished_fires_for_the_defender():
    g = game(p0=[KUZCO_LIKE_TARGET], p1=[{"id": LESTER, "exerted": True}])
    g.players[0].lore = 5
    g.do(("challenge", one(g, 0, KUZCO_LIKE_TARGET), one(g, 1, LESTER)))
    assert names(g, 1, "discard") == ["Lester the Possum - Park Mascot"]
    assert g.players[0].lore == 3


def test_challenged_and_banished_does_not_fire_for_the_attacker():
    g = game(p0=[LESTER], p1=[{"id": KUZCO_LIKE_TARGET, "exerted": True}])
    g.players[1].lore = 5
    g.do(("challenge", one(g, 0, LESTER), one(g, 1, KUZCO_LIKE_TARGET)))
    assert names(g, 0, "discard") == ["Lester the Possum - Park Mascot"]
    assert g.players[1].lore == 5


# ------------------------------------------------ 3: "leaves play" is not only "is banished"
def test_leaves_play_fires_when_returned_to_hand():
    pick_olaf = lambda g, o: next(u for u in o if g.c(u).def_id == OLAF)
    pick_stitch = lambda g, o: next((u for u in o if g.c(u).def_id == STITCH_1WP), None)
    pols = [Pick(1, bounce=pick_olaf), Pick(2, bounce_own=pick_stitch, may_effect=lambda g, o: True)]
    g = game(p0=["9-21"], hand0=[MILO, "13-180"], p1=[OLAF, STITCH_1WP], pols=pols)
    g.players[1].hand = []
    g.do(("play", one(g, 0, MILO, "hand")))
    assert names(g, 1, "play") == []        # Olaf bounced by Milo, SECOND CHANCE returned Stitch
    assert names(g, 1, "hand") == ["Olaf - Helping Hand", "Stitch - Naughty Experiment"]


def test_leaves_play_still_fires_when_banished():
    pols = [GreedyPolicy(1), Pick(2, bounce_own=lambda g, o: next((u for u in o if g.c(u).def_id == STITCH_1WP), None),
                                  may_effect=lambda g, o: True)]
    g = game(p0=["9-21"], p1=[{"id": OLAF, "damage": 0}, "11-7"], pols=pols)
    g.players[1].hand = []
    g.c(one(g, 1, OLAF)).damage = 1
    g.state_check()
    assert "Olaf - Helping Hand" in names(g, 1, "discard")


# ------------------------------------------------ 4: a shifted character stays at the location
def test_shift_keeps_the_location():
    g = game(p0=["9-39", "9-102"], hand0=["9-40"])         # Belle at Hidden Cove (+1 S, +1 W here)
    belle, cove = one(g, 0, "9-39"), one(g, 0, "9-102")
    g.c(belle).at = cove
    g.do(next(a for a in g.legal_actions() if a[0] == "shift"))
    new = one(g, 0, "9-40")
    assert g.cr(new).at == cove
    assert g.strength(new) == g.cr(new).d.strength + 1
    assert g.cr(belle).at == -1                            # the card underneath isn't anywhere


# ------------------------------------------------ 5: "into your inkwell facedown" (no "exerted") is ready ink
def test_pooh_hunny_pot_inks_ready():
    pols = [Pick(1, may_effect=lambda g, o: True, ink_from_hand=lambda g, o: o[0]), GreedyPolicy(2)]
    g = game(p0=["9-159"], hand0=["13-180"], ink0=0, pols=pols)
    g.do(("quest", one(g, 0, "9-159")))
    assert len(g.players[0].inkwell) == 1
    assert g.ink_available(0) == 1


def test_daisy_still_inks_exerted():
    pols = [Pick(1, may_effect=lambda g, o: True, ink_from_hand=lambda g, o: o[0]), GreedyPolicy(2)]
    daisy = next(k for k, d in __import__("lorcana.cards", fromlist=["CARDS"]).CARDS.items()
                 if d.full_name == "Daisy Duck - Savvy Investor")
    g = game(hand0=[daisy, "13-180"], ink0=10, pols=pols)
    g.do(("play", one(g, 0, daisy, "hand")))
    assert len(g.players[0].inkwell) == 11
    assert g.ink_available(0) == 10 - g.cr(one(g, 0, daisy)).d.cost


# ------------------------------------------------ 6: "this turn" effects end before the end-of-turn check
def test_this_turn_willpower_ends_before_the_end_of_turn_check():
    g = game(p0=["11-7"])                                   # 4/5 Stitch with 6 damage, +2 willpower this turn
    u = one(g, 0, "11-7")
    g.c(u).damage = 6
    g.c(u).tmp["wp"] = 2
    g.state_check()
    assert g.cr(u).zone == "play"
    g.end_turn()
    assert g.cr(u).zone == "discard"


# ------------------------------------------------ 1: one game state check banishes everything at once (CR 1.8.4),
# and the triggered abilities wait until it is done (CR 1.8.2)
def _pick_stitch(g, o):
    return next((u for u in o if g.c(u).def_id == STITCH_1WP), None)


def test_doomed_characters_are_banished_together():
    pols = [GreedyPolicy(1), Pick(2, bounce_own=_pick_stitch, may_effect=lambda g, o: True)]
    g = game(hand0=["14-88"], p1=[OLAF, STITCH_1WP], pols=pols)    # Don Karnage: 1 damage to each opposing
    g.players[1].hand = []
    g.do(("play", one(g, 0, "14-88", "hand")))
    assert names(g, 1, "play") == []
    assert names(g, 1, "hand") == []        # SECOND CHANCE found nothing left to save
    assert names(g, 1, "discard") == ["Olaf - Helping Hand", "Stitch - Naughty Experiment"]


def test_doomed_characters_are_banished_together_in_either_order():
    pols = [GreedyPolicy(1), Pick(2, bounce_own=_pick_stitch, may_effect=lambda g, o: True)]
    g = game(hand0=["14-88"], p1=[STITCH_1WP, OLAF], pols=pols)
    g.players[1].hand = []
    g.do(("play", one(g, 0, "14-88", "hand")))
    assert names(g, 1, "hand") == []
    assert len(g.players[1].discard) == 2


def test_check_repeats_after_a_banish_changes_willpower():
    # Mickey - Amber Champion gives other amber characters +2 willpower; when he goes, a damaged amber character
    # that only survived thanks to him goes in the next check (CR 1.8.3)
    g = game(p0=["10-DIS-6", AMBER_SMALL])
    mickey, small = one(g, 0, "10-DIS-6"), one(g, 0, AMBER_SMALL)
    g.c(small).damage = g.cr(small).d.willpower
    g.state_check()
    assert g.cr(small).zone == "play"
    g.c(mickey).damage = 5
    g.state_check()
    assert g.cr(mickey).zone == "discard" and g.cr(small).zone == "discard"


# ------------------------------------------------ Olaf - Helping Hand: the AI uses SECOND CHANCE to save a character
def _olaf_game(stitch_exerted):
    from lorcana.ai import LookaheadPolicy
    g = game(p0=["11-7", "11-7"], p1=[{"id": OLAF, "exerted": True}, {"id": "11-7", "damage": 2, "exerted": stitch_exerted}],
             pols=[GreedyPolicy(1), LookaheadPolicy(2)])
    g.players[1].hand = []
    g.do(("challenge", g.chars(0)[0], one(g, 1, OLAF)))
    return g


def test_olaf_saves_a_character_the_opponent_can_still_banish():
    g = _olaf_game(stitch_exerted=True)      # exerted, 3 willpower left, a ready 4-strength challenger
    assert names(g, 1, "play") == []
    assert names(g, 1, "hand") == ["Stitch - Carefree Snowboarder"]


def test_olaf_keeps_a_safe_character_in_play():
    g = _olaf_game(stitch_exerted=False)     # ready: it can't be challenged
    assert names(g, 1, "play") == ["Stitch - Carefree Snowboarder"]
    assert names(g, 1, "hand") == []


# ------------------------------------------------ end of turn: a game state check after each trigger resolves,
# and the active player's triggers resolve before the other player's
ELINOR, HADES, GOLIATH = "12-86", "10-56", "10-173"


def test_second_end_of_turn_trigger_cannot_hit_a_character_already_at_lethal_damage():
    # Two Elinors and 3 exerted characters: the first ping finishes Hades (3/4 damage), so the second must go elsewhere
    p0 = [{"id": ELINOR, "dry": True, "exerted": True}, {"id": ELINOR, "dry": True, "exerted": True},
          {"id": "11-1", "dry": True, "exerted": True}]
    pols = [Pick(1, debuff=lambda g, o: next((u for u in o if g.c(u).def_id == HADES), o[0])), GreedyPolicy(2)]
    g = game(p0=p0, p1=[{"id": HADES, "dry": True, "damage": 3}, {"id": "13-81", "dry": True}], pols=pols)
    g.players[0].lore = 0
    g.end_turn()
    assert names(g, 1, "discard") == ["Hades - Looking for a Deal"]
    assert g.c(one(g, 1, "13-81")).damage == 1        # the second ping went to Tod
    assert g.players[0].lore == 2


def test_opponents_end_of_turn_trigger_resolves_after_the_active_players():
    # P1's Goliath trims P0's hand to 2 at the end of P0's turn; P0's Elinor draws first, so the draw gets trimmed too
    p0 = [{"id": ELINOR, "dry": True, "exerted": True}, {"id": "11-1", "dry": True, "exerted": True},
          {"id": "9-21", "dry": True, "exerted": True}]
    g = game(p0=p0, hand0=["11-1", "11-1"], p1=[GOLIATH, "13-81"])
    g.end_turn()
    assert len(g.players[0].hand) == 2

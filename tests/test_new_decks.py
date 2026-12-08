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
    # Pocahontas - Peacekeeper shifted onto Guiding the Tribe; both sides have ready characters and an
    # exerted target, and P1 then plays a Rush character (Taran) on their turn
    g = make_game(p0_play=["13-12", "13-81"], p0_hand=["11-22"], p1_play=["13-85", "13-81"], p1_hand=["11-44"])
    for u in g.chars(1):
        g.cards[u].exerted = True
    g.do(("shift", find(g, 0, "11-22", "hand"), find(g, 0, "13-12")))
    assert not [a for a in g.legal_actions() if a[0] == "challenge"]
    g.players[0].no_challenges_until = -1
    assert [a for a in g.legal_actions() if a[0] == "challenge"]      # (only the lock stops it)
    g.players[0].no_challenges_until = 0
    for u in g.chars(0):
        g.cards[u].exerted = True
    g.end_turn(); g.begin_turn()
    assert g.active == 1 and not [a for a in g.legal_actions() if a[0] == "challenge"]
    g.do(("play", find(g, 1, "11-44", "hand")))
    assert not [a for a in g.legal_actions() if a[0] == "challenge"]
    g.end_turn(); g.begin_turn()                                # P0's next turn: challenges allowed again
    assert g.players[0].no_challenges_until == -1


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


def test_luisa_throws_her_damage_without_a_damaged_friend():
    # Luisa Madrigal - Confident Climber with 3 damage and no other damaged character of ours: paying 1 moves
    # all 3 to an opposing character (Tod, 2 willpower, is banished)
    g = make_game(p0_play=["12-60"], p1_play=["13-81"])
    luisa = find(g, 0, "12-60")
    g.cards[luisa].damage = 3
    act = next(a for a in g.legal_actions() if a[0] == "gen_ability" and a[1] == luisa)
    g.do(act)
    assert g.cards[luisa].damage == 0 and not g.chars(1)


def test_hades_choice_weighs_the_character_against_the_draw():
    from lorcana.custom import hades_owner_tucks

    def tucks(target, reliant=False, lore=(0, 0), p0_play=()):
        g = make_game(p0_play=p0_play, p0_hand=["10-56", "10-56", "10-56"], p1_play=[target, "13-85"])
        g.players[0].lore, g.players[1].lore = lore
        if reliant:
            _to_discard(g, 0, "14-60", 2)                      # Everyone Knows Juanita x2: a deck that draws
        return hades_owner_tucks(g, 0, find(g, 1, target))
    assert not tucks("9-73") and not tucks("9-73", True)      # Prince Phillip: keep it, let them draw
    assert tucks("13-81")                                      # Tod (ETB used): worth less than 2 cards
    assert tucks("9-73", lore=(0, 19))                         # wins next turn without Phillip: deny the draw
    # close race (they have Mickey Best in Town, 10 lore; we have 13): with Tod we win it, without him we don't
    assert not tucks("13-81", lore=(10, 13), p0_play=["14-23"])
    assert tucks("13-81", lore=(10, 12), p0_play=["14-23"])    # a tie goes to the active player: Tod is no help


def test_snowman_opponent_weighs_a_character_against_3_lore():
    from lorcana.custom_cards2 import _snowman

    def run(p1_play, lore=(0, 0)):
        g = make_game(p1_play=p1_play)
        g.players[0].lore, g.players[1].lore = lore
        _snowman(g, None, 0, {})
        return g.players[0].lore - lore[0], len(g.chars(1))
    assert run([]) == (0, 0)                                   # no characters: NO! costs nothing
    assert run(["9-73"]) == (3, 1)                             # Prince Phillip is worth more than 3 lore
    assert run(["9-73"], lore=(17, 0)) == (0, 0)               # 3 lore would win: bottom him instead
    assert run(["13-81", "9-73"]) == (0, 1)                    # Tod goes, Phillip stays


def test_this_is_business_reveals_an_empty_hand():
    from lorcana.custom_cards5 import _this_is_business
    g = make_game(p0_hand=["10-56"])
    _this_is_business(g, None, 0, {})
    assert (len(g.players[0].hand), g.players[1].ink_drops, g.players[0].ink_drops) == (1, 2, 0)
    g = make_game(p0_hand=["10-56"], p1_hand=["10-56", "10-56", "10-56"])
    _this_is_business(g, None, 0, {})
    assert len(g.players[1].hand) == 2 and g.players[1].ink_drops == 2

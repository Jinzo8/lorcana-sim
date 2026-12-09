"""Checks for the hand-written Core card abilities (custom*.py) and the engine rules they use.

    python -m pytest tests/
"""
from lorcana.cards import CARDS
from lorcana.generic import card_status
from tests.test_core_cards import make_game, find


def test_every_core_card_works():
    from lorcana.cards import LEGACY   # sets 1-8 cards for old replays only, not Core
    statuses = {card_status(d.id)[0] for d in {id(d): d for d in CARDS.values()}.values() if d.id not in LEGACY}
    assert statuses <= {"hand-written", "full", "vanilla"}


def test_aura_flag_stops_kings_questing():
    g = make_game(p0_play=["9-49"], p1_play=["10-117"])        # Hans: King and Queen characters can't quest
    kuzco = find(g, 0, "9-49")
    assert ("quest", kuzco) not in g.legal_actions()


def test_heal_event_gains_lore():
    g = make_game(p0_play=["9-150", "9-49"])                   # Grand Pabbie: remove damage -> gain 2 lore
    kuzco = find(g, 0, "9-49")
    g.cards[kuzco].damage = 1
    g.heal(kuzco, 1)
    assert g.players[0].lore == 2


def test_temporary_shift_returns_to_hand():
    g = make_game(p0_play=["13-44"], p0_hand=["13-125"])      # Meilin Lee: Temporary Shift 3
    base, top = find(g, 0, "13-44"), find(g, 0, "13-125", "hand")
    g.do(("shift", top, base))
    assert g.cards[top].zone == "play" and g.cards[base].zone == "under"
    g.end_turn()
    assert g.cards[top].zone == "hand" and g.cards[base].zone == "play"


def test_ink_from_discard():
    g = make_game(p0_play=["11-155"])                          # Moana: you can ink cards from your discard
    u = g.players[0].deck[0]
    g.move(u, "discard")
    assert ("ink", u) in g.legal_actions()


def test_opponents_must_choose():
    g = make_game(p0_hand=["9-198"], p1_play=["11-193", "9-49"])   # John Smith: DO YOUR WORST
    john = find(g, 1, "11-193")
    g.do(("play", find(g, 0, "9-198", "hand")))
    assert g.cards[john].damage == 3 or g.cards[john].zone != "play"


def test_banish_goes_to_inkwell_instead():
    g = make_game(p0_play=["13-99"])                           # Mickey & Minnie: THINKING OF YOU
    u = find(g, 0, "13-99")
    g.banish(u)
    assert g.cards[u].zone == "inkwell" and g.cards[u].exerted


def test_quest_the_turn_played():
    g = make_game(p0_hand=["12-61"])                           # Dash Parr: RECORD TIME
    u = find(g, 0, "12-61", "hand")
    g.do(("play", u))
    assert ("quest", u) in g.legal_actions()


def test_belle_winter_stockpile_sees_characters_banished_with_her():
    """The Leviathan banishes several characters at once: Belle - Snowfield Strategist puts each of them, herself
    included, into the inkwell (an ability that triggers as its card leaves play sees its own event)."""
    from tests.test_core_cards import make_game, find
    g = make_game(p1_play=["9-21", "11-158", "14-206"])
    belle = find(g, 1, "11-158")
    others = [u for u in g.players[1].play if u != belle]
    ink = len(g.players[1].inkwell)
    g.banish_together([others[0], belle, others[1]])
    assert len(g.players[1].inkwell) == ink + 3
    assert not g.players[1].discard


def test_belle_alone_banished_goes_to_the_inkwell():
    from tests.test_core_cards import make_game, find
    g = make_game(p1_play=["11-158"])
    belle = find(g, 1, "11-158")
    ink = len(g.players[1].inkwell)
    g.banish(belle)
    assert len(g.players[1].inkwell) == ink + 1 and g.c(belle).zone == "inkwell"

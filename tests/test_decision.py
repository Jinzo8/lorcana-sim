"""lorcana/decision.py: every mid-resolution choice reaches the bots as a typed Decision (roadmap step 1)."""
import pytest

from lorcana import decision
from lorcana.ai import GreedyPolicy
from lorcana.engine import Game
from lorcana.textparse import parse_effect
from tests.test_core_cards import make_game

# every legacy kind the engine and the hand-written cards ask
ASKED = {"discard_own", "look_take", "ink_from_hand", "discard_from_opponent", "debuff", "return_to_hand",
         "play_from_discard", "may_pay", "may_effect", "may_draw", "exert_own", "enter_exerted", "choose_mode",
         "support", "song_from_discard", "shuffle_away", "scry_top", "return_song", "pump_alien", "play_free",
         "may_take_revealed", "may_ink_top", "may_discard_for", "keep_card", "heal", "dino_play", "dino_banish",
         "debuff_strength", "damage", "cauldron", "buff", "bounce", "bounce_own", "bodyguard_exert", "banish_own",
         "banish", "ready_target", "ink_own"}


def test_every_asked_kind_has_a_typed_row():
    assert ASKED <= set(decision.LEGACY)
    for kind, (tkind, pol, _) in decision.LEGACY.items():
        assert tkind in decision.KINDS, kind
        assert pol in (-1, 0, 1)


def test_polarity_of_common_kinds():
    assert decision.LEGACY["damage"][1] == decision.HURT
    assert decision.LEGACY["heal"][1] == decision.HELP
    assert decision.LEGACY["banish_own"][1] == decision.HURT   # a cost: bad for the card's owner
    assert decision.changes_polarity([("mod", "str", 2)]) == decision.HELP
    assert decision.changes_polarity([("mod", "str", -2)]) == decision.HURT
    assert decision.changes_polarity([("mod", "str", 2), ("mod", "wp", -1)]) == decision.NEUTRAL
    assert decision.changes_polarity([("grant", "reckless", 1)]) == decision.HURT


class _Spy(GreedyPolicy):
    def __init__(self, seed):
        super().__init__(seed)
        self.seen = []

    def choose(self, g, p, kind, options, info):
        self.seen.append(info.get("decision"))
        return super().choose(g, p, kind, options, info)


def test_ask_builds_a_decision_with_source_text():
    from lorcana import generic
    from lorcana.textparse import Ability
    g = make_game(p0_play=["9-13"], p1_play=["9-13"])
    spy = _Spy(1)
    g.policies[0] = spy
    src = g.players[0].play[0]
    ab = Ability(name="ZAP", trigger=("play",), effects=parse_effect("deal 1 damage to chosen character"),
                 text="ZAP Deal 1 damage to chosen character.")
    generic.run(g, src, ab, {})
    d = spy.seen[-1]
    assert d.kind == "target" and d.legacy_kind == "damage" and d.hurts and d.effect == "damage"
    assert d.source == src and d.source_ability_text.startswith("ZAP")
    assert d.min == 1 and d.max == 1 and d.chooser == 0


def test_tuck_and_exert_are_told_apart_from_banish_and_debuff():
    from lorcana import generic
    from lorcana.textparse import Ability
    g = make_game(p0_play=["9-13"], p1_play=["9-13", "9-13"])
    spy = _Spy(1)
    g.policies[0] = spy
    src = g.players[0].play[0]
    tuck = parse_effect("put chosen character on the bottom of their player's deck")
    generic.run(g, src, Ability(name="T", trigger=("play",), effects=tuck, text="T"), {})
    generic.run(g, src, Ability(name="E", trigger=("play",), effects=parse_effect("exert chosen character"), text="E"), {})
    assert [d.effect for d in spy.seen[-2:]] == ["tuck", "exert"]
    assert [d.legacy_kind for d in spy.seen[-2:]] == ["banish", "debuff"]


def test_strict_mode_rejects_unknown_kinds_and_forced_none():
    g = make_game(p0_play=["9-13"])
    g.strict_decisions = True
    with pytest.raises(decision.UnknownDecision):
        g.ask(0, "no_such_kind", [1, 2])

    class Lazy:
        def choose(self, g, p, kind, options, info):
            return None
    g.policies[0] = Lazy()
    u = g.players[0].play[0]
    with pytest.raises(decision.UnknownDecision):
        g.ask(0, "damage", [u], may=False)
    assert g.ask(0, "damage", [u], may=True) is None


def test_lenient_mode_keeps_working():
    g = make_game(p0_play=["9-13"])
    g.strict_decisions = False
    u = g.players[0].play[0]
    assert g.ask(0, "no_such_kind", [u]) == u


def test_buff_reads_the_effect():
    """+lore goes to a character that can still quest; +willpower to the one the opponent would banish."""
    g = make_game(p0_play=["9-13", "9-13"], p1_play=["9-13"])
    a, b = g.players[0].play
    g.c(a).entered_turn = g.turn   # played this turn: it can't quest, so a lore buff on it is wasted
    pol = GreedyPolicy(1)
    lore_eff = ("mods", (("mod", "lore", 1),), "turn")
    pick = pol.choose(g, 0, "buff", [a, b], {"may": False, "decision":
                      decision.make(g, 0, "buff", [a, b], {"effect": lore_eff})})
    assert pick == b


def test_fuzz_random_decks_strict():
    """No unknown kinds, no unanswered forced choices, no answers outside the options (a short run of
    tools/decision_fuzz.py; the full check is `python tools/decision_fuzz.py --games 10000`)."""
    import os
    import sys
    sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "tools"))
    import decision_fuzz
    was = Game.strict_decisions
    Game.strict_decisions = True
    try:
        for i in range(30):
            assert decision_fuzz.one((i, "greedy", False)) is None, i
    finally:
        Game.strict_decisions = was

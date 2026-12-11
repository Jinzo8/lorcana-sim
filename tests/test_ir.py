"""Roadmap step 5: the typed effect IR (lorcana/ir.py), Unsupported nodes, and the parser additions."""
from lorcana import ir
from lorcana.decision import HELP, HURT
from lorcana.textparse import parse_effect, parse_body


def test_effect_nodes_carry_polarity_target_and_text():
    n = ir.effect(parse_effect("deal 2 damage to chosen opposing character")[0], "ZAP")
    assert n.kind == "damage" and n.amount == 2 and n.polarity == HURT and n.text == "ZAP"
    assert n.target.scope == "chosen" and n.target.side == "opp" and n.target.types == ("character",)
    assert n.for_you() == HELP     # hurting an opposing character is good for us
    heal = ir.effect(parse_effect("remove up to 2 damage from chosen character")[0])
    assert heal.kind == "heal" and heal.polarity == HELP
    buff = ir.effect(parse_effect("chosen character gets +2 {S} this turn")[0])
    assert buff.kind == "mods" and buff.polarity == HELP and buff.params["duration"] == "turn"


def test_dropped_rider_is_an_unsupported_node():
    effs, partial = parse_body("Draw a card. For each opposing character with Evasive, gain 1 lore.")
    assert partial and effs[-1][0] == "unsupported" and effs[-1][1].startswith("For each")
    nodes = ir.effects(effs)
    assert isinstance(nodes[-1], ir.Unsupported) and nodes[-1].reason == "rider"


def test_card_ir_names_opaque_handlers_and_unsupported_lines():
    bruno = ir.card_ir("9-0")
    assert any(isinstance(n, ir.Opaque) and "_bruno" in n.name for n in bruno.nodes())
    assert bruno.keywords.get("evasive")


def test_new_event_triggers_parse_to_structured_abilities():
    c = ir.card_ir("12-68")       # Ring of Stones: PART THE VEIL, retired from custom.py
    ab = next(a for a in c.abilities if a.name == "PART THE VEIL")
    assert ab.trigger.event == "ev:moved" and ab.trigger.params == ("here",) and ab.once
    assert [n.kind for n in ir.walk(ab.effects)] == ["lore"]


def test_give_and_pronoun_wordings():
    e = parse_effect("give chosen character Challenger +2 and Resist +2 until the start of your next turn")
    assert e[0][0] == "mods" and ("grant", "challenger", 2) in e[0][2]
    assert parse_effect("she gets +3 {S} this turn")[0][1] == {"scope": "self"}


def test_tags():
    t = ir.tags(ir.card_ir("12-68"))
    assert t.get("lore_gain") and t.get("engine")


def test_decision_carries_the_resolving_effect():
    from lorcana import generic
    from lorcana.ai import GreedyPolicy
    from lorcana.textparse import Ability
    from tests.test_core_cards import make_game
    g = make_game(p0_play=["9-13"], p1_play=["9-13"])
    seen = []

    class Spy(GreedyPolicy):
        def choose(self, g, p, kind, options, info):
            seen.append(info["decision"])
            return super().choose(g, p, kind, options, info)
    g.policies[0] = Spy(1)
    ab = Ability(name="Z", trigger=("play",), effects=parse_effect("deal 1 damage to chosen character"), text="Z")
    generic.run(g, g.players[0].play[0], ab, {})
    n = seen[-1].ir
    assert n.kind == "damage" and n.amount == 1

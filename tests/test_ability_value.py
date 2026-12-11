"""Ability-aware scoring from the typed IR (roadmap step 7)."""
from lorcana import ai
from lorcana.ai import ability_value, tag_keep_value, char_value_static
from lorcana.cards import card


def test_engine_character_worth_more_than_vanilla():
    assert ability_value("9-13") == 0            # Mickey Mouse - True Friend: vanilla
    assert ability_value("9-35") > 0             # The Queen - Wicked and Vain: draws every turn
    assert ability_value("9-45") > ability_value("9-35")   # Dumbo: evasive, draws and gains lore


def test_removal_action_has_keep_value():
    assert tag_keep_value("9-97") > 0            # Under the Sea
    assert tag_keep_value("9-13") == 0


def test_weights_off_by_default_and_on_when_set():
    d = card("9-35")
    old = dict(ai.W)
    try:
        ai.W["c_abil"] = 0.0
        base = char_value_static(d)
        ai.W["c_abil"] = 1.0
        assert char_value_static(d) == base + ability_value("9-35")
    finally:
        ai.W.clear()
        ai.W.update(old)
    assert ai.BASE_W["c_abil"] == 0.0 and ai.BASE_W["tag_keep"] == 0.0

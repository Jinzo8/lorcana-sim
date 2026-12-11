"""Per-card scenario tests written with lorcana/scenario.py (roadmap step 6)."""
from lorcana.scenario import Scenario


def test_bruno_names_the_top_card():
    s = Scenario(p0_play=["9-0"], deck=["9-13", "9-15"])
    s.answer("name_card", "Mickey Mouse - True Friend")
    s.activate("9-0")
    assert s.lore(0) == 3 and s.zone("9-13", 0) == "hand"


def test_bruno_misses_with_the_wrong_name():
    s = Scenario(p0_play=["9-0"], deck=["9-13", "9-15"])
    s.answer("name_card", "Ariel - Singing Mermaid")
    s.activate("9-0")
    assert s.lore(0) == 0 and s.zone("9-13", 0) == "deck"


def test_hades_opponent_answer_is_scripted():
    s = Scenario(p0_hand=["10-56"], p1_play=["9-13"])
    s.answer("debuff", "9-13", who=0).answer("hades_tuck", False, who=1)
    hand = s.hand(0)
    s.play("10-56")
    assert s.zone("9-13", 1) == "play" and s.hand(0) == hand - 1 + 2


def test_sulley_glare_gives_rush():
    s = Scenario(p0_hand=["13-128"], p1_play=["9-13"], ink=(7, 7))
    s.answer("may_hoisted", True)
    s.play("13-128")
    assert all(s.g.cr(u).exerted for u in s.g.players[0].inkwell)
    assert s.g.has_rush(s.card("13-128", 0, "play"))


def test_ring_of_stones_parsed_trigger():
    """PART THE VEIL now runs from parsed text (retired from custom.py): moving a character there gains 1 lore."""
    s = Scenario(p0_play=["12-68", "9-13"], ink=(7, 7))
    loc = s.card("12-68", 0, "play")
    mv = [a for a in s.legal() if a[0] == "move" and loc in a[1:]]
    assert mv, s.legal()
    s.do(mv[0])
    assert s.lore(0) == 1
    s.do([a for a in s.legal() if a[0] == "move" and loc in a[1:]][0]) if any(
        a[0] == "move" and loc in a[1:] for a in s.legal()) else None
    assert s.lore(0) == 1       # once during your turn

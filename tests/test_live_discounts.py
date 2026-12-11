"""Pending "pay N less for the next character" discounts followed from live duels.ink snapshots."""
from advisor.duels import LiveDiscounts, to_state


def snap(v, cur, la=None, field2=(), field1=()):
    f = lambda cards: [{"id": c, "instanceId": f"{c}#{i}", "type": "character"} for i, c in enumerate(cards)]
    return {"id": "g", "stateVersion": v, "status": "playing", "viewingAs": 1, "currentPlayer": cur,
            "lastAction": la, "myPlayer": {"field": f(field1)}, "opponent": {"field": f(field2)}}


def test_willow_hamm_akood_and_turn_end():
    t = LiveDiscounts()
    willow = ["11-13"]
    assert t.update(snap(1, 2, field2=willow)) == {"2": [1]}          # Willow at the start of her turn
    hamm = {"type": "ACTIVATE_ABILITY", "player": 2, "cardId": "12-11"}
    assert t.update(snap(2, 2, hamm, field2=willow)) == {"2": [1, 1]}
    assert t.update(snap(2, 2, hamm, field2=willow)) == {"2": [1, 1]}  # same snapshot again: counted once
    play = {"type": "PLAY_CARD", "player": 2, "cardId": "9-45", "cardInstanceId": "x"}
    assert t.update(snap(3, 2, play, field2=willow)) == {}              # spent on the next character
    akood = {"type": "PLAY_CARD", "player": 2, "cardId": "11-29", "cardInstanceId": "y"}
    s = snap(4, 2, akood, field2=willow)
    assert t.update(s) == {"2": [2]}
    assert to_state(s)["players"][1]["discounts"] == [2]
    assert t.update(snap(5, 1)) == {}                                    # turn over


def test_willow_played_gives_once():
    t = LiveDiscounts()
    t.update(snap(1, 1))
    w = {"type": "PLAY_CARD", "player": 1, "cardId": "11-13", "cardInstanceId": "w1"}
    assert t.update(snap(2, 1, w, field1=["11-13"])) == {"1": [1]}
    quest = {"type": "QUEST", "player": 1, "cardId": "14-13", "cardInstanceId": "m"}
    assert t.update(snap(3, 1, quest)) == {"1": [1, 1]}                 # Mr. Manchas quests

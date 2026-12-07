"""Quick checks: python -m advisor.test_advisor"""
import copy

from .advise import advise
from .demo import sample_state


def test_main_phase():
    st = sample_state(7, 3)
    out = advise(st)
    assert out["best"]["text"] and out["plan"] and out["plan"][-1].startswith(("End turn", "(wins"))
    assert not out["unknown_cards"]


def test_opponent_turn_and_mulligan():
    st = sample_state(7, 3)
    st2 = dict(st, active=1 - st["me"])
    assert advise(st2)["best"]["kind"] == "wait"
    st3 = copy.deepcopy(st)
    st3["phase"] = "mulligan"
    assert "mulligan" in advise(st3)


def test_unknown_cards_and_names():
    st = sample_state(7, 3)
    me = st["players"][st["me"]]
    me["hand"].append({"id": "99-999", "ref": "x"})                         # unknown, no stats
    me["hand"].append({"name": "Judy Hopps - Helpful Officer"})             # by name only
    st["cards"] = {"98-1": {"name": "Test Guy - Vanilla", "cost": 1, "strength": 1, "willpower": 1, "lore": 1}}
    me["hand"].append("98-1")
    st["players"][1 - st["me"]] = {k: v for k, v in st["players"][1 - st["me"]].items() if k != "inkwell"}
    st["players"][1 - st["me"]]["inkwell_count"] = 4
    out = advise(st)
    assert out["unknown_cards"] == ["99-999"], out["unknown_cards"]


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
            print("ok", name)

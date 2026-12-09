"""tools/human_model.py --decisions: per-turn stats from exact logged moves."""
import json
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "tools"))

import human_model as hm  # noqa: E402


def _d(gid, turn, seat, kind, cards=(), state=None):
    return {"game_id": gid, "turn": turn, "seat": seat, "action": {"kind": kind, "cards": list(cards)},
            "state": state or {"players": [{}, {}]}}


def test_decision_turns(tmp_path):
    ink = {"players": [{"inkwell": [{"exerted": False}, {"exerted": True}, {"exerted": False}]}, {}]}
    rows = [_d("g1", 1, 0, "ink", ["14-206"]), _d("g1", 1, 0, "play", ["14-206"]), _d("g1", 1, 0, "quest", ["9-21"]),
            _d("g1", 1, 0, "end", state=ink),
            _d("g1", 2, 1, "challenge", ["9-21", "14-206"]), _d("g1", 2, 1, "quest", ["9-21"]),
            _d("g1", 3, 0, "quest", ["14-206"]),            # turn never ended (conceded): not counted
            _d("g2", 1, 0, "quest", ["14-206"]), _d("g2", 1, 0, "end")]
    (tmp_path / "games.jsonl").write_text(json.dumps({"game_id": "g1", "queue": "S14-BO1"}) + "\n"
                                          + json.dumps({"game_id": "g2", "queue": "JA-BO1"}) + "\n")
    (tmp_path / "decisions.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows))
    turns, games = hm.decision_turns(str(tmp_path), "S14")
    assert games == 1 and turns == [(1, 0, 1, 2)]
    turns, games = hm.decision_turns(str(tmp_path), "")
    assert games == 2 and sorted(turns) == [(1, 0, 0, 0), (1, 0, 1, 2)]


def test_human_ink_fit_prefers_the_card_players_ink():
    import human_ink as hi
    ch = [("a", ["a", "b"])] * 8 + [("b", ["a", "b"])] * 2 + [("a", ["a", "c"])] * 5
    u = hi.fit(ch)
    assert u["a"] > u["b"] and u["a"] > u["c"]
    assert hi.agreement(ch, u) > 0.6


def test_human_ink_weight_changes_keep_values(monkeypatch):
    from lorcana import human_ink
    from lorcana.ai import GreedyPolicy, W
    from tests.test_core_cards import make_game
    g = make_game(p0_hand=["14-206", "9-21"])
    hand = list(g.players[0].hand)
    ids = [g.c(u).def_id for u in hand]
    monkeypatch.setattr(human_ink, "_PREF", {ids[0]: 5.0, ids[1]: -5.0})
    monkeypatch.setattr(human_ink, "_W", [0.0] * len(human_ink.FEATURES))
    pol = GreedyPolicy(1, w={"human_ink": 1.0})
    old = dict(W)
    W.clear(); W.update(pol.w)
    try:
        kv = pol.keep_values(g, 0, hand, 0)
        with_pref = [kv(u) for u in hand]
        W["human_ink"] = 0.0
        kv0 = pol.keep_values(g, 0, hand, 0)
        base = [kv0(u) for u in hand]
    finally:
        W.clear(); W.update(old)
    assert with_pref[0] == base[0] - 5.0 and with_pref[1] == base[1] + 5.0


def test_human_ink_is_on_by_default():
    from lorcana.ai import DEFAULT_W
    assert DEFAULT_W.get("human_ink") == 8.0


def test_human_ink_fit_learns_position_weights():
    import human_ink as hi
    # equal card preference, but players ink the card they hold a spare copy of
    f = lambda spare: (spare, 0, 0.0, 0.0, 0.0, 0.0)
    ch = [("a", ["a", "b"], {"a": f(1), "b": f(0)})] * 10 + [("b", ["a", "b"], {"a": f(0), "b": f(1)})] * 10
    u, w = hi.fit(ch, with_features=True)
    assert w[0] > 1.0 and abs(u["a"] - u["b"]) < 0.1
    assert hi.agreement(ch, u, w) == 1.0


def test_ink_score_adds_position_features(monkeypatch):
    from lorcana import human_ink
    monkeypatch.setattr(human_ink, "_PREF", {"x": 0.5})
    monkeypatch.setattr(human_ink, "_W", [1.0, 0, 0, 0, 0, -2.0])
    assert human_ink.ink_score("x", 3, 2, 2) == 1.5          # a spare copy
    assert human_ink.ink_score("x", 8, 1, 2) == 0.5 - 2.0    # cost 7+

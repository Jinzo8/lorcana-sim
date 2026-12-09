"""tools/ai_agreement.py: compare the AI's move with a logged human move."""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "tools"))

import ai_agreement as aa  # noqa: E402
from tests.test_human_games import _quest_log, _build  # noqa: E402


def test_judges_a_logged_quest(tmp_path):
    path, _ = _quest_log(tmp_path)
    _, (d,) = _build(path)
    assert aa.usable(d)
    assert aa.human_key(d["action"]) == ("quest", "14-206", None)
    for policy in ("greedy", "lookahead"):
        r = aa.judge(d, policy)
        assert "skip" not in r, r
        assert r["human"] == ["quest", "14-206", None] and r["choices"] >= 2
        assert r["match"] == (r["ai"] == r["human"])


def test_hidden_hand_and_unknown_cards_are_not_usable(tmp_path):
    path, _ = _quest_log(tmp_path)
    _, (d,) = _build(path)
    d2 = dict(d, state=dict(d["state"], me=1))
    assert not aa.usable(d2)                       # a move by the player whose hand we don't see
    d3 = dict(d, action=dict(d["action"], cards=[None]))
    assert not aa.usable(d3)
    assert aa.human_key({"kind": "end", "cards": []}) == ("end", None, None)
    assert aa.human_key({"kind": "challenge", "cards": ["1-1"]}) is None

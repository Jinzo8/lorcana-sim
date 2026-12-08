"""tools/hold_back.py: quest-or-hold calls of humans vs the AI."""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "tools"))

import hold_back as hb  # noqa: E402
from tests.test_human_games import _quest_log, _build  # noqa: E402


def test_examine_a_quest_and_a_turn_end(tmp_path):
    path, _ = _quest_log(tmp_path)
    _, (d,) = _build(path)
    rows = hb.examine(d)
    assert len(rows) == 1
    card, lore, threat, quested, ai_q, ahead = rows[0]
    assert card == "14-206" and quested is True and isinstance(threat, bool) and isinstance(ai_q, bool)
    end = dict(d, action={"kind": "end", "cards": []})
    rows = hb.examine(end)
    assert [r[0] for r in rows] == ["14-206"] and rows[0][3] is False
    rows = hb.examine(end, policy="lookahead")
    assert [r[0] for r in rows] == ["14-206"] and isinstance(rows[0][4], bool)

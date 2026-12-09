"""tools/human_value_data.py: turn-end positions from real games, labelled with the winner."""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "tools"))

import human_value_data as hv  # noqa: E402
from lorcana.learned import NAMES  # noqa: E402
from tests.test_human_games import _quest_log, _build  # noqa: E402


def test_rows_from_a_turn_end(tmp_path):
    path, _ = _quest_log(tmp_path)
    _, (d,) = _build(path)
    end = dict(d, action={"kind": "end", "cards": []})
    rows = hv.position_rows(end, winner=0)
    assert [r["y"] for r in rows] == [1, 0]
    assert all(len(r["f"]) == len(NAMES) for r in rows)
    # seat 0 is ending its turn: seat 1 moves next
    assert rows[0]["f"][hv.TO_MOVE] == -1.0 and rows[1]["f"][hv.TO_MOVE] == 1.0
    # me-minus-opponent features are mirrored
    assert rows[0]["f"][0] == -rows[1]["f"][0]

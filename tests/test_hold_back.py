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


def test_threat_check_leaves_the_position_alone_and_weights_matter():
    from advisor.state import export_state, build_game
    from lorcana.ai import GreedyPolicy
    from tests.test_core_cards import make_game
    small, big = "14-PD1-13", "11-10"
    g0 = make_game(p0_play=[small, small], p1_play=[big])
    g0.players[0].lore, g0.players[1].lore = 8, 10
    st = export_state(g0, 0)
    calls = {}
    for name, w in (("base", None), ("reckless", {"threat_behind": 0.0, "threat_ahead": 0.0})):
        pol = GreedyPolicy(1, w=w)
        g, _, _ = build_game(dict(st, me=0), [pol, GreedyPolicy(2)], seed=1)
        u = g.chars(0)[0]
        assert hb.would_be_threatened(g, u) and not g.cr(u).exerted
        calls[name] = hb.ai_quests(pol, g, 0, u)
    assert calls == {"base": True, "reckless": False}

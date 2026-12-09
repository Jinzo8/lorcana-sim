"""tools/human_policy.py and LookaheadPolicy(human_prior=...): a policy net fitted to real players' moves."""
import json
import math
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "tools"))

import human_policy as hp  # noqa: E402
from tests.test_human_games import _quest_log, _build  # noqa: E402


def test_featurizes_a_logged_quest(tmp_path):
    path, _ = _quest_log(tmp_path)
    _, (d,) = _build(path)
    r = hp.featurize(d)
    assert r is not None
    gid, dense, rows, target, n = r
    assert gid == d["game_id"] and n == len(rows) >= 2 and 0 <= target < n
    from lorcana import encode as E
    assert rows[target][0] == E.KINDS.index("quest")


def test_held_out_split_is_stable():
    assert hp.held_out("abc") == hp.held_out("abc")
    share = sum(hp.held_out(f"game-{i}") for i in range(2000)) / 2000
    assert 0.06 < share < 0.14


def test_human_prior_is_a_log_distribution_and_off_without_a_net(tmp_path):
    path, _ = _quest_log(tmp_path)
    _, (d,) = _build(path)
    from advisor.state import build_game
    from lorcana.ai import GreedyPolicy, LookaheadPolicy
    from lorcana.nets import PolicyNet
    net_file = tmp_path / "net.json"
    net_file.write_text(json.dumps(PolicyNet().to_json()))
    pol = LookaheadPolicy(1, human_prior=1.0, human_policy=str(net_file))
    seat = d["seat"]
    g, _, _ = build_game(dict(d["state"]), [pol, GreedyPolicy(2)] if seat == 0 else [GreedyPolicy(2), pol], seed=1)
    acts = [a for a in g.legal_actions() if a[0] != "ink"]
    lp = pol._with_w(pol._human_logp, g, seat, acts)
    assert len(lp) == len(acts) and abs(sum(math.exp(x) for x in lp) - 1) < 1e-9
    pol.human_policy = str(tmp_path / "missing.json")
    assert pol._human_logp(g, seat, acts) is None
    assert pol.choose_action(g, seat, g.legal_actions()) in g.legal_actions()


def test_partial_hand_is_rebuilt_from_the_rest_of_the_turn():
    import human_policy2 as hp2
    hidden = {"phase": "main", "active": 1, "me": 0, "turn": 5,
              "players": [{"hand": ["1-1"], "deck_count": 40}, {"hand_count": 6, "deck_count": 40}]}
    def dec(i, kind, cards=(), refs=(), turn=5, seat=1, frm="hand"):
        return {"game_id": "g", "i": i, "turn": turn, "seat": seat, "state": hidden,
                "action": {"kind": kind, "cards": list(cards), "refs": list(refs), "detail": {"from": frm}}}
    ds = [dec(0, "quest", ["14-9"], ["q"]), dec(1, "ink", ["14-1"], ["a"]), dec(2, "play", ["14-2"], ["b"]),
          dec(3, "play", ["14-3"], ["c"], frm="discard"), dec(4, "end"), dec(5, "play", ["14-4"], ["d"], turn=6)]
    out = list(hp2.with_partial_hands(ds))
    assert all(p for _, p in out[:5])
    first = out[0][0]["state"]
    assert first["me"] == 1 and first["players"][1]["hand_count"] == 2
    assert [x["id"] for x in first["players"][1]["hand"]] == ["14-1", "14-2"]   # not the card played from discard
    assert out[2][0]["state"]["players"][1]["hand"][0]["id"] == "14-2"
    assert out[4][0]["state"]["players"][1]["hand"] == []
    assert ds[0]["state"]["me"] == 0 and "hand" not in ds[0]["state"]["players"][1]   # input left alone
    # a mover whose hand is known is passed through
    known = dict(ds[0], seat=0, state=dict(hidden, active=0))
    assert list(hp2.with_partial_hands([known])) == [(known, False)]

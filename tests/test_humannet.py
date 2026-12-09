"""lorcana/humannet.py (human move model v2), tools/human_policy2.py and HumanPolicy."""
import json
import math
import os
import sys

import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "tools"))

import human_policy2 as hp2  # noqa: E402
from tests.test_human_games import _quest_log, _build  # noqa: E402


def _position(tmp_path):
    path, _ = _quest_log(tmp_path)
    _, (d,) = _build(path)
    return d


def test_featurizes_a_logged_quest(tmp_path):
    d = _position(tmp_path)
    r = hp2.featurize(d)
    assert r is not None
    gid, (dense1, rows1), (dense2, rows2), target, turn, partial = r
    assert partial is False
    from lorcana import encode as E
    from lorcana.humannet import N_PHI
    assert len(rows1) == len(rows2) >= 2 and 0 <= target < len(rows2)
    assert rows2[target][0] == E.KINDS.index("quest")
    assert all(len(phi) == N_PHI for *_, phi in rows2)


def test_fit_learns_a_simple_preference_and_round_trips():
    """Positions where the human always picks the move with the most lore: the net should learn it."""
    from lorcana.humannet import HumanNet, N_PHI, PHI
    from lorcana import encode as E
    rng = np.random.default_rng(0)
    li = PHI.index("lore")
    data = []
    for _ in range(400):
        rows = []
        for _ in range(4):
            phi = [0.0] * N_PHI
            phi[li] = float(rng.random() * 3)
            rows.append((E.KINDS.index("quest"), None, None, phi))
        tgt = int(np.argmax([r[3][li] for r in rows]))
        data.append(([0.0] * E.N_DENSE, rows, tgt))
    net = HumanNet([], hidden=8)
    net.fit(data[:300], epochs=8, lr=0.02, val=data[300:], log=lambda m: None)
    assert net.topk(data[300:], 1) > 0.8
    net2 = HumanNet.from_json(json.loads(json.dumps(net.to_json())))
    assert np.allclose(net._logits_all(data[300:])[0], net2._logits_all(data[300:])[0])


def test_human_logp_v2_is_a_distribution_and_human_policy_picks_legal_moves(tmp_path):
    d = _position(tmp_path)
    from advisor.state import build_game
    from lorcana.ai import GreedyPolicy, HumanPolicy, LookaheadPolicy, human_logp
    from lorcana.humannet import HumanNet
    net_file = tmp_path / "net2.json"
    net_file.write_text(json.dumps(HumanNet(["1-1"], hidden=4).to_json()))
    seat = d["seat"]
    hum = HumanPolicy(1, net_file=str(net_file))
    g, _, _ = build_game(dict(d["state"]), [hum, GreedyPolicy(2)] if seat == 0 else [GreedyPolicy(2), hum], seed=1)
    acts = [a for a in g.legal_actions() if a[0] != "ink"]
    lp = human_logp(hum, str(net_file), g, seat, acts)
    assert len(lp) == len(acts) and abs(sum(math.exp(x) for x in lp) - 1) < 1e-9
    sub = acts[:2]
    lp2 = human_logp(hum, str(net_file), g, seat, sub)
    assert len(lp2) == 2 and abs(sum(math.exp(x) for x in lp2) - 1) < 1e-9
    assert hum.choose_action(g, seat, g.legal_actions()) in g.legal_actions()
    look = LookaheadPolicy(1, human_prior=1.0, human_policy=str(net_file))
    assert len(look._with_w(look._human_logp, g, seat, acts)) == len(acts)


def test_shipped_v2_net_plays_a_whole_game():
    from lorcana.ai import GreedyPolicy, HumanPolicy
    from lorcana.decks import DECKS
    from lorcana.engine import Game
    names = sorted(DECKS)
    g = Game([DECKS[names[0]], DECKS[names[1]]], [HumanPolicy(1), GreedyPolicy(2)], seed=3, first=0)
    g.play_game()
    assert g.ended

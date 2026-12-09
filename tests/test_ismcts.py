"""ISMCTS (lorcana/ismcts.py): Megatron with a search tree over its own turn.

    python -m pytest tests/test_ismcts.py
"""
import ast
import pathlib

from lorcana.decks import DECKS
from lorcana.engine import Game
from lorcana.ismcts import ISMCTSPolicy


def _game(seed, **kw):
    pols = [ISMCTSPolicy(1, iters=16, mull_iters=2, **kw), ISMCTSPolicy(2, iters=16, mull_iters=2, **kw)]
    g = Game([DECKS["porfiry"], DECKS["amber-steel-worlds"]], pols, seed=seed, first=0)
    g.play_game()
    return g, pols


def test_ismcts_finishes_a_game_and_grows_a_tree():
    g, pols = _game(3)
    assert g.ended
    assert pols[0].stats["decisions"] > 0
    assert pols[0].stats["depth"] >= 2   # searched past the first action of the turn


def test_ismcts_value_only_leaf():
    g, _ = _game(4, horizon=0, vmix=1.0)
    assert g.ended


def test_ismcts_is_deterministic_for_a_seed():
    a, _ = _game(5)
    b, _ = _game(5)
    assert (a.winner, a.turn, a.players[0].lore, a.players[1].lore) == (b.winner, b.turn, b.players[0].lore, b.players[1].lore)


def test_ismcts_shares_no_code_with_optimus():
    src = pathlib.Path(__file__).resolve().parent.parent / "lorcana" / "ismcts.py"
    imports = set()
    for node in ast.walk(ast.parse(src.read_text())):
        if isinstance(node, ast.ImportFrom):
            imports.add(node.module or "")
        elif isinstance(node, ast.Import):
            imports.update(a.name for a in node.names)
    assert not any("ai" == m.split(".")[-1] or m.startswith("advisor") for m in imports), imports


def test_selfplay_records_and_policy_prior(tmp_path):
    """record=True logs visit shares; a policy net file turns on PUCT (tools/alphazero.py trains these)."""
    import json
    import numpy as np
    from lorcana.policynet import N_ACT
    from lorcana.valuenet import NAMES
    pols = [ISMCTSPolicy(1, iters=12, mull_iters=2, record=True), ISMCTSPolicy(2, iters=12, mull_iters=2, record=True)]
    g = Game([DECKS["porfiry"], DECKS["amber-steel-worlds"]], pols, seed=6, first=0)
    g.play_game()
    rows = pols[0].data + pols[1].data
    assert rows and all(len(r["a"][0]) == N_ACT and abs(sum(r["pi"]) - 1) < 0.01 for r in rows)
    rng = np.random.default_rng(0)
    n = len(NAMES) + N_ACT
    net = {"mean": [0.0] * len(NAMES), "std": [1.0] * len(NAMES),
           "layers": [[rng.normal(0, 0.1, (n, 8)).tolist(), [0.0] * 8], [rng.normal(0, 0.1, (8, 1)).tolist(), [0.0]]]}
    path = tmp_path / "policy.json"
    path.write_text(json.dumps(net))
    pols = [ISMCTSPolicy(1, iters=12, mull_iters=2, prior=str(path)), ISMCTSPolicy(2, iters=12, mull_iters=2)]
    g = Game([DECKS["porfiry"], DECKS["amber-steel-worlds"]], pols, seed=7, first=0)
    g.play_game()
    assert g.ended and pols[0].pnet is not None


def test_group_softmax():
    import importlib.util, pathlib
    import numpy as np
    spec = importlib.util.spec_from_file_location("az", pathlib.Path(__file__).resolve().parent.parent / "tools" / "alphazero.py")
    az = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(az)
    p = az.group_softmax(np.array([0.0, 1.0, 5.0, 2.0, 2.0, 2.0]), np.array([0, 2, 3]))
    assert np.allclose([p[:2].sum(), p[2], p[3:].sum()], 1.0) and np.allclose(p[3:], 1 / 3)


def test_ismcts_takes_card_level_nets():
    """lorcana/nets.py nets (value_net_cards.json, policy_net_rules.json) plug in as value and prior."""
    import os
    from lorcana.ismcts import _CardsPrior, _CardsValue
    root = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "lorcana")
    v, pr = os.path.join(root, "value_net_cards.json"), os.path.join(root, "policy_net_rules.json")
    pols = [ISMCTSPolicy(1, iters=12, mull_iters=2, value=v, prior=pr), ISMCTSPolicy(2, iters=12, mull_iters=2)]
    assert isinstance(pols[0].value[0], _CardsValue) and isinstance(pols[0].pnet, _CardsPrior)
    g = Game([DECKS["porfiry"], DECKS["amber-steel-worlds"]], pols, seed=8, first=0)
    g.play_game()
    assert g.ended


def test_value_net_ignores_inputs_that_never_varied():
    """A net trained on human games (to-move always +1) must not blow up when the other side is to move."""
    import json, os
    import numpy as np
    from lorcana.nets import ValueNet
    root = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "lorcana")
    d = json.load(open(os.path.join(root, "value_net_cards.json")))
    d["std"] = list(d["std"])
    d["std"][16] = 1e-6
    net = ValueNet.from_json(d)
    assert np.all(net.std >= 1e-3)
    g = Game([DECKS["porfiry"], DECKS["amber-steel-worlds"]], [ISMCTSPolicy(1, iters=4), ISMCTSPolicy(2, iters=4)], seed=9)
    g.setup()
    assert abs(net.logit(g, 0)) < 50 and abs(net.logit(g, 1)) < 50


def _az():
    import importlib.util
    spec = importlib.util.spec_from_file_location("az", pathlib.Path(__file__).resolve().parent.parent / "tools" / "alphazero.py")
    az = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(az)
    return az


def test_playout_cap_randomization_and_root_value_are_recorded():
    """Run 3 self-play options: some decisions searched deeper and marked full; every row keeps the root value."""
    import os
    root = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "lorcana")
    pr = os.path.join(root, "policy_net_rules.json")
    kw = dict(iters=8, mull_iters=2, record=True, full_iters=20, full_frac=0.5, prior=pr, dirichlet=0.3)
    pols = [ISMCTSPolicy(1, **kw), ISMCTSPolicy(2, **kw)]
    g = Game([DECKS["porfiry"], DECKS["amber-steel-worlds"]], pols, seed=10, first=0)
    g.play_game()
    rows = pols[0].data + pols[1].data
    assert g.ended and rows
    assert all(0.0 <= r["q"] <= 1.0 for r in rows)
    full = [r["full"] for r in rows]
    assert any(full) and not all(full)


def test_root_noise_keeps_a_distribution():
    import os
    root = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "lorcana")
    from lorcana.ismcts import Node
    pol = ISMCTSPolicy(1, iters=4, prior=os.path.join(root, "policy_net_rules.json"), dirichlet=0.3)
    g = Game([DECKS["porfiry"], DECKS["amber-steel-worlds"]], [pol, ISMCTSPolicy(2, iters=4)], seed=11)
    g.setup()
    acts = g.legal_actions()
    node = Node()
    pol._noisy_root(g, 0, node, acts)
    assert set(node.prior) == set(acts) and abs(sum(node.prior.values()) - 1) < 1e-6


def test_run3_targets_and_gate_rules():
    az = _az()
    r = {"y": 1, "q": 0.4, "a": [[0], [1]], "pi": [0.5, 0.5]}
    assert az.value_target(r, 0.0) == 1.0 and abs(az.value_target(r, 0.5) - 0.7) < 1e-9
    assert az.value_target({"y": 0}, 0.5) == 0.0   # rows from runs 1-2 have no root value: game result only
    rows = [dict(r, full=True), dict(r, full=False), dict(r)]
    assert len(az.policy_rows(rows)) == 2
    assert az.gate_keeps(0.505, "H1", 0.52) and not az.gate_keeps(0.56, "H0", 0.52)
    assert az.gate_keeps(0.53, "none", 0.52) and not az.gate_keeps(0.51, None, 0.52)


def test_human_move_model_as_prior():
    """lorcana/humannet.py files ("kind": "human2") plug in as PUCT priors; inking keeps a fixed share."""
    import os
    from lorcana.ismcts import _HumanPrior
    root = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "lorcana", "data")
    pol = ISMCTSPolicy(1, iters=8, mull_iters=2, prior=os.path.join(root, "human_policy3_nogain.json"))
    assert isinstance(pol.pnet, _HumanPrior)
    g = Game([DECKS["porfiry"], DECKS["amber-steel-worlds"]], [pol, ISMCTSPolicy(2, iters=8, mull_iters=2)], seed=12, first=0)
    g.setup()
    acts = g.legal_actions()
    pr = pol.pnet.probs(g, g.active, acts)
    assert abs(sum(pr) - 1) < 1e-6 and all(x >= 0 for x in pr)
    if any(a[0] == "ink" for a in acts) and any(a[0] != "ink" for a in acts):
        assert abs(sum(x for a, x in zip(acts, pr) if a[0] == "ink") - 0.5) < 1e-6
    g.play_game()
    assert g.ended

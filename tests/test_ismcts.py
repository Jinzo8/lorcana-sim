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

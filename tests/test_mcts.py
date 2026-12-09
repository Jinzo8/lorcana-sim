"""Megatron (lorcana/mcts.py), the independent rival AI.

    python -m pytest tests/test_mcts.py
"""
import ast
import pathlib

from lorcana.decks import DECKS
from lorcana.engine import Game
from lorcana.mcts import MCTSPolicy


def test_megatron_finishes_a_game_against_itself():
    pols = [MCTSPolicy(1, iters=8, mull_iters=2), MCTSPolicy(2, iters=8, mull_iters=2)]
    g = Game([DECKS["porfiry"], DECKS["amber-steel-worlds"]], pols, seed=3, first=0)
    g.play_game()
    assert g.ended
    assert pols[0].stats["decisions"] > 0


def test_megatron_shares_no_code_with_optimus():
    src = pathlib.Path(__file__).resolve().parent.parent / "lorcana" / "mcts.py"
    imports = set()
    for node in ast.walk(ast.parse(src.read_text())):
        if isinstance(node, ast.ImportFrom):
            imports.add(node.module or "")
        elif isinstance(node, ast.Import):
            imports.update(a.name for a in node.names)
    assert not any("ai" == m.split(".")[-1] or m.startswith("advisor") or "mulligan" in m for m in imports), imports


def test_megatron_never_passes_with_a_castable_character_or_item():
    """play_guard (default since 2026-12-09): no "end" while a character or item can still be played."""
    from lorcana.decks import EXTRA_DECKS
    bad = []
    pols = [MCTSPolicy(5, iters=8, mull_iters=2), MCTSPolicy(6, iters=8, mull_iters=2)]
    g = Game([EXTRA_DECKS["amethyst-steel-ccq"], EXTRA_DECKS["amethyst-ruby-glasgow"]], pols, seed=7, first=0)
    for pol in pols:
        orig = pol.choose_action

        def wrapped(gg, p, actions, orig=orig):
            a = orig(gg, p, actions)
            if gg is g and a[0] == "end" and any(
                    x[0] in ("play", "shift") and gg.cr(x[1]).d.type in ("character", "item") for x in actions):
                bad.append((gg.turn, p))
            return a
        pol.choose_action = wrapped
    g.play_game()
    assert g.ended and not bad, bad

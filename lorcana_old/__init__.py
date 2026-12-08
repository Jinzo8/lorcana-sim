"""The AI as of main at 8b63501 (the code PR #40 ran on), loaded beside the current package.

Only the AI modules are old (ai, mcts, learned, opponent, mulligan, duels_mulligan). Every rules module
is aliased to the current `lorcana` package, so both AIs play under one rules engine and share card
objects, GameOver and Game."""
import importlib, sys
_RULES = ["engine", "abilities", "cards", "decks", "generic", "textparse", "custom", "custom_kit",
          "custom_cards1", "custom_cards2", "custom_cards3", "custom_cards4", "custom_cards5"]
for _m in _RULES:
    sys.modules[__name__ + "." + _m] = importlib.import_module("lorcana." + _m)

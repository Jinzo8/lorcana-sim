"""AlphaGo-style leaf mixing for the look-ahead AI (LookaheadPolicy roll_mix): fast rules-only playouts past the
look-ahead horizon, blended with the evaluation as AlphaGo blended its value net and rollouts."""
import os
import random
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from lorcana.ai import LookaheadPolicy  # noqa: E402
from lorcana.decks import DECKS  # noqa: E402
from lorcana.engine import Game  # noqa: E402


class LeafMixTest(unittest.TestCase):
    def _game(self, kw, seed=3):
        g = Game([DECKS["porfiry"], DECKS["detectives-worlds"]],
                 [LookaheadPolicy(1, **kw), LookaheadPolicy(2)], seed=seed, first=0)
        g.play_game()
        return g

    def test_finishes_and_is_deterministic(self):
        a = self._game({"roll_mix": 0.5, "roll_n": 2})
        b = self._game({"roll_mix": 0.5, "roll_n": 2})
        self.assertTrue(a.ended)
        self.assertEqual((a.winner, a.turn), (b.winner, b.turn))

    def test_playout_result_in_range(self):
        pol = LookaheadPolicy(1, roll_mix=0.5, roll_n=3)
        g = Game([DECKS["porfiry"], DECKS["detectives-worlds"]], [pol, LookaheadPolicy(2)], seed=4, first=0)
        for _ in range(4):
            g.take_turn()
        before = (g.turn, [pl.lore for pl in g.players], [len(pl.hand) for pl in g.players])
        z = pol._fast_playouts(g, 0, random.Random(0))
        self.assertTrue(0.0 <= z <= 1.0)
        # playouts run on copies: the game itself is untouched
        self.assertEqual(before, (g.turn, [pl.lore for pl in g.players], [len(pl.hand) for pl in g.players]))

    def test_off_by_default(self):
        self.assertEqual(LookaheadPolicy(1).roll_mix, 0.0)


if __name__ == "__main__":
    unittest.main()

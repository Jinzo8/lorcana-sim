"""Phase 1 testing tools: SPRT in h2h_all.py and Bradley-Terry ratings in tools/league.py."""
import os
import random
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tools"))

import h2h_all  # noqa: E402
import league  # noqa: E402


class SPRTTest(unittest.TestCase):
    def test_llr_sign(self):
        good = [0.75, 0.5, 0.75, 0.5, 0.5, 1.0] * 5    # mean ~0.67: favours "+3 points"
        bad = [0.25, 0.5, 0.5, 0.25, 0.5, 0.5] * 5     # mean ~0.42: favours "no gain"
        self.assertGreater(h2h_all.sprt_llr(good, 0.5, 0.53), 0)
        self.assertLess(h2h_all.sprt_llr(bad, 0.5, 0.53), 0)

    def test_aa_test_is_neutral(self):
        # an A/A test gives identical games, so every block scores exactly 0.5: no evidence either way
        llr = h2h_all.sprt_llr([0.5] * 50, 0.5, 0.53)
        lo, hi = h2h_all.sprt_bounds(0.05, 0.05)
        self.assertTrue(lo < llr < hi or llr <= lo)

    def test_bounds(self):
        lo, hi = h2h_all.sprt_bounds(0.05, 0.05)
        self.assertAlmostEqual(hi, 2.944, places=2)
        self.assertAlmostEqual(lo, -2.944, places=2)


class BradleyTerryTest(unittest.TestCase):
    def test_recovers_ratings(self):
        rng = random.Random(0)
        true = {"greedy": 0, "x": 150, "y": 300}
        games = []
        for a, b in [("greedy", "x"), ("x", "y"), ("greedy", "y")]:
            pa = 1 / (1 + 10 ** ((true[b] - true[a]) / 400))
            games += [(a, b, 1.0 if rng.random() < pa else 0.0) for _ in range(2000)]
        r = league.elo(league.fit_bt(games, list(true)), list(true))
        self.assertEqual(r["greedy"], 0.0)
        self.assertAlmostEqual(r["x"], 150, delta=30)
        self.assertAlmostEqual(r["y"], 300, delta=30)


if __name__ == "__main__":
    unittest.main()

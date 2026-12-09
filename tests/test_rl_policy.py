"""tools/rl_policy.py: the REINFORCE gradient and the in-memory human-net player."""
import os
import sys
import unittest

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools"))

from lorcana.decks import DECKS  # noqa: E402
from lorcana.engine import Game  # noqa: E402
from lorcana.humannet import N_PHI, HumanNet, load_human  # noqa: E402
import rl_policy as R  # noqa: E402


def toy(seed=0):
    rng = np.random.default_rng(seed)
    net = HumanNet(["a", "b", "c"], n_dense=5, hidden=4, seed=seed)
    for k in net.P:
        net.P[k] = rng.normal(0, 0.3, net.P[k].shape)
    items = []
    for _ in range(6):
        n = int(rng.integers(2, 5))
        rows = [(int(rng.integers(0, 3)), ["a", "b", None][int(rng.integers(0, 3))], None,
                 list(rng.normal(0, 1, N_PHI))) for _ in range(n)]
        items.append((list(rng.normal(0, 1, 5)), rows, int(rng.integers(0, n))))
    return net, items


def loss(net, items, w, temp=1.0):
    zs = [z / temp for z in net._logits_all(items)]
    return sum(wi * (np.log(np.exp(z - z.max()).sum()) + z.max() - z[t]) for wi, z, (_, _, t) in zip(w, zs, items))


class TestRL(unittest.TestCase):
    def test_grad_matches_finite_difference(self):
        net, items = toy()
        w = np.array([0.5, -1.0, 0.3, 1.0, -0.2, 0.7])
        gr = net._grads(items, w)
        eps = 1e-6
        for k in ("Wk", "Wc", "Wp", "H", "v"):
            idx = tuple(int(i) for i in np.argwhere(np.abs(gr[k]) > 1e-4)[0])
            old = net.P[k][idx]
            net.P[k][idx] = old + eps
            up = loss(net, items, w)
            net.P[k][idx] = old - eps
            dn = loss(net, items, w)
            net.P[k][idx] = old
            self.assertAlmostEqual(gr[k][idx], (up - dn) / (2 * eps), places=5, msg=k)

    def test_grad_at_a_sampling_temperature(self):
        """Moves sampled at temp 0.5 come from softmax(z / 0.5): the REINFORCE gradient must be that policy's."""
        net, items = toy(2)
        w = np.array([0.5, -1.0, 0.3, 1.0, -0.2, 0.7])
        gr = net._grads(items, w, temp=0.5)
        eps = 1e-6
        for k in ("Wk", "Wc", "Wp", "H", "v"):
            idx = tuple(int(i) for i in np.argwhere(np.abs(gr[k]) > 1e-4)[0])
            old = net.P[k][idx]
            net.P[k][idx] = old + eps
            up = loss(net, items, w, 0.5)
            net.P[k][idx] = old - eps
            dn = loss(net, items, w, 0.5)
            net.P[k][idx] = old
            self.assertAlmostEqual(gr[k][idx], (up - dn) / (2 * eps), places=5, msg=k)

    def test_positive_advantage_raises_the_chosen_move(self):
        net, items = toy(1)
        before = [np.exp(z[t] - np.log(np.exp(z).sum())) for z, (_, _, t) in zip(net._logits_all(items), items)]
        games = [{"spec": "x", "z": 1.0, "traj": items}, {"spec": "x", "z": -1.0, "traj": []}]
        adam = {"t": 0, "m": {k: np.zeros_like(v) for k, v in net.P.items()},
                "s": {k: np.zeros_like(v) for k, v in net.P.items()}}
        R.pg_update(net, games, adam, lr=1e-2, l2=0.0, anchor=None)
        after = [np.exp(z[t] - np.log(np.exp(z).sum())) for z, (_, _, t) in zip(net._logits_all(items), items)]
        self.assertGreater(sum(after), sum(before))

    def test_ppo_epochs_and_margin_run(self):
        """PPO passes (ratio-clipped reuse) and the lore-margin reward still raise the moves of a won game."""
        net, items = toy(2)
        zs = net._logits_all(items)
        old = [float(z[t] - z.max() - np.log(np.exp(z - z.max()).sum())) for z, (_, _, t) in zip(zs, items)]
        before = sum(np.exp(o) for o in old)
        games = [{"spec": "x", "z": 1.0, "margin": 0.5, "traj": items, "logp": old},
                 {"spec": "x", "z": -1.0, "margin": -0.5, "traj": [], "logp": []}]
        adam = {"t": 0, "m": {k: np.zeros_like(v) for k, v in net.P.items()},
                "s": {k: np.zeros_like(v) for k, v in net.P.items()}}
        R.pg_update(net, games, adam, lr=1e-2, l2=0.0, anchor=None, epochs=4, margin=0.5)
        after = [np.exp(z[t] - np.log(np.exp(z).sum())) for z, (_, _, t) in zip(net._logits_all(items), items)]
        self.assertGreater(sum(after), before)
        self.assertEqual(adam["t"], 4)

    def test_critic_features_match_the_value_net(self):
        """vfeat + critic_rows give ValueNet.logit's inputs, so the critic scores recorded positions as it would live."""
        from lorcana.nets import load as load_net
        critic = load_net(os.path.join(ROOT, "results", "baseline", "value.json"))
        net = load_human(os.path.join(ROOT, "lorcana", "data", "human_policy4.json"))
        me = R.RLPolicy(3, net, temp=1.0, record=True)
        seen = []
        orig = me._choose_action

        def spy(g, p, actions):
            seen.append(critic.logit(g, p))
            return orig(g, p, actions)
        me._choose_action = spy
        import h2h_all as H
        from lorcana.bots import bot_config
        g = Game([DECKS["porfiry"], DECKS["amber-steel-worlds"]], [me, H.make(bot_config("cody"), 4)], seed=9, first=0)
        g.play_game()
        self.assertTrue(me.vfeat)
        z = critic.predict(*R.critic_rows(critic, me.vfeat))
        live = set(round(x, 6) for x in seen)
        self.assertTrue(all(round(float(x), 6) in live for x in z))

    def test_values_give_per_decision_advantages(self):
        net, items = toy(3)
        games = [{"spec": "x", "z": 1.0, "traj": items, "logp": [0.0] * len(items)}]
        adam = {"t": 0, "m": {k: np.zeros_like(v) for k, v in net.P.items()},
                "s": {k: np.zeros_like(v) for k, v in net.P.items()}}
        vals = [[0.5] * len(items)]
        n, madv = R.pg_update(net, games, adam, lr=1e-3, l2=0.0, anchor=None, values=vals)
        self.assertEqual(n, len(items))
        self.assertAlmostEqual(madv, 0.5)

    def test_greedy_learner_plays_like_the_plain_net(self):
        """At temp 0 the in-memory player on human_policy4 makes the plain human net's moves (MOOO before its
        2026-12-09 extras: guard, gain, trade, challenge lean): same seeded game, same result."""
        import h2h_all as H
        net = load_human(os.path.join(ROOT, "lorcana", "data", "human_policy4.json"))
        ends = []
        for mine in (True, False):
            pols = []
            for s in (11, 12):
                if mine:
                    p = R.RLPolicy(s, net, temp=0.0, record=True)
                    p.mull_style, p.mull_human = "steady", 0.0
                else:
                    p = H.make({"ai": "human", "kw": {"temp": 0.0, "net_file": "data/human_policy4.json"},
                                **R.LEARNER_MULL}, s)
                pols.append(p)
            g = Game([DECKS["porfiry"], DECKS["amber-steel-worlds"]], pols, seed=5, first=0)
            ends.append((g.play_game(), g.turn, g.players[0].lore, g.players[1].lore))
            if mine:
                self.assertTrue(pols[0].traj)
        self.assertEqual(ends[0], ends[1])


if __name__ == "__main__":
    unittest.main()

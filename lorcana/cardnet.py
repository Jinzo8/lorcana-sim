"""Shared card-level value net for both AIs: p's chance to win from a position, knowing which cards are where.

Inputs (all from p's view; the opponent's hand is only counted, never looked at):
- dense: Megatron's 52 totals (lorcana/valuenet.py features: lore, board lore, strength, ink, hand size...);
- cards: a bag of (zone, card) pairs over 9 zones: my hand, my ready / exerted characters, my other cards in
  play (items, locations), the opponent's ready / exerted characters and other cards in play, and both discards.
  A damaged character also adds a (damaged, card) pair, so the net can learn which damaged cards are about to die.
Each (zone, card) pair has a learned vector added into the first hidden layer (a "deep set"), so card value,
synergy with totals, and what is exposed (exerted) are learned instead of hand-written.

Net: dense + card vectors -> 128 tanh -> 64 tanh -> logit, plus a direct linear path on the dense inputs.
Training targets are soft (0..1): a mix of the game result and an eval-free Monte Carlo value of the position
(tools/cardnet_data.py, tools/cardnet_train.py). Pure numpy.

Used by Optimus through the evaluation weight cnet_blend (lorcana/ai.py) and by Megatron through value=<path>
(lorcana/mcts.py), both reading the same file (default lorcana/cardnet.json).
"""
import json
import math
import os

import numpy as np

from . import valuenet

NET_PATH = os.path.join(os.path.dirname(__file__), "cardnet.json")
ZONES = ("my_hand", "my_ready", "my_exerted", "my_other", "op_ready", "op_exerted", "op_other",
         "my_discard", "op_discard", "my_damaged", "op_damaged")


def card_ids():
    """Every card id the sim knows (benchmark decks and review decks), stable order."""
    from .decks import DECKS
    ids = {d for deck in DECKS.values() for d in deck}
    try:
        from .decks import REVIEW_DECKS
        ids |= {d for deck in REVIEW_DECKS.values() for d in deck}
    except ImportError:
        pass
    return sorted(ids)


def dense(g, p):
    return valuenet.features(g, p)


def bag(g, p, vmap, nc):
    """(zone, card) indices for p's view. vmap: card id -> 1.., 0 = unknown card."""
    me, op = g.players[p], g.players[1 - p]
    cr = g.cr
    Z = {z: i * nc for i, z in enumerate(ZONES)}
    idx = [Z["my_hand"] + vmap.get(cr(u).def_id, 0) for u in me.hand]
    for side, pl in (("my", me), ("op", op)):
        for u in pl.play:
            c = cr(u)
            k = vmap.get(c.def_id, 0)
            if c.d.type == "character":
                idx.append(Z[side + ("_exerted" if c.exerted else "_ready")] + k)
                if c.damage:
                    idx.append(Z[side + "_damaged"] + k)
            else:
                idx.append(Z[side + "_other"] + k)
        dz = Z[side + "_discard"]
        idx += [dz + vmap.get(cr(u).def_id, 0) for u in pl.discard]
    return idx


class CardNet:
    def __init__(self, vocab_ids=None, n_dense=len(valuenet.NAMES), h1=128, h2=64, seed=0):
        self.vocab_ids = list(vocab_ids if vocab_ids is not None else card_ids())
        self.vmap = {d: i + 1 for i, d in enumerate(self.vocab_ids)}
        self.nc = len(self.vocab_ids) + 1
        r = np.random.default_rng(seed)
        self.mean = np.zeros(n_dense); self.std = np.ones(n_dense)
        self.P = {
            "Wd": r.normal(0, 1 / math.sqrt(n_dense), (n_dense, h1)),
            "Ws": r.normal(0, 0.02, (len(ZONES) * self.nc + 1, h1)),   # last row: padding, kept at 0
            "b1": np.zeros(h1),
            "W2": r.normal(0, 1 / math.sqrt(h1), (h1, h2)),
            "b2": np.zeros(h2),
            "w3": r.normal(0, 1 / math.sqrt(h2), h2),
            "b3": np.zeros(1),
            "wlin": np.zeros(n_dense),
        }
        self.P["Ws"][-1] = 0
        self.meta = {}

    @property
    def pad(self):
        return self.P["Ws"].shape[0] - 1

    # ------------------------------------------------------------ inference
    def encode(self, g, p):
        return dense(g, p), bag(g, p, self.vmap, self.nc)

    def logit(self, g, p):
        d, s = self.encode(g, p)
        x = (np.asarray(d, float) - self.mean) / self.std
        P = self.P
        h = P["b1"] + x @ P["Wd"]
        if s:
            h = h + P["Ws"][s].sum(axis=0)
        h = np.tanh(h)
        h2 = np.tanh(h @ P["W2"] + P["b2"])
        return float(h2 @ P["w3"] + P["b3"][0] + x @ P["wlin"])

    def __call__(self, g, p):
        """p's chance to win, in [0, 1] (the interface Megatron's playouts use)."""
        if g.ended:
            return 0.5 if g.winner is None else (1.0 if g.winner == p else 0.0)
        z = max(-30.0, min(30.0, self.logit(g, p)))
        return 1.0 / (1.0 + math.exp(-z))

    # ------------------------------------------------------------ training
    def _pad(self, rows):
        L = max(1, max((len(r) for r in rows), default=1))
        M = np.full((len(rows), L), self.pad, dtype=np.int64)
        for i, r in enumerate(rows):
            M[i, :len(r)] = r
        return M

    def forward(self, X, I):
        P = self.P
        a1 = X @ P["Wd"] + P["Ws"][I].sum(axis=1) + P["b1"]
        H1 = np.tanh(a1)
        H2 = np.tanh(H1 @ P["W2"] + P["b2"])
        z = H2 @ P["w3"] + P["b3"][0] + X @ P["wlin"]
        return H1, H2, z

    def predict(self, D, S, standardised=False):
        X = np.asarray(D, float)
        if not standardised:
            X = (X - self.mean) / self.std
        out = [self.forward(X[i:i + 4096], self._pad(S[i:i + 4096]))[2] for i in range(0, len(X), 4096)]
        return np.concatenate(out) if out else np.zeros(0)

    def fit(self, D, S, y, wts=None, val=None, epochs=10, lr=2e-3, batch=256, l2=1e-5, seed=0, log=print):
        X = np.asarray(D, float)
        self.mean = X.mean(axis=0)
        self.std = np.where(X.std(axis=0) < 1e-3, 1.0, X.std(axis=0))
        X = (X - self.mean) / self.std
        y = np.asarray(y, float)
        wts = np.ones(len(y)) if wts is None else np.asarray(wts, float)
        P = self.P
        m = {k: np.zeros_like(v) for k, v in P.items()}
        v2 = {k: np.zeros_like(v) for k, v in P.items()}
        t = 0
        rng = np.random.default_rng(seed)
        best = None
        for ep in range(epochs):
            order = rng.permutation(len(y))
            for s0 in range(0, len(y), batch):
                b = order[s0:s0 + batch]
                Xb, Ib = X[b], self._pad([S[i] for i in b])
                H1, H2, z = self.forward(Xb, Ib)
                pr = 1 / (1 + np.exp(-np.clip(z, -30, 30)))
                dz = (pr - y[b]) * wts[b] / wts[b].sum()
                G = {"w3": H2.T @ dz, "b3": np.array([dz.sum()]), "wlin": Xb.T @ dz}
                dH2 = np.outer(dz, P["w3"]) * (1 - H2 * H2)
                G["W2"] = H1.T @ dH2
                G["b2"] = dH2.sum(axis=0)
                dH1 = (dH2 @ P["W2"].T) * (1 - H1 * H1)
                G["Wd"] = Xb.T @ dH1
                G["b1"] = dH1.sum(axis=0)
                gWs = np.zeros_like(P["Ws"])
                np.add.at(gWs, Ib, dH1[:, None, :])
                gWs[-1] = 0
                G["Ws"] = gWs
                t += 1
                for k in P:
                    gk = G[k] + (l2 * P[k] if k in ("Wd", "Ws", "W2", "w3", "wlin") else 0)
                    m[k] = 0.9 * m[k] + 0.1 * gk
                    v2[k] = 0.999 * v2[k] + 0.001 * gk * gk
                    P[k] -= lr * (m[k] / (1 - 0.9 ** t)) / (np.sqrt(v2[k] / (1 - 0.999 ** t)) + 1e-8)
                P["Ws"][-1] = 0
            msg = f"  epoch {ep + 1}: train loss {self.loss(X, S, y, True):.4f}"
            if val is not None:
                vl = self.loss(*val)
                msg += f", held-out loss {vl:.4f}"
                if best is None or vl < best[0]:
                    best = (vl, {k: v.copy() for k, v in P.items()})
            log(msg)
        if best is not None:
            self.P = best[1]
            log(f"  kept the best epoch: held-out loss {best[0]:.4f}")

    def loss(self, D, S, y, standardised=False):
        """Cross-entropy against soft targets (log loss when the targets are 0/1)."""
        z = self.predict(D, S, standardised)
        pr = np.clip(1 / (1 + np.exp(-np.clip(z, -30, 30))), 1e-7, 1 - 1e-7)
        y = np.asarray(y, float)
        return float(-(y * np.log(pr) + (1 - y) * np.log(1 - pr)).mean())

    # ------------------------------------------------------------ io
    def save(self, path):
        d = {"kind": "cardnet", "zones": list(ZONES), "vocab": self.vocab_ids, "mean": self.mean.tolist(),
             "std": self.std.tolist(), "params": {k: v.tolist() for k, v in self.P.items()}, "meta": self.meta}
        with open(path, "w") as f:
            json.dump(d, f)

    @classmethod
    def load(cls, path):
        d = json.load(open(path))
        net = cls.__new__(cls)
        net.vocab_ids = d["vocab"]
        net.vmap = {c: i + 1 for i, c in enumerate(net.vocab_ids)}
        net.nc = len(net.vocab_ids) + 1
        net.mean = np.asarray(d["mean"], float); net.std = np.asarray(d["std"], float)
        net.P = {k: np.asarray(v, float) for k, v in d["params"].items()}
        net.meta = d.get("meta", {})
        return net


_NETS = {}


def get(path=None):
    path = path or NET_PATH
    if not os.path.isabs(path) and not os.path.exists(path):
        path = os.path.join(os.path.dirname(__file__), path)
    net = _NETS.get(path)
    if net is None:
        net = _NETS[path] = CardNet.load(path)
    return net


def is_cardnet(path):
    """True when the JSON file at path is a CardNet (so Megatron's value= option can take either kind)."""
    try:
        if not os.path.isabs(path) and not os.path.exists(path):
            path = os.path.join(os.path.dirname(__file__), path)
        with open(path) as f:
            return f.read(40).find('"cardnet"') >= 0
    except OSError:
        return False

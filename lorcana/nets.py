"""Small learned nets in plain numpy (no deep-learning package needed): a value net and a policy net.

ValueNet: chance to win from one player's side. Input: lorcana/encode.py's dense features (standardised) and
its bag of (zone, card) indices. One hidden layer (tanh), one logit out. The card part of the first layer is a
learned vector per (zone, card), summed over the cards present.

PolicyNet: a score for each legal action; softmax over the legal actions gives the move probabilities. Score =
per-kind weights on [1, dense features] + a weight per (kind, acting card) + a weight per challenged card +
per-kind weight on the one-step greedy score gain of the action (so the net learns a correction to greedy).

Both save to JSON with the card vocabulary they were trained on, so adding decks later does not scramble them.
"""
import json
import math

import numpy as np

from . import encode as E


def _vocab_map(ids):
    return {d: i + 1 for i, d in enumerate(ids)}


class ValueNet:
    def __init__(self, n_dense=E.N_DENSE, hidden=32, vocab_ids=None, seed=0):
        self.vocab_ids = list(vocab_ids if vocab_ids is not None else sorted(E.vocab()))
        self.vmap = _vocab_map(self.vocab_ids)
        nc = len(self.vocab_ids) + 1
        self.nc = nc
        rng = np.random.default_rng(seed)
        self.mean = np.zeros(n_dense)
        self.std = np.ones(n_dense)
        self.Wd = rng.normal(0, 0.1, (n_dense, hidden))
        self.Ws = rng.normal(0, 0.02, (len(E.ZONES) * nc, hidden))
        self.b1 = np.zeros(hidden)
        self.w2 = rng.normal(0, 0.1, hidden)
        self.b2 = 0.0
        self.wlin = np.zeros(n_dense)   # direct linear path (starts as a logistic model on the dense features)

    # ---------------------------------------------------------------- features
    def sparse(self, g, p):
        nc, v = self.nc, self.vmap
        me, op = g.players[p], g.players[1 - p]
        cr = g.cr
        idx = []
        for z, cards in enumerate((me.hand, me.play, op.play, op.discard)):
            base = z * nc
            for u in cards:
                idx.append(base + v.get(cr(u).def_id, 0))
        return idx

    def logit(self, g, p):
        x = (np.asarray(E.dense(g, p)) - self.mean) / self.std
        idx = self.sparse(g, p)
        h = self.b1 + x @ self.Wd
        if idx:
            h = h + self.Ws[idx].sum(axis=0)
        return float(np.tanh(h) @ self.w2 + self.b2 + x @ self.wlin)

    # ---------------------------------------------------------------- training
    def _forward(self, X, S):
        H = np.tanh(self.b1 + X @ self.Wd + S @ self.Ws)
        return H, H @ self.w2 + self.b2 + X @ self.wlin

    def fit(self, dense_rows, sparse_rows, y, epochs=8, lr=3e-3, batch=256, l2=1e-4, val=None, log=print, seed=0,
            keep_norm=False):
        """keep_norm: fine-tune a trained net (keep its input standardisation instead of refitting it)."""
        X = np.asarray(dense_rows, dtype=float)
        if not keep_norm:
            self.mean = X.mean(axis=0)
            self.std = X.std(axis=0) + 1e-6
        self.std = _safe_std(self.std)
        X = (X - self.mean) / self.std
        y = np.asarray(y, dtype=float)
        n = len(y)
        params = ["Wd", "Ws", "b1", "w2", "b2", "wlin"]
        m = {k: np.zeros_like(np.asarray(getattr(self, k), dtype=float)) for k in params}
        v = {k: np.zeros_like(np.asarray(getattr(self, k), dtype=float)) for k in params}
        t = 0
        rng = np.random.default_rng(seed)
        best = None   # (held-out log loss, params): with val, the best epoch is kept, not the last
        for ep in range(epochs):
            order = rng.permutation(n)
            for s in range(0, n, batch):
                b = order[s:s + batch]
                Xb = X[b]
                Sb = _bag(sparse_rows, b, self.Ws.shape[0])
                H, z = self._forward(Xb, Sb)
                pr = 1 / (1 + np.exp(-z))
                dz = (pr - y[b]) / len(b)
                grads = {"w2": H.T @ dz + l2 * self.w2, "b2": dz.sum(), "wlin": Xb.T @ dz + l2 * self.wlin}
                dH = np.outer(dz, self.w2) * (1 - H * H)
                grads["Wd"] = Xb.T @ dH + l2 * self.Wd
                grads["Ws"] = Sb.T @ dH + l2 * self.Ws
                grads["b1"] = dH.sum(axis=0)
                t += 1
                for k in params:
                    gk = grads[k]
                    m[k] = 0.9 * m[k] + 0.1 * gk
                    v[k] = 0.999 * v[k] + 0.001 * gk * gk
                    step = lr * (m[k] / (1 - 0.9 ** t)) / (np.sqrt(v[k] / (1 - 0.999 ** t)) + 1e-8)
                    setattr(self, k, getattr(self, k) - step)
            msg = f"  epoch {ep + 1}: train log loss {self.log_loss(X, sparse_rows, y, standardised=True):.4f}"
            if val is not None:
                vl = self.log_loss(*val)
                msg += f", held-out log loss {vl:.4f}, accuracy {self.accuracy(*val):.3f}"
                if best is None or vl < best[0]:
                    best = (vl, {k: np.array(getattr(self, k), dtype=float, copy=True) for k in params})
            log(msg)
        if best is not None:
            for k, x in best[1].items():
                setattr(self, k, float(x) if k == "b2" else x)
            log(f"  kept the best epoch: held-out log loss {best[0]:.4f}")

    def predict(self, dense_rows, sparse_rows, standardised=False):
        X = np.asarray(dense_rows, dtype=float)
        if not standardised:
            X = (X - self.mean) / self.std
        out = []
        for s in range(0, len(X), 2048):
            idx = list(range(s, min(len(X), s + 2048)))
            _, z = self._forward(X[idx], _bag(sparse_rows, idx, self.Ws.shape[0], offset=0))
            out.append(z)
        return np.concatenate(out) if out else np.zeros(0)

    def log_loss(self, dense_rows, sparse_rows, y, standardised=False):
        z = self.predict(dense_rows, sparse_rows, standardised)
        y = np.asarray(y, dtype=float)
        pr = np.clip(1 / (1 + np.exp(-z)), 1e-7, 1 - 1e-7)
        return float(-(y * np.log(pr) + (1 - y) * np.log(1 - pr)).mean())

    def accuracy(self, dense_rows, sparse_rows, y):
        z = self.predict(dense_rows, sparse_rows)
        y = np.asarray(y)
        keep = y != 0.5
        return float(((z[keep] > 0) == (y[keep] > 0.5)).mean())

    # ---------------------------------------------------------------- io
    def to_json(self):
        return {"kind": "value", "vocab": self.vocab_ids, "mean": self.mean.tolist(), "std": self.std.tolist(),
                "Wd": self.Wd.tolist(), "Ws": self.Ws.tolist(), "b1": self.b1.tolist(), "w2": self.w2.tolist(),
                "b2": float(self.b2), "wlin": self.wlin.tolist()}

    @classmethod
    def from_json(cls, d):
        net = cls.__new__(cls)
        net.vocab_ids = d["vocab"]
        net.vmap = _vocab_map(net.vocab_ids)
        net.nc = len(net.vocab_ids) + 1
        for k in ("mean", "std", "Wd", "Ws", "b1", "w2", "wlin"):
            setattr(net, k, np.asarray(d[k], dtype=float))
        net.b2 = float(d["b2"])
        net.std = _safe_std(net.std)
        return net


def _safe_std(std):
    """An input that never varied in training (e.g. "to move" in human games, where only the replay owner's own
    decisions are kept) has std ~1e-6; any other value then reaches the net scaled by about a million and saturates
    it. Such inputs are scaled by 1 instead (the weights learned nothing from them anyway)."""
    std = np.asarray(std, dtype=float)
    return np.where(std < 1e-3, 1.0, std)


def _bag(sparse_rows, rows, width, offset=0):
    """Count matrix (len(rows) x width) for the sparse index lists of the given rows."""
    M = np.zeros((len(rows), width))
    for r, i in enumerate(rows):
        for j in sparse_rows[i]:
            M[r, j] += 1
    return M


class PolicyNet:
    """Linear softmax policy over legal actions (see module doc)."""

    def __init__(self, n_dense=E.N_DENSE, vocab_ids=None, use_gain=True):
        self.use_gain = use_gain   # False: rules-only net (no greedy score input), usable by Megatron
        self.vocab_ids = list(vocab_ids if vocab_ids is not None else sorted(E.vocab()))
        self.vmap = _vocab_map(self.vocab_ids)
        nc = len(self.vocab_ids) + 1
        self.nc = nc
        K = len(E.KINDS)
        self.mean = np.zeros(n_dense)
        self.std = np.ones(n_dense)
        self.Wk = np.zeros((K, n_dense + 1))     # kind x [1, dense]
        self.Wc = np.zeros((K, nc))              # kind x acting card
        self.Wt = np.zeros(nc)                   # challenged card
        self.Wg = np.ones(K) * (0.1 if use_gain else 0.0)   # kind x greedy score gain

    def card(self, g, u):
        return self.vmap.get(g.cr(u).def_id, 0) if isinstance(u, int) and u in g.cards else 0

    def featurize(self, g, p, actions, gains):
        x = (np.asarray(E.dense(g, p)) - self.mean) / self.std
        rows = []
        for a, gain in zip(actions, gains):
            k = E.action_kind(a)
            c = self.card(g, a[1]) if len(a) > 1 else 0
            t = self.card(g, a[2]) if a[0] == "challenge" and len(a) > 2 else 0
            rows.append((k, c, t, gain))
        return x, rows

    def logits(self, x, rows):
        xb = np.concatenate([[1.0], x])
        return np.array([self.Wk[k] @ xb + self.Wc[k, c] + self.Wt[t] + self.Wg[k] * max(-20.0, min(20.0, gain))
                         for k, c, t, gain in rows])

    def scores(self, g, p, actions, gains):
        x, rows = self.featurize(g, p, actions, gains)
        return self.logits(x, rows)

    def fit(self, data, epochs=6, lr=0.01, l2=1e-4, val=None, log=print, seed=0):
        """data: list of (dense, rows, target) where target is the index chosen (or a probability vector)."""
        D = np.asarray([d for d, _, _ in data], dtype=float)
        self.mean = D.mean(axis=0)
        self.std = D.std(axis=0) + 1e-6
        prep = [((np.asarray(d) - self.mean) / self.std, rows, tgt) for d, rows, tgt in data]
        params = ["Wk", "Wc", "Wt", "Wg"]
        m = {k: np.zeros_like(getattr(self, k)) for k in params}
        v = {k: np.zeros_like(getattr(self, k)) for k in params}
        rng = np.random.default_rng(seed)
        t = 0
        batch = 64
        for ep in range(epochs):
            order = rng.permutation(len(prep))
            for s in range(0, len(order), batch):
                grads = {k: l2 * getattr(self, k) for k in params}
                for i in order[s:s + batch]:
                    x, rows, tgt = prep[i]
                    z = self.logits(x, rows)
                    pr = np.exp(z - z.max())
                    pr /= pr.sum()
                    target = np.zeros(len(rows))
                    if isinstance(tgt, (int, np.integer)):
                        target[tgt] = 1.0
                    else:
                        target = np.asarray(tgt, dtype=float)
                    dz = (pr - target) / batch
                    xb = np.concatenate([[1.0], x])
                    for (k, c, tt, gain), d in zip(rows, dz):
                        grads["Wk"][k] += d * xb
                        grads["Wc"][k, c] += d
                        grads["Wt"][tt] += d
                        if self.use_gain:
                            grads["Wg"][k] += d * max(-20.0, min(20.0, gain))
                t += 1
                for k in params:
                    gk = grads[k]
                    m[k] = 0.9 * m[k] + 0.1 * gk
                    v[k] = 0.999 * v[k] + 0.001 * gk * gk
                    setattr(self, k, getattr(self, k) - lr * (m[k] / (1 - 0.9 ** t)) /
                            (np.sqrt(v[k] / (1 - 0.999 ** t)) + 1e-8))
            msg = f"  epoch {ep + 1}: train top-1 {self.top1(prep, standardised=True):.3f}"
            if val is not None:
                msg += f", held-out top-1 {self.top1(val):.3f}, top-3 {self.topk(val, 3):.3f}"
            log(msg)

    def _prep(self, data, standardised):
        if standardised:
            return data
        return [((np.asarray(d) - self.mean) / self.std, rows, tgt) for d, rows, tgt in data]

    def top1(self, data, standardised=False):
        return self.topk(data, 1, standardised)

    def topk(self, data, k, standardised=False):
        hit = 0
        n = 0
        for x, rows, tgt in self._prep(data, standardised):
            z = self.logits(x, rows)
            best = int(tgt) if isinstance(tgt, (int, np.integer)) else int(np.argmax(tgt))
            hit += best in np.argsort(-z)[:k]
            n += 1
        return hit / max(1, n)

    def to_json(self):
        return {"kind": "policy", "use_gain": self.use_gain, "vocab": self.vocab_ids, "mean": self.mean.tolist(), "std": self.std.tolist(),
                "Wk": self.Wk.tolist(), "Wc": self.Wc.tolist(), "Wt": self.Wt.tolist(), "Wg": self.Wg.tolist()}

    @classmethod
    def from_json(cls, d):
        net = cls.__new__(cls)
        net.vocab_ids = d["vocab"]
        net.vmap = _vocab_map(net.vocab_ids)
        net.nc = len(net.vocab_ids) + 1
        for k in ("mean", "std", "Wk", "Wc", "Wt", "Wg"):
            setattr(net, k, np.asarray(d[k], dtype=float))
        net.use_gain = d.get("use_gain", True)
        return net


_CACHE = {}


def load(path):
    net = _CACHE.get(path)
    if net is None:
        with open(path) as f:
            d = json.load(f)
        net = _CACHE[path] = (ValueNet if d["kind"] == "value" else PolicyNet).from_json(d)
    return net


def sigmoid(z):
    return 1 / (1 + math.exp(-max(-30.0, min(30.0, z))))

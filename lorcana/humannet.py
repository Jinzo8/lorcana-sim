"""Human move model v2: which legal move would a real player make here? (behaviour cloning, numpy only)

The first human policy net (lorcana/nets.PolicyNet, data/human_policy.json) is linear in four inputs: the move's
kind, its card, the challenged card and the one-step greedy score gain. It knows nothing about what the move costs,
what it leaves behind or whether a challenge kills anything, so it picks the human's move 53% of the time, only 4
points above the greedy pick. This model adds:

- per-move features (`move_features`): cost and ink left, whether it spends the whole turn's ink, whether it is the
  biggest castable card, card type, lore / strength / willpower, copies in hand, questing into a counter-attack,
  quest for the win, challenge outcomes (defender banished, attacker banished, defender's value), ink left
  unspent by passing, the gain's rank among the moves;
- a card vocabulary built from the training games (the old net's came from our own deck lists, so most cards in
  human games mapped to "unknown");
- a small hidden layer over [move features, position features, move kind], so "quest when ahead, challenge when
  behind"-style interactions can be learned.

Score of a move = linear terms (kind x position, kind x card, challenged card, move features) + MLP. Softmax over
the position's legal moves, trained by cross-entropy on the human's choice (tools/human_policy2.py).

    from lorcana.humannet import load_human
    net = load_human("lorcana/data/human_policy2.json")
    logits = net.scores(g, p, actions, gains)      # gains: one-step greedy score gains (or None for zeros)
"""
import json

import numpy as np

from . import encode as E

KINDS = E.KINDS
K = len(KINDS)

PHI = ["gain", "gain_gap", "gain_best", "gain_rank", "cost", "ink_after", "all_ink", "biggest", "lore", "strength",
       "will", "is_char", "is_action", "is_item", "is_location", "is_song", "copies", "quest_wins", "quest_exposed",
       "def_dies", "att_dies", "def_lore", "def_cost", "def_damaged", "pass_ink", "pass_moves", "singer_cost",
       "move_loc_lore", "my_lore", "opp_lore", "turn", "evasive", "bodyguard", "rush", "inkable", "ready_after",
       "can_follow"]
N_PHI = len(PHI)


def _cost(g, p, a):
    """Ink this move spends (0 for quests, challenges, singing, passing)."""
    k = a[0]
    try:
        if k == "play":
            d = g.cr(a[1]).d
            return g.char_cost(p, a[1], d.cost) if d.type == "character" else g.other_cost(p, a[1])
        if k == "shift":
            d = g.cr(a[1]).d
            return g.char_cost(p, a[1], d.shift if d.shift is not None else d.cost)
        if k == "move":
            return g.move_cost(a[1], a[2])
        if k == "boost":
            return g.cr(a[1]).d.boost or 0
    except Exception:
        return 0
    return 0


def _exposed(g, u):
    """Would this character be banished by a challenge next turn if it exerts now?"""
    from .ai import threatened
    c = g.cr(u)
    if c.exerted:
        return False
    c.exerted = True
    try:
        return bool(threatened(g, u))
    except Exception:
        return False
    finally:
        c.exerted = False


def move_features(g, p, actions, gains):
    """One list of N_PHI numbers per action."""
    from .abilities import challenge_damage
    no_gain = gains is None   # rules-only: the four gain features stay 0
    gains = [0.0] * len(actions) if gains is None else [max(-20.0, min(20.0, float(x))) for x in gains]
    gmax = max(gains) if gains else 0.0
    order = sorted(range(len(gains)), key=lambda i: -gains[i])
    rank = {i: r for r, i in enumerate(order)}
    n = max(1, len(actions) - 1)
    me, op = g.players[p], g.players[1 - p]
    ink = g.ink_available(p)
    costs = [_cost(g, p, a) for a in actions]
    castable = [costs[i] for i, a in enumerate(actions) if a[0] in ("play", "shift")]
    biggest = max(castable) if castable else -1
    cheapest = sorted(castable)
    hand_ids = [g.cr(u).def_id for u in me.hand]
    n_other = sum(1 for a in actions if a[0] != "end")
    out = []
    for i, a in enumerate(actions):
        f = [0.0] * N_PHI
        k = a[0]
        if not no_gain:
            f[0] = gains[i] / 5.0
            f[1] = max(-4.0, (gains[i] - gmax) / 5.0)
            f[2] = 1.0 if gains[i] >= gmax else 0.0
            f[3] = rank[i] / n
        f[28], f[29], f[30] = me.lore / 20.0, op.lore / 20.0, min(g.turn, 30) / 10.0
        cost = costs[i]
        after = ink - cost
        f[5] = after / 10.0
        u = a[1] if len(a) > 1 and isinstance(a[1], int) and a[1] in g.cards else None
        if u is not None:
            c = g.cr(u)
            d = c.d
            f[4] = d.cost / 10.0
            f[11], f[12], f[13], f[14] = (d.type == "character", d.type == "action", d.type == "item",
                                          d.type == "location")
            f[15] = 1.0 if d.song else 0.0
            f[16] = hand_ids.count(c.def_id) / 4.0 if c.zone == "hand" else 0.0
            f[34] = 1.0 if d.inkable else 0.0
            if d.type == "character":
                try:
                    if c.zone == "play":
                        f[8], f[9], f[10] = g.lore_value(u) / 3.0, g.strength(u) / 5.0, (g.willpower(u) - c.damage) / 5.0
                    else:
                        f[8], f[9], f[10] = d.lore / 3.0, d.strength / 5.0, d.willpower / 5.0
                    f[31] = 1.0 if (g.has_evasive(u) if c.zone == "play" else d.evasive) else 0.0
                except Exception:
                    pass
                f[32] = 1.0 if d.bodyguard else 0.0
                f[33] = 1.0 if d.rush else 0.0
        if k in ("play", "shift", "boost", "move"):
            f[6] = 1.0 if after == 0 and cost > 0 else 0.0
            f[7] = 1.0 if k in ("play", "shift") and cost == biggest else 0.0
            # could another card still be cast with what's left?
            rest = list(cheapest)
            if cost in rest:
                rest.remove(cost)
            f[36] = 1.0 if rest and rest[0] <= after else 0.0
        if k == "quest" and u is not None:
            try:
                lv = g.lore_value(u)
                f[17] = 1.0 if me.lore + lv >= 20 else 0.0
                f[18] = 1.0 if _exposed(g, u) else 0.0
            except Exception:
                pass
        elif k == "challenge" and u is not None and len(a) > 2 and a[2] in g.cards:
            t = a[2]
            tc = g.cr(t)
            try:
                f[19] = 1.0 if challenge_damage(g, u, challenging=True) >= g.willpower(t) - tc.damage else 0.0
                f[20] = 1.0 if challenge_damage(g, t) >= g.willpower(u) - g.cr(u).damage else 0.0
                f[21] = g.lore_value(t) / 3.0
            except Exception:
                pass
            f[22] = tc.d.cost / 10.0
            f[23] = 1.0 if tc.damage else 0.0
        elif k == "sing" and len(a) > 2:
            try:
                f[26] = sum(g.cr(s).d.cost for s in a[2]) / 10.0
            except Exception:
                pass
        elif k == "move" and len(a) > 2 and a[2] in g.cards:
            f[27] = (g.cr(a[2]).d.lore or 0) / 3.0
        elif k == "end":
            f[24] = ink / 10.0
            f[25] = n_other / 10.0
        f[35] = sum(1 for q in g.chars(p) if not g.cr(q).exerted and q != u) / 5.0 if k in ("quest", "challenge", "sing") \
            else sum(1 for q in g.chars(p) if not g.cr(q).exerted) / 5.0
        out.append([float(x) for x in f])
    return out


def raw_rows(g, p, actions, gains):
    """Model-independent row data for one position: (dense, [(kind, card id, target id, phi), ...])."""
    phis = move_features(g, p, actions, gains)
    rows = []
    for a, phi in zip(actions, phis):
        c = g.cr(a[1]).def_id if len(a) > 1 and isinstance(a[1], int) and a[1] in g.cards else None
        t = g.cr(a[2]).def_id if a[0] == "challenge" and len(a) > 2 and a[2] in g.cards else None
        rows.append((E.action_kind(a), c, t, phi))
    return list(E.dense(g, p)), rows


def rating_ctx(rating):
    """The two rating inputs: (rating - 1600) / 300 and 1, or 0 and 0 when the rating isn't known."""
    if not isinstance(rating, (int, float)):
        return [0.0, 0.0]
    return [(rating - 1600.0) / 300.0, 1.0]


class HumanNet:
    def __init__(self, vocab_ids, n_dense=E.N_DENSE, hidden=32, seed=0, no_gain=False, rating_input=False):
        # rating_input: two extra position inputs, the mover's rating and "rating known" (rating_ctx); at play time
        # the net imitates a player of self.rating (default 2000, a strong player)
        self.rating_input, self.rating = rating_input, 2000.0
        n_dense = n_dense + (2 if rating_input else 0)
        self.no_gain = no_gain   # True: trained without the greedy-gain features; scores() ignores gains
        self.vocab_ids = list(vocab_ids)
        self.vmap = {c: i + 1 for i, c in enumerate(self.vocab_ids)}
        nc = len(self.vocab_ids) + 1
        rng = np.random.default_rng(seed)
        self.n_dense, self.hidden = n_dense, hidden
        self.mean, self.std = np.zeros(n_dense), np.ones(n_dense)
        self.pmean, self.pstd = np.zeros(N_PHI), np.ones(N_PHI)
        nin = N_PHI + n_dense + K
        self.P = {
            "Wk": np.zeros((K, n_dense + 1)),
            "Wc": np.zeros((K, nc)),
            "Wt": np.zeros(nc),
            "Wp": np.zeros(N_PHI),
            "H": rng.normal(0, 1 / np.sqrt(nin), (nin, hidden)) if hidden else np.zeros((nin, 0)),
            "b": np.zeros(hidden),
            "v": np.zeros(hidden),
        }

    # ---- inputs
    def idx(self, cid):
        return self.vmap.get(cid, 0) if cid else 0

    def batch(self, items):
        """items: list of (dense, rows, target). Arrays for a batch, with move->position segment ids."""
        X = (np.asarray([d for d, _, _ in items], dtype=float) - self.mean) / self.std
        seg, kk, cc, tt, ph = [], [], [], [], []
        for j, (_, rows, _) in enumerate(items):
            for k, c, t, phi in rows:
                seg.append(j); kk.append(k); cc.append(self.idx(c)); tt.append(self.idx(t)); ph.append(phi)
        Phi = (np.asarray(ph, dtype=float) - self.pmean) / self.pstd
        return X, np.asarray(seg), np.asarray(kk), np.asarray(cc), np.asarray(tt), Phi

    def _forward(self, X, seg, kk, cc, tt, Phi):
        P = self.P
        Xs = X[seg]
        Xb = np.concatenate([np.ones((len(seg), 1)), Xs], axis=1)
        lin = (P["Wk"][kk] * Xb).sum(1) + P["Wc"][kk, cc] + P["Wt"][tt] + Phi @ P["Wp"]
        if self.hidden:
            onehot = np.zeros((len(seg), K))
            onehot[np.arange(len(seg)), kk] = 1.0
            Z = np.concatenate([Phi, Xs, onehot], axis=1)
            A = np.tanh(Z @ P["H"] + P["b"])
            return lin + A @ P["v"], (Xb, Z, A)
        return lin, (Xb, None, None)

    @staticmethod
    def _seg_softmax(z, seg, nseg):
        mx = np.full(nseg, -np.inf)
        np.maximum.at(mx, seg, z)
        e = np.exp(z - mx[seg])
        s = np.zeros(nseg)
        np.add.at(s, seg, e)
        return e / s[seg]

    def fit(self, data, epochs=10, lr=3e-3, l2=1e-5, batch=128, val=None, log=print, seed=0):
        D = np.asarray([d for d, _, _ in data], dtype=float)
        self.mean, self.std = D.mean(0), D.std(0) + 1e-6
        Ph = np.asarray([phi for _, rows, _ in data for *_, phi in rows], dtype=float)
        self.pmean, self.pstd = Ph.mean(0), Ph.std(0) + 1e-6
        P = self.P
        m = {k: np.zeros_like(v) for k, v in P.items()}
        s2 = {k: np.zeros_like(v) for k, v in P.items()}
        rng = np.random.default_rng(seed)
        t = 0
        best = (-1, None)
        for ep in range(epochs):
            order = rng.permutation(len(data))
            for st in range(0, len(order), batch):
                items = [data[i] for i in order[st:st + batch]]
                gr = self._grads(items, np.full(len(items), 1.0 / len(items)), l2)
                t += 1
                for k in P:
                    m[k] = 0.9 * m[k] + 0.1 * gr[k]
                    s2[k] = 0.999 * s2[k] + 0.001 * gr[k] ** 2
                    P[k] -= lr * (m[k] / (1 - 0.9 ** t)) / (np.sqrt(s2[k] / (1 - 0.999 ** t)) + 1e-8)
            msg = f"  epoch {ep + 1}: train top-1 {self.topk(data[:5000], 1):.3f}"
            if val is not None:
                v1 = self.topk(val, 1)
                msg += f", validation top-1 {v1:.3f}, top-3 {self.topk(val, 3):.3f}, nll {self.nll(val):.3f}"
                if v1 > best[0]:
                    best = (v1, {k: v.copy() for k, v in P.items()})
            log(msg)
        if best[1] is not None:
            self.P = best[1]

    def _grads(self, items, wts, l2=0.0, anchor=None, temp=1.0):
        """Gradient of sum_i wts[i] * (-log P(items[i] target)) + l2/2 * |P - anchor|^2 (anchor None = 0), with
        P = softmax(logits / temp). wts = 1/n: the cross-entropy fit; wts = advantage/n: a REINFORCE step
        (tools/rl_policy.py; descending this raises log P of moves with a positive advantage), with temp = the
        temperature the moves were sampled at."""
        P = self.P
        X, seg, kk, cc, tt, Phi = self.batch(items)
        nb = len(items)
        z, (Xb, Z, A) = self._forward(X, seg, kk, cc, tt, Phi)
        pr = self._seg_softmax(z / temp, seg, nb)
        tgt = np.zeros(len(seg))
        starts = np.searchsorted(seg, np.arange(nb))
        tgt[starts + np.asarray([it[2] for it in items])] = 1.0
        dz = (pr - tgt) * np.asarray(wts, dtype=float)[seg] / temp
        gr = {k: l2 * (v if anchor is None else v - anchor[k]) for k, v in P.items()}
        np.add.at(gr["Wk"], kk, dz[:, None] * Xb)
        np.add.at(gr["Wc"], (kk, cc), dz)
        np.add.at(gr["Wt"], tt, dz)
        gr["Wp"] += Phi.T @ dz
        if self.hidden:
            gr["v"] += A.T @ dz
            dA = dz[:, None] * P["v"][None, :] * (1 - A * A)
            gr["H"] += Z.T @ dA
            gr["b"] += dA.sum(0)
        return gr

    def _logits_all(self, data):
        out = []
        for st in range(0, len(data), 512):
            items = data[st:st + 512]
            X, seg, kk, cc, tt, Phi = self.batch(items)
            z, _ = self._forward(X, seg, kk, cc, tt, Phi)
            starts = list(np.searchsorted(seg, np.arange(len(items)))) + [len(seg)]
            out += [z[starts[j]:starts[j + 1]] for j in range(len(items))]
        return out

    def topk(self, data, k):
        zs = self._logits_all(data)
        return sum(int(t) in np.argsort(-z)[:k] for z, (_, _, t) in zip(zs, data)) / max(1, len(data))

    def nll(self, data):
        zs = self._logits_all(data)
        tot = 0.0
        for z, (_, _, t) in zip(zs, data):
            z = z - z.max()
            tot += np.log(np.exp(z).sum()) - z[t]
        return tot / max(1, len(data))

    # ---- play time
    def scores(self, g, p, actions, gains=None):
        dense, rows = raw_rows(g, p, actions, None if self.no_gain else gains)
        if self.rating_input:
            dense = dense + rating_ctx(self.rating)
        X, seg, kk, cc, tt, Phi = self.batch([(dense, rows, 0)])
        z, _ = self._forward(X, seg, kk, cc, tt, Phi)
        return z

    def to_json(self):
        return {"kind": "human2", "no_gain": self.no_gain, "rating_input": self.rating_input, "rating": self.rating,
                "vocab": self.vocab_ids, "hidden": self.hidden, "phi": PHI,
                "mean": self.mean.tolist(), "std": self.std.tolist(), "pmean": self.pmean.tolist(),
                "pstd": self.pstd.tolist(), "P": {k: v.tolist() for k, v in self.P.items()}}

    @classmethod
    def from_json(cls, d):
        net = cls.__new__(cls)
        net.vocab_ids = d["vocab"]
        net.vmap = {c: i + 1 for i, c in enumerate(net.vocab_ids)}
        net.hidden = d["hidden"]
        net.no_gain = d.get("no_gain", False)
        net.rating_input, net.rating = d.get("rating_input", False), d.get("rating", 2000.0)
        net.n_dense = len(d["mean"])
        for k in ("mean", "std", "pmean", "pstd"):
            setattr(net, k, np.asarray(d[k], dtype=float))
        net.P = {k: np.asarray(v, dtype=float) for k, v in d["P"].items()}
        if net.P["H"].ndim == 1:
            net.P["H"] = net.P["H"].reshape(-1, 0)
        return net


_CACHE = {}


def load_human(path):
    net = _CACHE.get(path)
    if net is None:
        with open(path) as f:
            net = _CACHE[path] = HumanNet.from_json(json.load(f))
    return net

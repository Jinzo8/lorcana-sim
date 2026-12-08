"""Policy network for ISMCTS (lorcana/ismcts.py): which of the legal moves a strong search would pick.

This is the AlphaGo/AlphaZero "policy network". ISMCTS uses its output as prior probabilities (PUCT), so
the search spends its iterations on the moves that look promising instead of trying every move equally.

Each legal action is scored by one small MLP from [position features (valuenet.features), action features];
a softmax over the legal actions gives the probabilities. Action features are rules-level facts only (type,
the card's cost and stats, the target's stats, whether a challenge banishes or loses the attacker) plus a
hashed one-hot of the acting card's id, so the net can learn card-specific habits from self-play.

Trained by tools/alphazero.py on the root visit counts of self-play searches (cross-entropy).
Inference is pure numpy: probs(g, p, actions) -> list of probabilities.
"""
import json
import math
import zlib

from .valuenet import features as state_features

TYPES = ["ink", "play", "shift", "sing", "quest", "challenge", "move", "boost", "end", "other"]
HASH = 64
N_ACT = len(TYPES) + 12 + 7 + 3 + HASH


def _card(g, u):
    try:
        return g.cr(u)
    except Exception:
        return None


def _bucket(def_id):
    return zlib.crc32(str(def_id).encode()) % HASH


def action_features(g, p, a):
    """Rules-level description of action a for player p (length N_ACT)."""
    t = a[0] if a[0] in TYPES else "other"
    v = [0.0] * N_ACT
    v[TYPES.index(t)] = 1.0
    o = len(TYPES)
    c = _card(g, a[1]) if len(a) > 1 and isinstance(a[1], int) else None
    if c is not None:
        d = c.d
        try:
            lore = g.lore_value(a[1]) if c.zone == "play" and d.type == "character" else d.lore
        except Exception:
            lore = d.lore
        v[o:o + 12] = [d.cost / 5.0, d.strength / 5.0, d.willpower / 5.0, lore / 2.0, float(d.type == "character"),
                       float(d.type == "action"), float(d.type == "item"), float(d.type == "location"),
                       float(d.inkable), c.damage / 3.0, float(d.evasive or d.bodyguard or d.ward), float(d.song)]
        v[o + 12 + 7 + 3 + _bucket(d.id)] = 1.0
    o += 12
    tg = a[2] if len(a) > 2 and isinstance(a[2], int) else None
    tc = _card(g, tg) if tg is not None else None
    if tc is not None:
        d = tc.d
        try:
            w = g.willpower(tg) - tc.damage
            s = g.strength(tg)
            lv = g.lore_value(tg) if d.type == "character" else 0
        except Exception:
            w, s, lv = d.willpower - tc.damage, d.strength, d.lore
        v[o:o + 7] = [d.cost / 5.0, s / 5.0, w / 5.0, lv / 2.0, float(tc.owner != p), float(tc.exerted),
                      float(d.type == "character")]
    o += 7
    if t == "challenge" and tc is not None:
        from .mcts import challenge_factor
        f = challenge_factor(g, a[1], a[2])
        v[o:o + 3] = [float(f >= 1.5), float(f in (1.5, 0.15)), 1.0]   # banishes, attacker dies, is a challenge
    elif t == "sing" and len(a) > 2 and isinstance(a[2], tuple):
        v[o + 2] = len(a[2]) / 2.0
    return v


class PolicyNet:
    """MLP over [standardised state features, action features] -> one logit per action."""

    def __init__(self, path):
        import numpy as np
        self.np = np
        m = json.load(open(path))
        self.mean = np.array(m["mean"]); self.std = np.array(m["std"])
        self.layers = [(np.array(W), np.array(b)) for W, b in m["layers"]]
        self.meta = {k: v for k, v in m.items() if k not in ("mean", "std", "layers")}

    def logits(self, X):
        np = self.np
        h = np.asarray(X, float)
        n = len(self.mean)
        h = np.concatenate([(h[:, :n] - self.mean) / self.std, h[:, n:]], axis=1)
        for W, b in self.layers[:-1]:
            h = np.tanh(h @ W + b)
        W, b = self.layers[-1]
        return (h @ W + b)[:, 0]

    def probs(self, g, p, actions):
        s = state_features(g, p)
        X = [s + action_features(g, p, a) for a in actions]
        z = self.logits(X)
        z = z - z.max()
        e = [math.exp(x) for x in z]
        t = sum(e)
        return [x / t for x in e]


_NETS = {}


def get(path):
    net = _NETS.get(path)
    if net is None:
        net = _NETS[path] = PolicyNet(path)
    return net

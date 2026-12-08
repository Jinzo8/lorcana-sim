"""Value network for Megatron (lorcana/mcts.py): a small neural net that predicts who wins from a position.

This is the AlphaGo "value network" idea, kept small enough to run on a CPU inside every playout:
Megatron's playouts stop after a few turns, and instead of judging the unfinished game only by a lore
formula, it can ask this net for the chance that each player goes on to win.

Like the rest of Megatron it is built only on the rules engine: it doesn't import ai.py. The inputs are
public board facts (lore, characters and their stats, ink, hand and deck sizes) plus the player's own hand.
The opponent's hand is only counted, never looked at, because Megatron can't see it (in a search the
opponent's hand is a re-dealt guess anyway).

Training: tools/value_data.py logs positions from many games (label: did this player go on to win),
tools/value_train.py fits the net (numpy only) and writes lorcana/value_net.json.
Inference is pure numpy: value(g, p) returns p's win chance in [0, 1].
"""
import json
import math
import os

WIN_LORE = 20
NET_PATH = os.path.join(os.path.dirname(__file__), "value_net.json")

SIDE = ["lore", "lore_over12", "chars", "ready_chars", "board_lore", "ready_lore", "strength", "max_strength",
        "will", "damaged", "evasive_lore", "bodyguards", "wards", "items", "locations", "board_cost",
        "hand", "ink", "deck_low", "discard", "clock", "hand_playable", "hand_chars", "hand_cost"]
NAMES = [f"me_{k}" for k in SIDE] + [f"op_{k}" for k in SIDE] + ["to_move", "turn", "went_first", "clock_gap"]
_HIDDEN = SIDE.index("hand_playable")   # the opponent's hand contents are hidden: these slots stay 0


def _side(g, q, show_hand):
    pl = g.players[q]
    cr = g.cr
    chars = 0; ready = 0; blore = 0; rlore = 0; stren = 0; mx = 0; will = 0; dmg = 0; ev = 0; bg = 0; wd = 0
    items = 0; locs = 0; bcost = 0
    for u in pl.play:
        c = cr(u)
        d = c.d
        bcost += d.cost
        t = d.type
        if t == "character":
            chars += 1
            try:
                lv = g.lore_value(u); s = g.strength(u); w = g.willpower(u)
                e = g.has_evasive(u); b = g.has_bodyguard(u); wa = g.has_ward(u)
            except Exception:
                lv, s, w, e, b, wa = d.lore, d.strength, d.willpower, d.evasive, d.bodyguard, d.ward
            blore += lv
            stren += s
            mx = max(mx, s)
            will += max(0, w - c.damage)
            if c.damage:
                dmg += 1
            if not c.exerted:
                ready += 1
                rlore += lv
            if e:
                ev += lv
            if b:
                bg += 1
            if wa:
                wd += 1
        elif t == "item":
            items += 1
        elif t == "location":
            locs += 1
    ink = len(pl.inkwell)
    need = max(0, WIN_LORE - pl.lore)
    clock = min(10.0, need / (blore + 0.5)) if need else 0.0
    hp = hc = hcost = 0
    if show_hand:
        for u in pl.hand:
            d = cr(u).d
            if d.cost <= ink + 1:
                hp += 1
            if d.type == "character":
                hc += 1
            hcost += d.cost
    return [pl.lore, max(0, pl.lore - 12), chars, ready, blore, rlore, stren, mx, will, dmg, ev, bg, wd, items,
            locs, bcost, len(pl.hand), ink, max(0, 8 - len(pl.deck)), len(pl.discard), clock, hp, hc, hcost / 4.0]


def features(g, p):
    """Inputs for player p: p's side, the opponent's side, then who moves next, the turn and the race-clock gap."""
    o = 1 - p
    a, b = _side(g, p, True), _side(g, o, False)
    gap = max(-5.0, min(5.0, b[20] - a[20]))
    return a + b + [1.0 if g.active == p else -1.0, min(g.turn, 30) / 10.0, 1.0 if g.first == p else -1.0, gap]


class ValueNet:
    """MLP: standardised inputs -> tanh hidden layers -> sigmoid win chance."""

    def __init__(self, path=NET_PATH):
        import numpy as np
        self.np = np
        m = json.load(open(path))
        self.mean = np.array(m["mean"]); self.std = np.array(m["std"])
        self.layers = [(np.array(W), np.array(b)) for W, b in m["layers"]]
        self.meta = {k: v for k, v in m.items() if k not in ("mean", "std", "layers")}

    def logit_batch(self, X):
        np = self.np
        h = (np.asarray(X, float) - self.mean) / self.std
        for W, b in self.layers[:-1]:
            h = np.tanh(h @ W + b)
        W, b = self.layers[-1]
        return (h @ W + b)[..., 0]

    def __call__(self, g, p):
        """p's chance to win from g, in [0, 1]."""
        if g.ended:
            return 0.5 if g.winner is None else (1.0 if g.winner == p else 0.0)
        z = float(self.logit_batch([features(g, p)])[0])
        return 1.0 / (1.0 + math.exp(-max(-30.0, min(30.0, z))))


_NETS = {}


def get(path=None):
    """The net at path (default lorcana/value_net.json), loaded once per process."""
    path = path or NET_PATH
    if not os.path.isabs(path) and not os.path.exists(path):
        path = os.path.join(os.path.dirname(__file__), path)
    net = _NETS.get(path)
    if net is None:
        net = _NETS[path] = ValueNet(path)
    return net

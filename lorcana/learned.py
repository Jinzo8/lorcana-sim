"""Learned position scoring: a logistic win-probability model over board features.

features(g, p) describes the position from player p's side. The model is fitted by train_eval.py on
positions logged from many games (label: did p go on to win). evaluate_learned returns the logit, so
higher is better for p, in the same role as ai.evaluate.
"""
import json
import os

from .engine import WIN_LORE

WEIGHTS_PATH = os.path.join(os.path.dirname(__file__), "learned_weights.json")
_MODEL = None


def _side(g, p, cache=None):
    """p's half of the features, as a list in FEATURES order.
    cache: per-position numbers ai.evaluate already computed ({"lv": {uid: lore}, "wp": {uid: willpower},
    "atk": {player: attackers}}); same values, computed once."""
    from .ai import _attackers, threatened   # late import (ai imports this module)
    pl = g.players[p]
    chars = g.chars(p)
    lore_board = 0; strength = 0; will = 0; ready = 0; at_risk = 0; evasive = 0; guard = 0; big = 0
    atk = None   # opposing challengers, computed once on the first exerted character
    cr = g.cr
    lvs = cache["lv"] if cache else {}
    wps = cache["wp"] if cache else {}
    for u in chars:
        c = cr(u)
        lv = lvs.get(u)
        if lv is None:
            lv = g.lore_value(u)
        lore_board += lv
        strength += g.strength(u)
        wp = wps.get(u)
        if wp is None:
            wp = g.willpower(u)
        will += max(0, wp - c.damage)
        if not c.exerted:
            ready += 1
        else:
            if atk is None:
                o = g.opp(p)
                atk = cache["atk"].get(o) if cache else None
                if atk is None:
                    atk = _attackers(g, o)
                    if cache:
                        cache["atk"][o] = atk
            if threatened(g, u, wp - c.damage, atk, old=True):
                at_risk += lv + 0.25 * c.d.cost
        if g.has_evasive(u):
            evasive += lv
        if g.has_bodyguard(u):
            guard += 1
        if c.d.cost >= 5:
            big += 1
    need = max(0, WIN_LORE - pl.lore)
    clock = min(10.0, need / (lore_board + 0.6)) if need else 0.0
    n_ink = len(pl.inkwell)
    return [pl.lore, max(0, pl.lore - 14), lore_board, len(chars), strength, will, ready, at_risk, evasive,
            guard, big, len(pl.hand), min(n_ink, 7), max(0, n_ink - 7), clock, max(0, 5 - len(pl.deck))]


FEATURES = ["lore", "near_win", "board_lore", "chars", "strength", "will", "ready", "at_risk", "evasive_lore",
            "bodyguards", "big", "hand", "ink", "ink_over7", "clock", "deck_low"]
_CLOCK = FEATURES.index("clock")


def features(g, p, cache=None):
    """Me-minus-opponent differences, plus who acts next and a race-clock gap term."""
    a, b = _side(g, p, cache), _side(g, g.opp(p), cache)
    f = [x - y for x, y in zip(a, b)]
    me_to_move = 1.0 if g.active == p else -1.0
    gap = max(-4.0, min(4.0, b[_CLOCK] - a[_CLOCK]))
    f += [me_to_move, gap, me_to_move * gap]
    return f


NAMES = [f"d_{k}" for k in FEATURES] + ["to_move", "clock_gap", "to_move_x_gap"]


_MODELS = {}


def load(path=WEIGHTS_PATH):
    global _MODEL
    with open(path) as fh:
        m = json.load(fh)
    model = (m["bias"], m["w"], m.get("mean"), m.get("std"))
    if path == WEIGHTS_PATH:
        _MODEL = model
    _MODELS[path] = model
    return model


def win_logit(g, p, path=None, cache=None):
    """Learned win-chance logit for p. path: another weights file (e.g. a refit), cached after first use."""
    if path:
        model = _MODELS.get(path)
        if model is None:
            # a bare file name is looked up next to this module (lorcana/)
            model = _MODELS[path] = load(path if os.path.isabs(path) or os.path.exists(path)
                                         else os.path.join(os.path.dirname(__file__), path))
    else:
        model = _MODEL or load()
    bias, w, mean, std = model
    f = features(g, p, cache)
    if mean:
        f = [(x - m) / s for x, m, s in zip(f, mean, std)]
    return bias + sum(a * b for a, b in zip(w, f))


def evaluate_learned(g, p, scale=10.0):
    if g.ended:
        return 1e6 if g.winner == p else 0 if g.winner is None else -1e6
    return scale * win_logit(g, p)

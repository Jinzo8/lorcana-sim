"""Quest or stay home, the way people decide it (2026-12-09). A small logistic model, fit by tools/quest_home.py on
S14 replays: for each character that could quest at the start of its owner's turn, did the player quest with it?
Data in lorcana/data/quest_home.json. Used as a nudge on quest moves by Optimus (`quest_home`) and Megatron
(`quest_home`); shared data, no AI code.

Features (one character, at the start of its owner's turn, from both boards):
lore, strength, willpower left, exposed (an opposing character could banish it next turn), how many could,
Evasive, Bodyguard, could banish an exerted opposing character by challenging now, our lore, their lore,
lore we still need, own turn, ready characters we have, opposing characters.
"""
import json
import math
import os
from functools import lru_cache

PATH = os.path.join(os.path.dirname(__file__), "data", "quest_home.json")
NAMES = ["lore", "strength", "will_left", "exposed", "n_threats", "evasive", "bodyguard", "can_kill",
         "my_lore", "opp_lore", "need", "own_turn", "my_ready", "opp_chars"]


def features(me_char, my_ready, opp_chars, my_lore, opp_lore, own_turn):
    """me_char / opp_chars: dicts with lore, strength, willpower, damage, evasive, bodyguard, exerted (opposing),
    alert (opposing). Returns the feature list in NAMES order."""
    left = me_char["willpower"] - me_char["damage"]
    threats = [o for o in opp_chars if o["strength"] >= left
               and (not me_char["evasive"] or o.get("evasive") or o.get("alert"))]
    kill = any(o.get("exerted") and me_char["strength"] >= o["willpower"] - o["damage"]
               and (not o.get("evasive") or me_char.get("evasive") or me_char.get("alert")) for o in opp_chars)
    return [me_char["lore"], me_char["strength"], left, 1.0 if threats else 0.0, min(len(threats), 4),
            1.0 if me_char["evasive"] else 0.0, 1.0 if me_char["bodyguard"] else 0.0, 1.0 if kill else 0.0,
            my_lore, opp_lore, max(0, 20 - my_lore), min(own_turn, 12), min(my_ready, 6), min(len(opp_chars), 6)]


@lru_cache(maxsize=1)
def _model():
    with open(PATH) as f:
        return json.load(f)


def p_quest(x):
    m = _model()
    z = m["b"] + sum(w * (v - mu) / sd for w, v, mu, sd in zip(m["w"], x, m["mean"], m["std"]))
    return 1.0 / (1.0 + math.exp(-max(-30.0, min(30.0, z))))


def _char(g, u, opp=False):
    d = g.c(u).d
    out = {"lore": g.lore_value(u) if not opp else d.lore, "strength": g.strength(u), "willpower": g.willpower(u),
           "damage": g.c(u).damage, "evasive": g.has_evasive(u), "bodyguard": g.has_bodyguard(u)}
    if opp:
        out["exerted"] = g.c(u).exerted
        out["alert"] = g.has_alert(u)
    return out


def quest_p_sim(g, p, u):
    """P(people quest with character u now), from a sim position (our turn)."""
    o = g.opp(p)
    opp = [_char(g, v, True) for v in g.chars(o)]
    ready = [v for v in g.chars(p) if not g.c(v).exerted and g.c(v).entered_turn < g.turn]
    own_turn = g.players[p].turns_taken
    x = features(_char(g, u), len(ready), opp, g.players[p].lore, g.players[o].lore, own_turn)
    return p_quest(x)


def nudge(p, w, unit, cap):
    """The quest move's nudge: w x unit x (log P(quest) - log P(people's usual choice)), at most cap x unit below 0."""
    p = min(0.99, max(0.01, p))
    return max(w * unit * (math.log(p) - math.log(max(p, 1 - p))), -cap * unit)

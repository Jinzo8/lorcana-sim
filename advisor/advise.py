"""Ask the sim's AI what to do in a live position.

advise(state) -> {"best": {...}, "ranking": [...], "plan": [...], "mulligan": [...], ...}
Uses LookaheadPolicy (see lorcana/ai.py) with more samples than in batch sims, since we
only need one decision and accuracy matters more than speed.
"""
import time

from lorcana.ai import LookaheadPolicy, GreedyPolicy
from lorcana.engine import GameOver

from .state import build_game

DEFAULT_AI = {"top_k": 6, "samples": 8, "all_challenges": True, "feat": "all", "w": {"learned": 1}}
# (the AI never peeks: it infers the opponent's hidden cards from what it has seen; mull="model" is the default)


def describe(g, a):
    n = g.name
    k = a[0]
    if k == "ink":
        return f"Ink {n(a[1])}"
    if k == "play":
        return f"Play {n(a[1])} ({g.c(a[1]).d.cost} ink)"
    if k == "shift":
        return f"Shift {n(a[1])} onto {n(a[2])}"
    if k == "sing":
        return f"Sing {n(a[1])} with {', '.join(n(s) for s in a[2])}"
    if k == "quest":
        return f"Quest with {n(a[1])} (+{g.lore_value(a[1])} lore)"
    if k == "challenge":
        return f"Challenge {n(a[2])} with {n(a[1])}"
    if k == "boost":
        return f"Boost {n(a[1])}"
    if k == "ability":
        return f"Use {n(a[1])}: {a[2].replace('_', ' ').upper()}"
    if k == "end":
        return "End turn"
    return str(a)


def _act_json(g, a, refs):
    out = {"kind": a[0], "text": describe(g, a)}
    cards = [x for x in a[1:] if isinstance(x, int)]
    if a[0] == "sing":
        cards = [a[1]] + list(a[2])
    out["cards"] = [{"id": g.c(u).def_id, "name": g.name(u), "ref": refs.get(u)} for u in cards]
    return out


def rank_actions(pol, g, p, actions):
    """Same search as LookaheadPolicy._choose_action, but returns every candidate's score."""
    cands = [a for a in actions if a[0] != "end"]
    scored = sorted(((pol.score_action(g, p, a), i, a) for i, a in enumerate(cands)), reverse=True)
    top = [a for _, _, a in scored[:pol.top_k]]
    if pol.all_challenges:
        top += [a for _, _, a in scored[pol.top_k:] if a[0] == "challenge"]
    if ("end",) in actions:
        top.append(("end",))
    seeds = [pol.rng.random() for _ in range(pol.samples)]
    res = []
    for a in top:
        vals = [pol.rollout(g, p, a, s) for s in seeds]
        res.append((sum(vals) / len(vals), a))
    res.sort(key=lambda t: -t[0])
    return res


def advise(state, ai=None, plan_steps=12, seed=1):
    t0 = time.time()
    cfg = dict(DEFAULT_AI, **(ai or {}))
    pol = LookaheadPolicy(seed, **cfg)
    from lorcana.decks import DECKS
    od = state.get("opp_deck")
    if isinstance(od, str) and od in DECKS:   # you told it the opponent's deck (e.g. Bo3 game 2): use it
        pol.deck_prior = {od: 1.0}
    other = GreedyPolicy(seed + 1)
    me = state.get("me", 0)
    pols = [pol, other] if me == 0 else [other, pol]
    g, refs, unknown = build_game(state, pols, seed=seed)
    out = {"unknown_cards": sorted(unknown)}

    if state.get("phase") == "mulligan":
        hand = list(g.players[me].hand)
        back = pol.mulligan(g, me, hand) or []
        out["mulligan"] = [{"id": g.c(u).def_id, "name": g.name(u), "ref": refs.get(u)} for u in back]
        out["best"] = {"kind": "mulligan",
                       "text": ("Keep all 7" if not back else
                                "Put back: " + ", ".join(g.name(u) for u in back))}
        out["ms"] = int((time.time() - t0) * 1000)
        return out

    if g.active != me:
        out["best"] = {"kind": "wait", "text": "Opponent's turn"}
        return out

    actions = g.legal_actions()
    inks = [a for a in actions if a[0] == "ink"]
    ranking = []
    if inks:
        # the AI inks first with a curve heuristic; show its pick, then rank the rest
        pick = pol.choose_ink(g, me, inks, actions)
        if pick[0] == "ink":
            ranking.append({"score": None, **_act_json(g, pick, refs), "note": "ink first"})
        rest = [a for a in actions if a[0] != "ink"]
        for sc, a in rank_actions(pol, g, me, rest):
            ranking.append({"score": round(sc, 1), **_act_json(g, a, refs)})
    else:
        for sc, a in rank_actions(pol, g, me, actions):
            ranking.append({"score": round(sc, 1), **_act_json(g, a, refs)})
    out["ranking"] = ranking
    out["best"] = ranking[0] if ranking else {"kind": "end", "text": "End turn"}

    # suggested rest of turn: keep asking the look-ahead AI on a copy of the game
    plan = []
    h = g.clone()
    h.policies = pols
    h.logging = True
    try:
        for _ in range(plan_steps):
            acts = h.legal_actions()
            a = pol.choose_action(h, me, acts)
            plan.append(describe(h, a))
            if a[0] == "end":
                break
            n0 = len(h.log_lines)
            h.do(a)
            extra = [l.split(": ", 1)[-1] for l in h.log_lines[n0 + 1:]]
            if extra:
                plan[-1] += "  [" + "; ".join(extra) + "]"
    except GameOver:
        plan.append("(wins the game)")
    out["plan"] = plan
    out["lore_after_plan"] = [h.players[0].lore, h.players[1].lore]
    out["ms"] = int((time.time() - t0) * 1000)
    return out

"""P14: a multi-turn combo planner (Optimus, opt-in: LookaheadPolicy(planner=True) or tcg=True).

Chess engines and the look-ahead AI judge a move by the position a turn or two later, so a combo that needs
pieces collected over several turns (Circle of Life -> Prince Phillip, Malicious, Mean, and Scary -> Phillip or
To Wither a Flower) only shows up once it is nearly there. The planner tracks, for each combo the deck holds,
the chance of having every piece and the ink for it within `HORIZON` turns:

    P(assemble) = P(enough ink by then) * prod over missing pieces of P(draw at least one copy in the draws left)

using the exact counts left in our own deck (we know our list, not its order: hypergeometric). Two uses:
- keep_bonus(g, p, u): inking card u loses it; the drop in P(assemble) * value is added to its keep value.
- plan_bonus(g, p, a): an action that spends a set-up piece when the finisher can't follow soon, or that draws
  cards toward a combo, changes P(assemble); the change * value is added to the action's look-ahead score.
"""
from math import comb

HORIZON = 3   # turns ahead (draws) the planner looks

# set-up pieces, the finisher, the ink the finisher line needs, and what assembling it is worth (score units)
COMBOS = [
    {"name": "circle-phillip", "setup": ["9-26"], "finisher": "9-73", "finisher_zones": ("hand", "discard"), "ink": 8, "value": 6.0},
    {"name": "malicious-phillip", "setup": ["10-97"], "finisher": "9-73", "finisher_zones": ("hand",), "ink": 9, "value": 5.0},
    {"name": "malicious-wither", "setup": ["10-97"], "finisher": "13-101", "finisher_zones": ("hand",), "ink": 7, "value": 3.0},
]


def _p_draw_one(copies_left, deck_size, draws):
    """P(at least one of copies_left in the next draws cards of a deck of deck_size)."""
    if copies_left <= 0 or draws <= 0 or deck_size <= 0:
        return 0.0
    draws = min(draws, deck_size)
    return 1.0 - comb(deck_size - copies_left, draws) / comb(deck_size, draws)


def _ids(g, zone):
    return [g.c(u).def_id for u in zone]


def p_assemble(g, p, combo, hand=None, extra_draws=0, horizon=HORIZON):
    """Chance p has the combo's pieces and ink within `horizon` turns."""
    pl = g.players[p]
    hand = _ids(g, pl.hand) if hand is None else hand
    deck = _ids(g, pl.deck)
    n = len(deck)
    draws = horizon + extra_draws
    pieces = list(combo["setup"]) + [combo["finisher"]]
    have_zone = {"hand": hand, "discard": _ids(g, pl.discard), "play": _ids(g, pl.play)}
    p_all = 1.0
    for c in pieces:
        zones = combo["finisher_zones"] if c == combo["finisher"] else ("hand",)
        if any(c in have_zone[z] for z in zones):
            continue
        p_all *= _p_draw_one(deck.count(c), n, draws)
    ink_by_then = len(pl.inkwell) + horizon
    if ink_by_then < combo["ink"]:
        p_all *= 0.0
    return p_all


def _in_deck(g, p, combo):
    pl = g.players[p]
    ids = set(_ids(g, pl.deck + pl.hand + pl.discard + pl.play))
    return combo["finisher"] in ids and any(s in ids for s in combo["setup"])


def keep_bonus(g, p, u):
    """How much worse our combo chances get if card u leaves the hand (inked), in score units."""
    did = g.c(u).def_id
    hand = _ids(g, g.players[p].hand)
    out = 0.0
    for combo in COMBOS:
        if did not in combo["setup"] and did != combo["finisher"]:
            continue
        if not _in_deck(g, p, combo):
            continue
        before = p_assemble(g, p, combo, hand)
        rest = list(hand)
        rest.remove(did)
        # ink grows by one either way; the planner only charges for the lost piece
        after = p_assemble(g, p, combo, rest)
        out += combo["value"] * max(0.0, before - after)
    return out


def plan_bonus(g, p, a):
    """Change in combo value from action a (score units): spending a set-up piece while the finisher can't
    follow within a turn costs; drawing cards toward a missing piece gains."""
    if a[0] not in ("play", "sing", "shift"):
        return 0.0
    did = g.c(a[1]).def_id
    hand = _ids(g, g.players[p].hand)
    out = 0.0
    from .strategy import is_draw
    for combo in COMBOS:
        if not _in_deck(g, p, combo):
            continue
        if did in combo["setup"]:
            ready_now = p_assemble(g, p, combo, hand, horizon=1)
            if ready_now >= 0.99:
                continue   # the finisher follows: this is the combo, the look-ahead scores it
            before = p_assemble(g, p, combo, hand)
            rest = list(hand)
            rest.remove(did)
            after = p_assemble(g, p, combo, rest)
            out -= combo["value"] * max(0.0, before - after)
        elif is_draw(did):
            before = p_assemble(g, p, combo, hand)
            after = p_assemble(g, p, combo, hand, extra_draws=1)
            out += combo["value"] * max(0.0, after - before)
    return out
"""Whole-turn planning for Optimus (LookaheadPolicy option `beam`).

The normal look-ahead picks the first action of a turn by rollouts and then finishes the turn greedily, so
a turn whose value only shows after two or three actions (pop a shield then kill, play a cheap character to
enable a shift, sing then quest) is found only by luck. The planner searches whole-turn plans instead:

1. Beam search over our own actions this turn, on one re-dealt copy of the game (so draws inside the turn
   never peek at the real deck order). Each step expands the best `beam_k` actions of every plan in the beam
   (ranked by the one-step greedy score), scores the resulting position with `evaluate` (mid-turn view: our
   exerted characters face the opponent's reply), merges plans that reach the same position by a different
   order, and keeps the best `beam` plans. Ending the turn is always a candidate, so every depth yields
   finished plans. Depth is capped at `beam_depth` actions; a plan that hits the cap is finished greedily.
2. The best finished plan for each distinct first action (up to `beam_plans` of them) is then judged like
   any look-ahead candidate: on `samples` re-dealt games, play the plan, end the turn, let the opponent
   reply, and score the position (same seeds for every plan). The first action of the best plan is played.
3. Plan reuse: if the next decision this turn is reached in the position the plan expected, the plan's next
   action is played without searching again. Anything unexpected (a draw, a trigger, a choice that went
   differently) makes the planner search afresh.

Options (LookaheadPolicy): beam (width, 0 = off), beam_k (actions expanded per plan, 5), beam_depth (6),
beam_plans (first actions judged by rollouts, 4).
"""
import random

from .engine import GameOver


def signature(g, p):
    """What a plan cares about in a position: boards, hand, ink, lore. Plans that reach the same signature by
    a different order of actions are the same plan for the rest of the turn."""
    def side(q):
        pl = g.players[q]
        board = tuple(sorted((u, g.cr(u).exerted, g.cr(u).damage) for u in pl.play))
        return (board, tuple(sorted(pl.hand)), len(pl.inkwell), g.ink_available(q), pl.lore, len(pl.discard))
    return (side(p), side(1 - p), g.active, g.ended)


class _Plan:
    __slots__ = ("acts", "h", "score", "done")

    def __init__(self, acts, h, score, done):
        self.acts, self.h, self.score, self.done = acts, h, score, done


def _step(policy, h, p, a):
    """A copy of h after action a (simulating policies), or the copy with the game over."""
    k = h.clone()
    k.policies = h.policies
    try:
        k.do(a)
    except GameOver:
        pass
    return k


def beam_plans(policy, g, p, rng):
    """Finished plans (lists of actions, each ending with ("end",) unless the game ended), best first."""
    from .ai import GreedyPolicy, determinize, evaluate
    from .sanity import prune
    root = g.clone()
    root.rng = random.Random(rng.random())
    determinize(root, p, rng, infer_deck="peek_deck" not in policy.feat, prior=policy.deck_prior)
    sim = GreedyPolicy(rng.random(), policy.w, tuple(policy.feat))
    sim.simulating = True
    root.policies = [sim, sim]
    beam = [_Plan([], root, evaluate(root, p), False)]
    finished = []
    for depth in range(policy.beam_depth):
        seen = {}
        for plan in beam:
            h = plan.h
            acts = [a for a in h.legal_actions() if a[0] != "ink"]
            if len(acts) > 1:
                acts = prune(h, p, acts, challenges=False)
            # the turn can always end here: that finishes this plan
            finished.append(_Plan(plan.acts + [("end",)], h, evaluate(h, p), True))
            moves = [a for a in acts if a[0] != "end"]
            if not moves:
                continue
            ranked = sorted(moves, key=lambda a: -sim.score_action(h, p, a))[:policy.beam_k]
            for a in ranked:
                k = _step(sim, h, p, a)
                sc = evaluate(k, p)
                child = _Plan(plan.acts + [a], k, sc, k.ended)
                if k.ended:
                    finished.append(child)
                    continue
                key = signature(k, p)
                if key not in seen or seen[key].score < sc:
                    seen[key] = child
        beam = sorted(seen.values(), key=lambda x: -x.score)[:policy.beam]
        if not beam:
            break
    for plan in beam:   # depth cap reached: these plans end with a greedy finish in the rollouts
        finished.append(_Plan(plan.acts, plan.h, plan.score, False))
    finished.sort(key=lambda x: -x.score)
    return finished


def rollout_plan(policy, g, p, plan, seed):
    """Like LookaheadPolicy.rollout, but our turn follows `plan` (then greedy if the plan runs out or an
    action is no longer legal on this re-dealt copy)."""
    from .ai import GreedyPolicy, determinize, determinize_model, evaluate, win_prob
    rng = random.Random(seed)
    h = g.clone()
    h.rng = random.Random(rng.random())
    if policy.opp_model:
        determinize_model(h, p, rng)
    else:
        determinize(h, p, rng, read_hand="read_hand" in policy.feat, infer_deck="peek_deck" not in policy.feat,
                    prior=policy.deck_prior)
    greedy = GreedyPolicy(rng.random(), policy.w, tuple(policy.feat))
    greedy.simulating = True
    h.policies = [greedy, greedy]
    prev = policy.simulating
    policy.simulating = True
    try:
        ended_by_plan = False
        for a in plan:
            if a[0] == "end":
                ended_by_plan = True
                break
            if a not in h.legal_actions():
                break
            h.do(a)
        if not ended_by_plan:
            while True:
                nxt = greedy.choose_action(h, p, h.legal_actions())
                if nxt[0] == "end":
                    break
                h.do(nxt)
        h.end_turn()
        h.take_turn()
        for _ in range(policy.extra_turns + policy._horizon):
            h.take_turn()
    except GameOver:
        pass
    finally:
        policy.simulating = prev
    v = evaluate(h, p, mover=h.active if policy.turn_aware else None)
    return win_prob(v, policy.winprob) if policy.winprob else v


def choose(policy, g, p, actions, n_s, seeds):
    """The first action of the best whole-turn plan."""
    sig = signature(g, p)
    cache = policy._plan
    if cache and cache["key"] == (g.turn, p) and cache["steps"]:
        want, a = cache["steps"][0]
        if want == sig and a in actions:
            cache["steps"].pop(0)
            policy.plan_stats["reused"] += 1
            return a
    policy._plan = None
    policy.plan_stats["searched"] += 1
    rng = random.Random(seeds[0] * 1e9 + 17)
    plans = beam_plans(policy, g, p, rng)
    by_first, order = {}, []
    for pl in plans:
        first = pl.acts[0] if pl.acts else ("end",)
        if first not in actions:
            continue
        if first not in by_first:
            by_first[first] = pl
            order.append(first)
    cands = order[:policy.beam_plans]
    if ("end",) in actions and ("end",) not in cands:
        by_first.setdefault(("end",), _Plan([("end",)], g, 0.0, True))
        cands.append(("end",))
    if not cands:
        return ("end",) if ("end",) in actions else actions[0]
    if len(cands) == 1:
        best = cands[0]
    else:
        vals = {}
        for a in cands:
            plan = by_first[a].acts
            vals[a] = sum(rollout_plan(policy, g, p, plan, seeds[s]) for s in range(n_s)) / n_s
        best = max(cands, key=lambda a: vals[a])
    acts = by_first[best].acts
    if best[0] != "end" and len(acts) > 1:
        sigs = _expected(policy, acts, g, p)
        # step i: if the game shows sigs[i] after acts[i], play acts[i + 1] without searching again
        steps = [(sigs[i], acts[i + 1]) for i in range(len(sigs)) if i + 1 < len(acts)]
        if steps:
            policy._plan = {"key": (g.turn, p), "steps": steps}
    return best


def _expected(policy, acts, g, p):
    """Signatures the real game should show after each action of the plan. Stops at the first action that
    draws a card (the plan was made on a re-dealt deck, so what follows a draw must be searched again)."""
    from .ai import GreedyPolicy
    h = g.clone()
    h.rng = random.Random(0)
    sim = GreedyPolicy(0, policy.w, tuple(policy.feat))
    sim.simulating = True
    h.policies = [sim, sim]
    sigs = []
    prev = policy.simulating
    policy.simulating = True
    try:
        for a in acts:
            if a[0] == "end" or a not in h.legal_actions():
                break
            deck = len(h.players[p].deck)
            h.do(a)
            if len(h.players[p].deck) != deck or h.ended:
                break
            sigs.append(signature(h, p))
    except GameOver:
        pass
    finally:
        policy.simulating = prev
    return sigs

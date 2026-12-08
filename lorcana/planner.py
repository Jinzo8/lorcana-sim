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

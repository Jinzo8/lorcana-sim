"""Hard rules shared by both AIs (Optimus and Megatron). They run before any search and override it.

1. Lethal: if questing with every character that can quest this turn reaches 20 lore, quest. Checked on a copy
   of the game, so quest triggers, lore changes and "can't quest" effects are all accounted for.
2. Lethal defense: if the opponent can quest to 20 on their next turn and we can't win this turn, find the
   sequence of challenges that leaves them furthest below 20 (searched on copies of the game, so Bodyguard,
   Evasive, Resist, Ward-style restrictions, combined attacks on one defender and challenge triggers all count),
   and play its first challenge.

Both rules use only the rules engine (no card text, no weights), so Megatron's "rules only" design is kept.
Found in the 2026-12-08 logic review (results/mvo-logic/REPORT.md): both AIs challenged instead of questing for
the win 13 times in 72 games, and Megatron lost 2 games it could have saved with one challenge.
"""
from .engine import WIN_LORE, GameOver


class _Quiet:
    """Stand-in policy for trial copies: takes the first option, declines 'may' effects, never acts."""
    def choose(self, g, p, kind, options, info):
        if info.get("may"):
            return None
        return options[0] if options else None

    def choose_action(self, g, p, actions):
        return ("end",)

    def mulligan(self, g, p, hand):
        return []


_QUIET = _Quiet()


def _copy(g):
    h = g.clone()
    h.policies = [_QUIET, _QUIET]
    return h


def _lore(g, u):
    try:
        return g.lore_value(u)
    except Exception:
        return 0


def _quests(g, actions):
    return sorted((a for a in actions if a[0] == "quest"), key=lambda a: -_lore(g, a[1]))


def lethal_quest(g, p, actions):
    """The quest to make now if questing with everything wins this turn, else None."""
    qs = _quests(g, actions)
    if not qs:
        return None
    if g.players[p].lore + sum(max(0, _lore(g, a[1])) for a in qs) + 2 * len(qs) < WIN_LORE:
        return None   # quick filter, with slack for quest triggers that add lore
    h = _copy(g)
    try:
        for _ in range(40):
            nxt = _quests(h, h.legal_actions())
            if not nxt:
                break
            h.do(nxt[0])
            h.state_check()
    except GameOver:
        pass
    if h.ended and h.winner == p:
        return qs[0]
    # the plain order failed (e.g. a quest trigger changes lore): try each first quest, then greedy
    for first in qs[1:]:
        h = _copy(g)
        try:
            h.do(first)
            h.state_check()
            for _ in range(40):
                nxt = _quests(h, h.legal_actions())
                if not nxt:
                    break
                h.do(nxt[0])
                h.state_check()
        except GameOver:
            pass
        if h.ended and h.winner == p:
            return first
    return None


def opp_threat(g, p):
    """Lore the opponent of p can reach on their next turn with what is already in play: their lore, plus the
    lore of every character they have in play (all ready and dry by then), plus their locations' start-of-turn lore."""
    o = g.opp(p)
    n = g.players[o].lore
    for u in g.players[o].play:
        c = g.cr(u)
        if c.d.type in ("character", "location"):
            n += max(0, _lore(g, u))
    return n


def sim_threat(g, p):
    """Lore the opponent of p reaches if, on their next turn, they quest with everything they have in play, played
    out on a copy of the game: our end of turn, their start of turn (locations, start-of-turn triggers), every
    quest with its triggers, and their end-of-turn triggers (e.g. Elinor - Renowned Diplomat's +1 lore). Cards
    they would play are not counted, as in opp_threat. A win for them counts as WIN_LORE."""
    o = g.opp(p)
    h = _copy(g)
    try:
        if h.active == p:
            h.end_turn()
        h.begin_turn()
        for _ in range(40):
            nxt = _quests(h, h.legal_actions())
            if not nxt:
                break
            h.do(nxt[0])
            h.state_check()
        h.end_turn()
    except GameOver:
        pass
    if h.ended:
        return WIN_LORE if h.winner == o else -1
    return h.players[o].lore


def threat(g, p, slack=4):
    """opp_threat, made exact by sim_threat when it is close to WIN_LORE (the sum misses end-of-turn and quest
    triggers that gain lore, and counts characters that can't quest)."""
    n = opp_threat(g, p)
    if n < WIN_LORE - slack:
        return n
    return sim_threat(g, p)


def lethal_defense(g, p, actions, budget=2000, exact=True):
    """First challenge of the plan that keeps the opponent below 20 next turn, or None when no challenge plan
    is needed (they can't reach 20, or we win first) or none works. Among working plans it prefers the one
    that leaves the opponent lowest, then the one that keeps the most of our own lore in play."""
    if not any(a[0] == "challenge" for a in actions):
        return None
    tf = threat if exact else opp_threat
    if tf(g, p) < WIN_LORE:
        return None
    o = g.opp(p)
    nodes = [0]
    best = [None, None]   # (score, first action)
    seen = {}

    def key(h):
        return (tuple(sorted((u, h.cr(u).damage, h.cr(u).exerted) for u in h.players[o].play)),
                tuple(sorted((u, h.cr(u).exerted) for u in h.players[p].play)))

    def dfs(h, first):
        nodes[0] += 1
        threat = tf(h, p) if not h.ended else (WIN_LORE if h.winner == o else -1)
        mine = sum(max(0, _lore(h, u)) for u in h.chars(p) if not h.cr(u).exerted) if not h.ended else 0
        sc = (-threat, mine)
        if first is not None and (best[0] is None or sc > best[0]):
            best[0], best[1] = sc, first
        if nodes[0] >= budget or h.ended:
            return
        k = key(h)
        if seen.get(k, -1) >= 0:
            return
        seen[k] = 0
        for a in h.legal_actions():
            if a[0] != "challenge":
                continue
            t = a[2]
            # only challenges that can change the threat: the defender quests for lore, or is a location,
            # or is a Bodyguard standing in front of one that does
            if _lore(h, t) <= 0 and h.cr(t).d.type != "location" and not h.has_bodyguard(t):
                continue
            x = _copy(h)
            try:
                x.do(a)
                x.state_check()
            except GameOver:
                pass
            dfs(x, first if first is not None else a)
            if nodes[0] >= budget:
                return

    dfs(_copy(g), None)
    if best[1] is None or -best[0][0] >= WIN_LORE:
        return None
    return best[1]


def hard_rule(g, p, actions, defense=True):
    """Lethal first, then lethal defense. Returns an action or None."""
    a = lethal_quest(g, p, actions)
    if a is not None:
        return a
    if defense:
        return lethal_defense(g, p, actions)
    return None

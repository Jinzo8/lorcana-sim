"""Hard rules shared by both AIs (Optimus and Megatron). They run before any search and override it.

1. Lethal: if questing with every character that can quest this turn reaches 20 lore, quest. Checked on a copy
   of the game, so quest triggers, lore changes and "can't quest" effects are all accounted for.
2. Lethal defense: if the opponent can quest to 20 on their next turn and we can't win this turn, find the
   cheapest sequence of challenges and removal (action cards and songs) that keeps them below 20 (searched on
   copies of the game, so Bodyguard, Evasive, Resist, Ward-style restrictions, combined attacks on one defender
   and challenge triggers all count), and play its first move. Cheapest = keeps the most of our questing lore
   and cards in hand; 2026-12-09 audit: the first version only challenged and preferred overkill.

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
    lore of every character they have in play (all ready and dry by then), plus their locations' start-of-turn lore.
    Characters that won't quest then are left out (2026-12-09 audit): Reckless ones, ones under a "can't quest"
    effect that lasts through their next turn, and exerted ones that can't ready."""
    o = g.opp(p)
    n = g.players[o].lore
    for u in g.players[o].play:
        c = g.cr(u)
        if c.d.type == "location":
            n += max(0, _lore(g, u))
        elif c.d.type == "character":
            if c.mods and any(m[2] != o and (m[0] == "cant_quest" or (m[0] == "cant_ready" and c.exerted))
                              for m in c.mods):
                continue
            try:
                if g.has_reckless(u):
                    continue
            except Exception:
                pass
            n += max(0, _lore(g, u))
    return n


class _Trial:
    """Stand-in policy for lethal-defense trials that cast removal: rules-level target defaults (harmful effects go
    to opposing characters, the one with the most lore first; helpful ones to our own), 'may' effects taken.
    No card text, so Megatron's "rules only" design is kept."""
    HOSTILE = {"damage", "debuff", "debuff_strength", "banish", "bounce", "banish_target"}

    def choose(self, g, p, kind, options, info):
        opts = [x for x in options if x is not None]
        if not opts:
            return None
        if all(x is True or x is False for x in opts):
            return True if True in opts else opts[0]
        if kind in self.HOSTILE:
            try:
                theirs = [x for x in opts if g.cr(x).owner != p]
                if theirs:
                    return max(theirs, key=lambda x: _lore(g, x))
            except Exception:
                pass
        from .mcts import default_options
        pref = default_options(g, p, kind, opts)
        return pref[0] if pref else opts[0]

    def choose_action(self, g, p, actions):
        return ("end",)

    def mulligan(self, g, p, hand):
        return []


_TRIAL = _Trial()


def _trial_copy(g):
    h = g.clone()
    h.policies = [_TRIAL, _TRIAL]
    return h


def _removal(h, a):
    """An action that might lower the opponent's threat without a challenge: playing or singing an action card
    (removal songs and spells). Rules only: the trial keeps it only if the threat actually drops."""
    if a[0] not in ("play", "sing"):
        return False
    try:
        return h.cr(a[1]).d.type == "action"
    except Exception:
        return False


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
    """First move of the cheapest plan that keeps the opponent below 20 next turn, or None when no plan is needed
    (they can't reach 20, or we win first) or none works. A plan is a sequence of challenges and removal
    (action cards and songs that lower the threat). Among plans that work it keeps the most of our own questing
    lore in play and the most cards in hand, then leaves the opponent lowest: like a player, it answers lethal
    with as little as it needs rather than trading away everything for overkill."""
    if not any(a[0] == "challenge" or _removal(g, a) for a in actions):
        return None
    tf = threat if exact else opp_threat
    if tf(g, p) < WIN_LORE:
        return None
    o = g.opp(p)
    allowed = list(actions)
    nodes = [0]
    best = [None, None]   # (score, first action)
    seen = {}

    def key(h):
        return (tuple(sorted((u, h.cr(u).damage, h.cr(u).exerted) for u in h.players[o].play)),
                tuple(sorted((u, h.cr(u).exerted) for u in h.players[p].play)),
                len(h.players[p].hand), h.ink_available(p))

    def dfs(h, first):
        nodes[0] += 1
        threat = tf(h, p) if not h.ended else (WIN_LORE if h.winner == o else -1)
        mine = sum(max(0, _lore(h, u)) for u in h.chars(p) if not h.cr(u).exerted) if not h.ended else 0
        sc = (threat < WIN_LORE, mine, len(h.players[p].hand), -threat)
        if first is not None and threat < WIN_LORE and (best[0] is None or sc > best[0]):
            best[0], best[1] = sc, first
        if nodes[0] >= budget or h.ended or threat < WIN_LORE:
            return   # a working plan needs nothing more: extra moves only cost us
        k = key(h)
        if seen.get(k, -1) >= 0:
            return
        seen[k] = 0
        # the plan's first move must be one the caller allows: it hands us its list after pruning moves that do
        # nothing (sanity.wasted_challenge etc.); searching every legal move here brought those back (2026-12-09:
        # a 0-strength Pluto challenged Lilo & Stitch, Resist 1, dealt 0 and died). Later moves stay free.
        moves = h.legal_actions() if first is not None else [a for a in h.legal_actions() if a in allowed]
        for a in moves:
            if a[0] == "challenge":
                t = a[2]
                # only challenges that can change the threat: the defender quests for lore, or is a location,
                # or is a Bodyguard standing in front of one that does
                if _lore(h, t) <= 0 and h.cr(t).d.type != "location" and not h.has_bodyguard(t):
                    continue
            elif not _removal(h, a):
                continue
            x = _trial_copy(h)
            try:
                x.do(a)
                x.state_check()
            except GameOver:
                pass
            except Exception:
                continue
            if a[0] != "challenge" and not x.ended and opp_threat(x, p) >= threat:
                continue   # the spell didn't lower the threat: not part of a defense
            dfs(x, first if first is not None else a)
            if nodes[0] >= budget:
                return

    dfs(_trial_copy(g), None)
    return best[1]


def hard_rule(g, p, actions, defense=True):
    """Lethal first, then lethal defense. Returns an action or None."""
    a = lethal_quest(g, p, actions)
    if a is not None:
        return a
    if defense:
        return lethal_defense(g, p, actions)
    return None

"""Start-of-turn principles assessment (docs/fundamentals.md), used by the look-ahead AI with principles > 0.

Hayden's rule (2026-12-09): the bot considers ALL the fundamentals at the beginning of every turn. assess() runs at
the first decision of each of our turns and answers the six questions a strong player asks before moving:

  1 initiative  Who sets the terms? Board power (lore, strength, willpower left) and ink, ours against theirs.
  2 clocks      Turns until each player reaches 20 at the current lore rate (rate, not totals).
  3 threats     Each character's size = lore per turn x turns it will keep questing (the game's horizon),
                plus what it is as a card. Cheap high-lore questers rank as the biggest threats.
  4 exchanges   Every challenge is a trade of cards, lore per turn and tempo; judged in exchange().
  5 quest right Which of our characters could quest and survive the opponent's next turn.
  6 flip turn   When we are the defender (their clock is faster), is there a window this turn where questing
                is safe (nothing of theirs can banish our questers)? If so, this is the turn to flip to scoring.

The answers set the turn's posture ("race", "defend" or "flip"), and bonus() turns them into a nudge for each
candidate move, in lore units (1 lore = 3 evaluation points = one "close call" of the search). The policy also adds
the best principled challenge and quest to the moves its look-ahead considers, because ZACH's search looks at only
two candidates and the human move model decides near-ties: a term in the position score alone hardly ever changed
his move (STARSCREEN, docs/fundamentals.md).

General rules only: no card names, no matchup tables.
"""
from .engine import GameOver, WIN_LORE
from .abilities import challenge_damage


class _Quiet:
    """Stand-in policies for one-action clones: take no optional effects, pick the first option."""
    def choose(self, g, p, kind, options, info):
        return None if info.get("may") else (options[0] if options else None)

    def choose_action(self, g, p, actions):
        return ("end",)


def _after(g, a):
    h = g.clone()
    h.policies = [_Quiet(), _Quiet()]
    try:
        h.do(a)
    except GameOver:
        return None
    return h


def clock(g, q, future=0.6):
    """Principle 2: whole turns until q reaches 20 at its board's current lore rate (+ a little from future plays)."""
    need = WIN_LORE - g.players[q].lore
    if need <= 0:
        return 0
    rate = sum(g.lore_value(u) for u in g.chars(q)) + future
    return -(-need // rate)


def _kills(g, a, u):
    """Could character a banish u in one challenge (u exerted, a dry)?"""
    ac, c = g.cr(a), g.cr(u)
    if ac.d.cant_challenge:
        return False
    if g.has_evasive(u) and not (g.has_evasive(a) or ac.d.alert):
        return False
    return challenge_damage(g, a) + ac.d.challenger - c.d.resist >= g.willpower(u) - c.damage


def can_banish(g, u, by):
    """Could one of player `by`'s characters banish u in a single challenge (once u is exerted and theirs are dry)?"""
    return any(_kills(g, a, u) for a in g.chars(by))


def power(g, q):
    """Principle 1: what q's board does next turn: lore, strength, willpower left, plus ink."""
    s = 0.0
    for u in g.chars(q):
        c = g.cr(u)
        s += 2.0 * g.lore_value(u) + challenge_damage(g, u) + max(0, g.willpower(u) - c.damage)
    return s + 0.5 * len(g.players[q].inkwell)


class Assessment:
    def __init__(self, g, p):
        o = 1 - p
        self.p, self.turn = p, g.turn
        self.t_me, self.t_op = clock(g, p), clock(g, o)
        self.rate_me = sum(g.lore_value(u) for u in g.chars(p))
        self.rate_op = sum(g.lore_value(u) for u in g.chars(o))
        # turns the game has left: how long a character can keep questing (at least 1, at most 5)
        self.H = max(1.0, min(5.0, float(min(self.t_me, self.t_op))))
        pm, po = power(g, p), power(g, o)
        self.init_score = (pm - po) / max(1.0, pm + po)
        self.initiative = "me" if self.init_score > 0.15 else "them" if self.init_score < -0.15 else "even"
        self.threats = sorted(((self.value(g, u), u) for u in g.chars(o)), reverse=True)
        # questers of ours that the opponent's board can't banish next turn (principle 5)
        questers = [u for u in g.chars(p) if g.lore_value(u)]
        self.safe = {u: not can_banish(g, u, o) for u in questers}
        # their characters that could banish at least one of our questers next turn (one challenge each)
        self.killers = sum(1 for a in g.chars(o) if any(_kills(g, a, u) for u in questers))
        # principle 6: we are the defender while their clock is faster; the flip window is a turn where every
        # quester of ours survives their reply (their board exerted, wiped or outclassed)
        if self.t_me <= self.t_op:
            self.posture = "race"
        elif questers and all(self.safe.values()):
            self.posture = "flip"
        else:
            self.posture = "defend"

    def value(self, g, u):
        """Principle 3: lore per turn x turns it stays alive, plus what it is worth as a card and an attacker."""
        d = g.cr(u).d
        return g.lore_value(u) * self.H + 0.5 + 0.1 * d.cost + 0.15 * challenge_damage(g, u)

    def summary(self, g):
        top = ", ".join(f"{g.name(u)} {v:.1f}" for v, u in self.threats[:2]) or "none"
        n_safe = sum(self.safe.values())
        return (f"  [principles] clocks me {self.t_me:.0f} / them {self.t_op:.0f} (rate {self.rate_me} vs {self.rate_op}), "
                f"initiative {self.initiative} ({self.init_score:+.2f}), posture {self.posture}, "
                f"safe questers {n_safe}/{len(self.safe)}, top threats: {top}")


def exchange(g, p, a, A):
    """Principle 4 (with 3): what a challenge costs each side, in lore. Their loss minus ours, tempo included."""
    att, dfn = a[1], a[2]
    if g.cr(dfn).d.type != "character":
        return 0.0
    d0 = g.cr(dfn).damage
    left0 = max(1, g.willpower(dfn) - d0)
    v_d, v_a = A.value(g, dfn), A.value(g, att)
    h = _after(g, a)
    if h is None:
        return 0.0
    d_dead = h.cr(dfn).zone != "play"
    a_dead = h.cr(att).zone != "play"
    theirs = v_d if d_dead else 0.5 * v_d * min(1.0, (h.cr(dfn).damage - d0) / left0)
    ours = v_a if a_dead else 0.0
    # tempo: the attacker gives up this turn's quest
    ours += 0.5 * g.lore_value(att)
    return theirs - ours


def bonus(g, p, a, A, actions=None):
    """The principles' nudge for move a, in lore units."""
    k = a[0]
    o = 1 - p
    if k == "challenge":
        x = exchange(g, p, a, A)
        if A.posture == "defend":
            x *= 1.3          # the defender's job is slowing their clock
        elif A.posture == "flip":
            x *= 0.7          # this turn is for scoring
        return max(-6.0, min(6.0, x))
    if k == "quest":
        u = a[1]
        lv = g.lore_value(u)
        if not lv:
            return 0.0
        me = g.players[p]
        if me.lore + lv >= WIN_LORE or me.lore + sum(g.lore_value(x) for x in g.chars(p)) >= WIN_LORE:
            return 0.0        # lethal now or next turn: the lore is worth any character
        h = _after(g, a)
        if h is None:
            return 0.0
        from .ai import threatened
        if h.cr(u).zone == "play" and threatened(h, u):
            # principle 5: questing spends the character's future for this lore. Only the defender pays it: when our
            # clock is no slower (race) the lore is worth the character, and in the flip window nothing is at risk.
            # Each attacker of theirs can banish only one quester a turn, so a wide board spreads the risk.
            if A.posture != "defend":
                return 0.0
            loss = A.value(g, u) - lv
            share = min(1.0, A.killers / max(1, len(A.safe)))
            return -max(0.0, loss) * share
        f = {"race": 0.5, "flip": 1.0, "defend": 0.5}[A.posture]
        return f * lv         # safe lore: take it, and in the flip window take all of it
    if k in ("play", "shift"):
        d = g.cr(a[1]).d
        if d.type == "character":
            # principle 1: developing the board is how you take the initiative
            return 0.5 * (1.5 if A.initiative == "them" else 1.0)
        return 0.0
    if k == "end" and actions is not None:
        if any(x[0] in ("play", "shift") and g.cr(x[1]).d.type == "character" for x in actions):
            return -0.5 * (1.5 if A.initiative == "them" else 1.0)   # passing with a castable character wastes tempo
    return 0.0

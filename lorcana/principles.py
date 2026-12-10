"""Start-of-turn principles assessment (docs/fundamentals.md), used by the look-ahead AI with principles > 0.
Version 1 (below) is the six principles; version 2 (pv=2, the end of this file) adds the rest of the doc.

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


# ---------------------------------------------------------------------------------------------------------------
# Version 2 (2026-12-10): every principle of the full fundamentals doc (docs/fundamentals.md), not only 1-6.
# KRISTON and KRISTON-LITE use it (kw pv=2); pv=1 keeps the six-principle bot above for comparisons.
#
#   7  on time       early turns: developing counts more and passing with a castable card costs more
#   8  who wins?     even clocks make a challenge worth more than when racing; the racer's safe quests count more
#   9  reserve       late, don't empty the hand onto a board their next turn can reach entirely
#   10 paid off      the risk of a quest is the character's future lore and threat, not its cost (value2)
#   11 board threat  a character is worth the opposing questers it can banish (value2); a play that covers new
#                    questers of theirs gets a bonus
#   12 turn order    don't quest with a character that has a good challenge to make; a draw before questing
#   13 answers       an action, song or ability is worth the threat it removes (theirs minus ours)
#   14/17 payoffs    against a short clock (theirs <= 3 turns) a play now counts more (urgent)
#   15 waiting       the defender's charge for a risky quest shrinks when nothing in hand can change the board
#   16 resources     passing with any castable card (not only characters) costs something
#   Ink 1/2, Mulligan 3: ink_choice() and mulligan_v2(), called by the policies.
# ---------------------------------------------------------------------------------------------------------------

def own_turn(g, p):
    """p's own turn number (1 = p's first turn)."""
    return (g.turn + 1) // 2 if g.first == p else g.turn // 2


def board_rate(g, q):
    return sum(g.lore_value(u) for u in g.chars(q))


def covers(g, u):
    """Principle 11: how many of the other side's questers u could banish in one challenge."""
    o = 1 - g.cr(u).owner
    return sum(1 for v in g.chars(o) if g.lore_value(v) and _kills(g, u, v))


class _Aim(_Quiet):
    """_Quiet, but a card choice aims at the opponent's biggest quester (how a player points removal)."""
    def choose(self, g, p, kind, options, info):
        if info.get("may"):
            return None
        if not options:
            return None
        if kind == "choose_mode":
            return options[0]
        best, key = options[0], None
        for o in options:
            if isinstance(o, bool) or not isinstance(o, int) or o not in g.cards:
                return options[0]
            k = (100 if g.cr(o).owner != p else 0) + 10 * g.lore_value(o)
            if key is None or k > key:
                best, key = o, k
        return best


def _after_aimed(g, a):
    h = g.clone()
    h.policies = [_Aim(), _Aim()]
    try:
        h.do(a)
    except GameOver:
        return None
    return h


class Assessment2(Assessment):
    def __init__(self, g, p):
        super().__init__(g, p)
        o = 1 - p
        me = g.players[p]
        self.own = own_turn(g, p)
        self.lead = me.lore - g.players[o].lore
        self.n_hand = len(me.hand)
        # principle 11: their questers our board can banish now
        self.covered = sum(1 for v in g.chars(o) if g.lore_value(v) and can_banish(g, v, p))
        # principle 9: their best turn reaches our whole board
        mine = g.chars(p)
        self.exposed = bool(mine) and all(can_banish(g, u, o) for u in mine)
        # principle 17: their clock is short
        self.urgent = self.t_op <= 3
        # principle 15: is something coming that changes the board? A card castable next turn that is an action
        # (removal, a song) or a character strong enough to banish one of their killers
        questers = [u for u in mine if g.lore_value(u)]
        ks = [a for a in g.chars(o) if any(_kills(g, a, u) for u in questers)]
        self.coming = False
        if ks:
            minwp = min(g.willpower(a) - g.cr(a).damage for a in ks)
            nxt = len(me.inkwell) + 1
            for u in me.hand:
                d = g.cr(u).d
                if d.cost <= nxt and (d.type == "action" or (d.type == "character" and d.strength >= minwp)):
                    self.coming = True
                    break

    def value(self, g, u):
        """Principles 3, 10 and 11: future lore x turns alive, its card, its attack and the questers it covers. Cost
        is left out (10: a character that has paid for itself is cheap to risk)."""
        return g.lore_value(u) * self.H + 0.5 + 0.15 * challenge_damage(g, u) + 0.3 * covers(g, u)

    def summary(self, g):
        return (super().summary(g) + f", own turn {self.own}, lead {self.lead:+d}, covered {self.covered}, "
                f"exposed {int(self.exposed)}, urgent {int(self.urgent)}, coming {int(self.coming)}")


def make_assessment(g, p, pv=1):
    return Assessment2(g, p) if pv >= 2 else Assessment(g, p)


def bonuses(g, p, actions, A, pv=1):
    """Every action's principles bonus, in lore units (version pv)."""
    if pv < 2:
        return [bonus(g, p, a, A, actions) for a in actions]
    o = 1 - p
    me = g.players[p]
    lean = 1.5 if A.initiative == "them" else 1.0
    early = 1.3 if A.own <= 5 else 1.0
    urgent = 1.3 if A.urgent else 1.0
    ex = {}
    best_ch = {}
    for i, a in enumerate(actions):
        if a[0] == "challenge":
            x = exchange(g, p, a, A)
            ex[i] = x
            best_ch[a[1]] = max(best_ch.get(a[1], -99.0), x)
    has_quest = any(a[0] == "quest" for a in actions)
    out = []
    for i, a in enumerate(actions):
        k = a[0]
        b = 0.0
        if k == "challenge":
            x = ex[i]
            if A.posture == "defend":
                x *= 1.3
            elif A.posture == "flip":
                x *= 0.7
            elif A.t_me == A.t_op:
                x *= 1.15     # principle 8: an even race is where changing it pays most after being behind
            b = max(-6.0, min(6.0, x))
        elif k == "quest":
            b = _quest2(g, p, a, A, best_ch)
        elif k in ("play", "shift") and g.cr(a[1]).d.type == "character":
            b = 0.5 * lean * early * urgent
            h = _after(g, a)
            if h is not None:
                cov = sum(1 for v in h.chars(o) if h.lore_value(v) and can_banish(h, v, p))
                b += 0.3 * max(0, cov - A.covered)
                if A.own >= 5 and A.n_hand == 1 and A.exposed and h.cr(a[1]).zone == "play" and can_banish(h, a[1], o):
                    b -= 0.4      # principle 9: the last card onto a board their next turn reaches entirely
        elif k in ("play", "sing", "ability", "gen_ability"):
            b = _effect2(g, p, a, A, has_quest)
        elif k == "end":
            if any(x[0] in ("play", "shift") and g.cr(x[1]).d.type == "character" for x in actions):
                b = -0.5 * lean * early
            elif any(x[0] == "play" for x in actions):
                b = -0.25 * early   # principle 16: ink not spent is gone
        out.append(b)
    return out


def _quest2(g, p, a, A, best_ch):
    u = a[1]
    lv = g.lore_value(u)
    if not lv:
        return 0.0
    me = g.players[p]
    if me.lore + lv >= WIN_LORE or me.lore + board_rate(g, p) >= WIN_LORE:
        return 0.0
    if A.posture != "flip" and best_ch.get(u, -99.0) > 0.5:
        return -0.5       # principle 12: settle the fight before committing this body to lore
    h = _after(g, a)
    if h is None:
        return 0.0
    from .ai import threatened
    if h.cr(u).zone == "play" and threatened(h, u):
        if A.posture != "defend":
            return 0.0
        loss = A.value(g, u) - lv
        share = min(1.0, A.killers / max(1, len(A.safe)))
        wait = 1.0 if A.coming else 0.4     # principle 15: waiting pays only if something is coming
        return -max(0.0, loss) * share * wait
    f = 0.75 if A.posture == "race" else 1.0 if A.posture == "flip" else 0.5
    return f * lv


def _effect2(g, p, a, A, has_quest):
    """Principles 8, 12 and 13: an action, song or ability is worth the threat it removes, theirs minus ours, more
    when we are the side that has to change the race; drawing before questing is worth a little."""
    o = 1 - p
    h = _after_aimed(g, a)
    if h is None:
        return 0.0
    gone_them = sum(A.value(g, v) for v in g.chars(o) if h.cr(v).zone != "play")
    gone_us = sum(A.value(g, v) for v in g.chars(p) if h.cr(v).zone != "play")
    x = gone_them * (1.3 if A.posture == "defend" else 1.0) - gone_us
    base = len(g.players[p].hand) - (1 if a[0] in ("play", "sing") else 0)
    if has_quest and len(h.players[p].hand) > base:
        x += 0.3
    return max(-6.0, min(6.0, x))


def ink_choice(g, p, inks, actions):
    """Ink 1 and 2. Returns ("force", inks) to ink even past the usual stop, ("skip", None) to keep the card, or
    ("ink", inks) with the inks narrowed to the cards we'll need least."""
    hand = g.players[p].hand
    own = own_turn(g, p)
    rest = [a for a in actions if a[0] != "ink"]
    if 4 <= own <= 6 and len(hand) == 1 and rest:
        return "skip", None        # Ink 1: the last card is the only possible next threat
    cheap = sum(1 for u in hand if g.cr(u).d.cost <= 2)
    if cheap >= 3:
        keep = [a for a in inks if g.cr(a[1]).d.cost < 5]
        if keep:
            inks = keep            # Ink 2: with early plays to spare, ink a spare cheap card, not the top end
    lead = g.players[p].lore - g.players[1 - p].lore
    if own >= 7 and lead <= -3 and len(hand) >= 3:
        return "force", inks       # Ink 1: behind, ink buys the bigger turn that changes the race
    return "ink", inks


def mulligan_v2(g, p, hand, back):
    """Mulligan 3 on top of the bot's own choice: a hand that meets the inkable floor (4 kept) keeps one uninkable
    power card. Mulligan 1-2 (judge by turns 1-3, don't throw back a working hand) are left to the bot's own
    duels.ink-like choice: overriding it (a working hand sends back only 5+ cards) cost Princess 3.6 points vs CODY,
    capping it at 2-3 cards 0.7 (results/kriston-v2/SUMMARY.md; Rust switch LORCANA_MULL_V)."""
    D = lambda u: g.cr(u).d
    back = list(back)
    unink = [u for u in hand if not D(u).inkable]
    if unink and all(u in back for u in unink):
        kept_ink = sum(1 for u in hand if u not in back and D(u).inkable)
        if kept_ink >= 4:
            keep = min(unink, key=lambda u: D(u).cost)
            back = [u for u in back if u != keep]
    return back

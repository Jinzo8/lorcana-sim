"""Combat judgement added on top of Optimus's look-ahead (2026-12-08, from the series challenge study).

These are soft bonuses added to the look-ahead's scores, never bans: the search still picks a risky quest or
a trade when its played-out future is better by more than the bonus. Built-in exceptions: no quest-risk charge
when the quest puts us on lethal next turn; any kill of a quester that would win the opponent the game counts double.

adjust(g, p, a, w) returns a bonus (in evaluate() points) for action a, from three ideas:
- quest safety (w["q_risk"]): questing exerts a character; if an opposing character can banish it next
  turn, charge the lore it would have quested for over the next few turns (minus nothing: the lore
  gained now is already in the evaluation).  Series logs: questers were challenged off the next turn
  21-28% of the time.
- damage as progress (w["chip"]): a challenge that leaves the defender alive but damaged earns part of
  the defender's value, in proportion to the damage dealt. Series logs: 70% of such defenders were
  banished within 3 turns.
- clean kills over trades (w["clean"]): a challenge that banishes the defender and keeps the attacker
  gets a bonus; a trade gets the defender's value minus the attacker's. Series logs: more clean kills
  won 69% of games, more trades 48%.
"""
from .engine import GameOver


def _value(g, u):
    c = g.cr(u)
    return 2.0 * g.lore_value(u) + 0.25 * c.d.cost + 0.1 * c.d.strength


class _Quiet:
    def choose(self, g, p, kind, options, info):
        return None if info.get("may") else (options[0] if options else None)

    def choose_action(self, g, p, actions):
        return ("end",)


def quest_risk(h, p, u, w):
    """The quest-risk charge for quester u in position h (our turn, after the quest). With w["q_end"] the look-ahead
    calls this at the end of our turn in each rollout instead of right after the quest, so plays later in the turn
    that disarm the attacker (Mickey Mouse - Expedition Leader's -2 strength, a removal spell, a challenge) count."""
    from .ai import threatened
    me = h.players[p]
    if me.lore + sum(h.lore_value(x) for x in h.chars(p)) >= 20:
        return 0.0   # exception: this quest puts us on lethal next turn, so losing the character is fine
    if h.cr(u).zone == "play" and threatened(h, u):
        lv = h.lore_value(u)
        need = max(1, 20 - h.players[p].lore)
        turns = min(3.0, need / max(1.0, sum(h.lore_value(x) for x in h.chars(p))))
        pen = w["q_risk"] * lv * turns
        if w.get("q_race", True):
            # behind on the race clock the character is worth less than the lore: fade the charge as the
            # opponent's turns to 20 drop below ours (full while they are no faster than us)
            from .ai import turns_to_win
            t_me, t_op = turns_to_win(h, p), turns_to_win(h, 1 - p)
            if t_op < t_me:
                pen *= max(0.0, (t_op - 1.0) / max(1e-6, t_me - 1.0))
        return -pen
    return 0.0


def adjust(g, p, a, w):
    k = a[0]
    if k == "quest" and w.get("q_risk") and not w.get("q_end"):
        u = a[1]
        h = g.clone()
        h.policies = [_Quiet(), _Quiet()]
        try:
            h.do(a)
        except GameOver:
            return 0.0
        return quest_risk(h, p, u, w)
    if k == "challenge" and (w.get("chip") or w.get("clean")):
        att, dfn = a[1], a[2]
        if g.cr(dfn).d.type != "character":
            return 0.0
        d0, val_d, val_a = g.cr(dfn).damage, _value(g, dfn), _value(g, att)
        left0 = max(1, g.willpower(dfn) - d0)
        h = g.clone()
        h.policies = [_Quiet(), _Quiet()]
        try:
            h.do(a)
        except GameOver:
            return 0.0
        a_dead = h.cr(att).zone != "play"
        d_dead = h.cr(dfn).zone != "play"
        o = 1 - p
        if d_dead and g.players[o].lore + sum(g.lore_value(x) for x in g.chars(o)) >= 20:
            return w.get("clean", 0.0) * 2 * val_d   # exception: removing a quester that would win them the game
        if d_dead and not a_dead:
            return w.get("clean", 0.0) * val_d
        if not d_dead and not a_dead:
            dealt = h.cr(dfn).damage - d0
            return w.get("chip", 0.0) * val_d * min(1.0, dealt / left0)
        if not d_dead and a_dead:
            dealt = h.cr(dfn).damage - d0
            return w.get("chip", 0.0) * val_d * min(1.0, dealt / left0) - w.get("clean", 0.0) * val_a
        return w.get("clean", 0.0) * 0.5 * (val_d - val_a)   # trade: only the value difference counts
    return 0.0

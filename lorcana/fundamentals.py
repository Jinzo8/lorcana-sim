"""The six principles from the fundamentals study (Study 1, 2026-12-09: Amethyst/Steel vs Princess Aggro, ZACH vs
ZACH, 200 games), turned into move nudges a bot can add to its move scores. Used by HumanPolicy's `fund` option
(MOOO, lorcana/bots.py).

    1. Initiative   tempo is a resource: don't pass the turn with ink unspent while a card can still be played.
    2. Clocks       think in "turns until 20 at the current rate", not lore totals: the side with the faster clock
                    races (quests more), the side with the slower clock slows theirs (removes lore).
    3. Threat value a character is worth lore per turn x turns it stays alive, not its cost: aim challenges at the
                    cheap, high-lore characters.
    4. Exchanges    a challenge trades cards, lore per turn and tempo: score what each side loses on all three.
    5. Earn quests  questing exerts, and an exerted character can be challenged: don't quest a character the
                    opponent's board can banish next turn unless the lore is worth losing it.
    6. The flip     a defending deck needs a turn where it switches to scoring: once our clock has caught up and the
                    board is safe, quest.

Every score is in lore-equivalents (one lore ~ 1) and the caller multiplies by its weight. No search: everything
is read from the current position.
"""
import math

from .abilities import challenge_damage
from .engine import WIN_LORE

HORIZON = 3.0     # turns a safe character is expected to keep questing (principle 3)
Q5 = 0.0       # share of the lost future lore principle 5 charges a risky quest. 0 (off): at 0.5 it cost MOOO 1-2.5 points
#                 head to head (results/bots/fundamentals-tuning.md); principle 5 acts through clearing threats instead
CLOCK = 1.5      # lore-equivalents per turn of race lead (position score)
CARD = 1.0        # a card's worth beyond its lore, in lore


def rate(g, q):
    """Lore per turn q's board makes if every character quests (principle 2)."""
    return sum(g.lore_value(u) for u in g.chars(q) if g.can_quest(u) and not g.has_reckless(u))


def clock(g, q, extra=0.0):
    """Turns until q reaches 20 at its current board rate (principle 2). 99 for a board that scores nothing."""
    need = WIN_LORE - g.players[q].lore - extra
    if need <= 0:
        return 0
    r = rate(g, q)
    return 99 if r <= 0 else math.ceil(need / r)


def can_hit(g, att, tgt):
    """Can att challenge tgt on its owner's next turn, once everything readies (tgt exerted)?"""
    if g.cr(att).d.cant_challenge or not g.can_challenge(att):
        return False
    if g.has_evasive(tgt) and not (g.has_evasive(att) or g.has_alert(att)):
        return False
    return g.can_be_challenged(tgt, att)


def kills(g, att, tgt, dmg_taken=0, challenging=True):
    if g.cr(tgt).tmp.get("shield"):
        return False
    d = max(0, challenge_damage(g, att, challenging=challenging) - g.resist(tgt))
    return d >= g.willpower(tgt) - g.cr(tgt).damage - dmg_taken


def threats(g, u, dmg_taken=0):
    """The opponent's characters that could banish u next turn if u is exerted (principle 5). Only clean kills
    count: a challenger that dies too is a trade the opponent often won't take."""
    o = g.opp(g.cr(u).owner)
    out = []
    for a in g.chars(o):
        if can_hit(g, a, u) and kills(g, a, u, dmg_taken):
            back = max(0, challenge_damage(g, u) - g.resist(a))
            if back < g.willpower(a) - g.cr(a).damage:
                out.append(a)
    return out


def threatened(g, u, dmg_taken=0):
    return bool(threats(g, u, dmg_taken))


def worth(g, u, safe=None):
    """Principle 3: lore per turn x turns it stays alive, plus the card."""
    if safe is None:
        safe = not threatened(g, u)
    q = g.cr(u).owner
    turns = HORIZON if safe else 1.0
    turns = min(turns, max(1, clock(g, g.opp(q))))   # the game may end first
    return g.lore_value(u) * turns + CARD


def challenge_value(g, p, att, tgt):
    """Principle 4: what the challenge costs them minus what it costs us, in cards, lore per turn and tempo.
    Principle 3 values each side's character by its lore while alive."""
    k = kills(g, att, tgt)
    back = max(0, challenge_damage(g, tgt) - g.resist(att))
    dies = back >= g.willpower(att) - g.cr(att).damage
    v = 0.0
    if k:
        v += worth(g, tgt)
    else:   # chip damage: worth a little if it sets up a kill, nothing on its own
        v += 0.15 * g.lore_value(tgt)
    if dies:
        v -= worth(g, att)
    elif threatened(g, att, back):   # survives the fight but sits exerted and damaged for their turn
        v -= 0.5 * worth(g, att, safe=False)
    if g.is_dry(att) and g.can_quest(att) and not g.has_reckless(att):
        v -= g.lore_value(att)   # tempo: the quest this character gives up
    return v


def logits(g, p, actions, w=1.0, parts=None):
    """Score each action by the six principles. parts: optional set of principle numbers to use (default all)."""
    use = set(parts or (1, 2, 3, 4, 5, 6))
    o = g.opp(p)
    mine, theirs = clock(g, p), clock(g, o)
    race = max(-2, min(2, theirs - mine))     # > 0: our clock is faster (principle 2)
    behind_lore = g.players[p].lore < g.players[o].lore
    out = []
    can_play = any(a[0] in ("play", "shift", "sing") for a in actions)
    ink = g.ink_available(p)
    for a in actions:
        k, s = a[0], 0.0
        if k == "end":
            if 1 in use and can_play and ink > 0:
                s -= 0.5 + 0.25 * min(ink, 4)          # 1: passing with ink and a play up gives away tempo
        elif k in ("play", "shift"):
            if 1 in use and g.cr(a[1]).d.type == "character":
                s += 0.25                               # 1: develop the board
        elif k == "quest":
            u = a[1]
            lv = g.lore_value(u)
            if g.players[p].lore + lv >= WIN_LORE:
                out.append(0.0)
                continue
            safe = not threatened(g, u)
            if 5 in use and Q5 and not safe and race < 0 and theirs > 1:
                s -= (worth(g, u, safe=True) - worth(g, u, safe=False)) * Q5   # 5: quest spends the character's safety
            if 2 in use:
                s += 0.3 * race * lv                    # 2: the faster clock races
            if 6 in use and safe and (race >= 0 or behind_lore) and rate(g, p) >= rate(g, o):
                s += 0.5 * lv                           # 6: board caught up and safe: flip to scoring
        elif k == "challenge":
            att, tgt = a[1], a[2]
            if 4 in use or 3 in use:
                s += 0.5 * challenge_value(g, p, att, tgt)
            if 5 in use and kills(g, att, tgt):        # 5: earn the quest: clear the threat to our questers
                s += 0.5 * sum(g.lore_value(u) for u in g.chars(p) if u != att and not g.cr(u).exerted
                               and g.is_dry(u) and threats(g, u) == [tgt])
            if 2 in use and kills(g, att, tgt):
                s += 0.3 * max(0, -race) * g.lore_value(tgt)   # 2: slower clock: slow theirs
        out.append(w * s)
    return out


def position(g, p, mover=None):
    """The principles as a position score for p, in lore-equivalents, for a search's evaluation (ZACH's `fund`).
    mover: who acts next with readied characters (None = the opponent, as in ai.evaluate).
      2  clocks: turns-to-20 lead, capped at 3 turns, worth CLOCK lore a turn
      3  each character is worth lore x turns it stays alive + the card, for both sides
      5  a character left exerted where the other side can cleanly banish it counts for one turn of lore, not three
      1, 4, 6 follow from these: developing the board raises its worth, a challenge is scored by the worth each
         side loses, and a safe board that has caught up in the race scores its quests at full value"""
    o = g.opp(p)
    nxt = o if mover is None else mover
    s = CLOCK * max(-3, min(3, clock(g, o) - clock(g, p)))
    for q, sign in ((p, 1.0), (o, -1.0)):
        other = clock(g, g.opp(q))
        for u in g.chars(q):
            at_risk = q != nxt and g.cr(u).exerted and threatened(g, u)
            turns = min(1.0 if at_risk else HORIZON, max(1, other))
            s += sign * (g.lore_value(u) * turns + CARD)
    return s

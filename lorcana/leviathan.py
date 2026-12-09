"""Emerald/Ruby "Leviathan Retro" game plan for Optimus (LookaheadPolicy), on by default (`er_plan=True`).

Research (Set 14, Hyperia City, released 2026-10-23; free sources only):
- The deck is a combo deck, not a tempo deck. Its plan: dig with cheap draw (Tod, Strike a Good Match,
  Improvise, Inner Strength, Another Tale to Spin, Max Goof - Karaoke Star), fill the discard with actions and
  songs so Olaf - Snowman of Action costs little or nothing, then Retro Evolution Device banishes Olaf and plays
  The Leviathan for free. With 2+ cards put into the discard that turn, Leviathan banishes opposing characters
  with total strength 10 or less: a board wipe. Backup wipe: Malicious, Mean, and Scary, then Prince Phillip.
  "Resolve a well-timed board wipe first, then pivot to the win" (Metafy "Ultimate Ruby/Emerald guide Set 14",
  free introduction; Lorcana Player, European Championship 2026 report).
- Rivera Family Photo (mill 2, then 1 lore a turn once 10+ cards are in the discard) and The Torn Corner (draw
  once 10+ in the discard, plays itself for free when milled with the Photo out) are the Set 14 engine: 94% and
  100% of recent lists, so they are played early and never inked while they are the only copy.
- Lists (lorcanahunter.com archetype "Emerald / Ruby - Set 14", 40 decks, Oct 23 - Dec 5 2026): 4 Olaf,
  4 Leviathan, 4 Retro Evolution Device, 4 Malicious, Mean, and Scary, 4 Inner Strength, 4 Improvise, 4 Tod,
  ~4 Another Tale to Spin, ~4 Max Goof - Karaoke Star, ~4 The Torn Corner, ~3 Rivera Family Photo, ~3 Prince
  Phillip. 46% win rate; worst matchup Amber/Sapphire Detectives (19%), best Steel/Emerald (68%).

What this module adds (all read only our own cards and the public board; our deck order is reshuffled before
any trial line, so nothing peeks):
1. combo_turn(): before the normal search, try short lines of plays / songs / item abilities on copies of the
   game and play the first step of the best line that wipes a real part of the opposing board this turn
   (Olaf -> Retro Device -> Leviathan, hard-cast Leviathan, Malicious -> Phillip, ...). The greedy one-move
   ranking can't see these: every step but the last looks poor on its own.
2. keep_bonus(): keep the engine and combo pieces out of the inkwell and out of Tod / Strike discards
   (logs before this: Optimus inked or discarded Retro Device in 8 of 9 games and inked every Rivera Photo).
3. fuel(): an evaluation term for the discard pile (actions and songs make Olaf cheaper, 10+ cards turn on the
   Photo's lore and Torn Corner's draw), so milling and cheap cantrips register as progress.
"""
import random

from .engine import GameOver

OLAF, LEVIATHAN, RETRO, PHILLIP, MMS, WITHER = "11-122", "12-125", "11-100", "9-73", "10-97", "13-101"
RIVERA, TORN, KARAOKE = "14-132", "14-133", "14-89"
PIECES = (OLAF, LEVIATHAN, RETRO)


def is_leviathan_deck(g, p):
    """p's own 60 holds the Olaf + Retro Device + Leviathan engine (we know our own list)."""
    from .strategy import _all_ids
    ids = set(_all_ids(g, p))
    return all(c in ids for c in PIECES)


# ------------------------------------------------------------------ 1. combo turn
_KINDS = ("play", "sing", "ability", "gen_ability", "shift")


def _branch(h, p, actions, ink_pick):
    """The actions a combo line may use, most promising first: no quests or moves; one way to sing each song;
    one ink (the card we least want to keep). Challenges only into damaged characters, so a sweep (Malicious,
    Mean, and Scary) followed by challenges that finish its survivors counts as one line."""
    out, sung = [], set()
    for a in actions:
        if a[0] == "challenge":
            t = h.cr(a[2])
            if t.d.type == "character" and t.damage > 0:
                out.append(a)
            continue
        if a[0] not in _KINDS:
            continue
        if a[0] == "sing":
            if a[1] in sung:
                continue
            sung.add(a[1])
        out.append(a)
    if ink_pick is not None:
        inks = [a for a in actions if a[0] == "ink"]
        if inks:
            out.append(min(inks, key=lambda a: ink_pick(a[1])))
    prio = {RETRO: 0, LEVIATHAN: 0, PHILLIP: 1, OLAF: 1, MMS: 2, WITHER: 2}

    def key(a):
        if a[0] == "ink":
            return 5
        if a[0] == "challenge":
            return 2
        d = h.cr(a[1]).d
        return prio.get(d.id, 3 if d.type == "action" or d.cost <= 3 else 4)
    out.sort(key=key)
    return out


def _sig(h, p):
    pl = h.players[p]
    return (tuple(sorted(h.cr(u).def_id for u in pl.hand)),
            tuple(sorted((h.cr(u).def_id, h.cr(u).exerted) for u in pl.play)),
            h.ink_available(p), min(pl.discarded_turn, 2), pl.inked, len(h.chars(h.opp(p))))


def combo_turn(policy, g, p, actions, budget=500, depth=6, min_gain=5.0):
    """First action of the best short line this turn that wipes part of the opposing board, or None."""
    from .ai import char_value, GreedyPolicy
    o = g.opp(p)
    theirs = g.chars(o)
    if not theirs:
        return None
    pl = g.players[p]
    ids = {g.cr(u).def_id for u in pl.hand} | {g.cr(u).def_id for u in pl.play}
    # nothing that can wipe this turn: skip the search (Leviathan with the Device or 10 ink, Phillip, or
    # Malicious, Mean, and Scary with a ready character to finish what it damages)
    sweep = MMS in ids and any(not g.cr(u).exerted for u in g.chars(p))
    # (or To Wither a Flower after it: everything with 3 or less willpower)
    sweep = sweep or (MMS in ids and WITHER in ids)
    if not (LEVIATHAN in ids and (RETRO in ids or len(pl.inkwell) + (not pl.inked) >= 10) or PHILLIP in ids or sweep):
        return None
    before = {u: char_value(g, u) for u in theirs}
    mine = {u: char_value(g, u) for u in g.chars(p)}
    lore0 = g.players[o].lore
    total = sum(before.values())
    # hold a small wipe (2026-12-09 audit): unless the opponent is close to 20, only force a line that clears at
    # least half of their board; a smaller one is left to the normal search, which can still cast it
    from .hardrules import opp_threat
    urgent = opp_threat(g, p) >= 16
    root = g.clone()
    root.rng = random.Random(policy.rng.random())
    root.rng.shuffle(root.players[p].deck)   # we don't know our own deck order
    root.policies = [policy, policy]
    kv = policy.keep_values(g, p, list(pl.hand), len(pl.inkwell))
    best = [None, min_gain, 0, ()]   # first action, gain, steps, our characters the line banishes
    seen = set()
    nodes = [0]

    def gain(h):
        if h.ended:
            return 1e6 if h.winner == p else -1e6
        left = set(h.chars(o))
        removed = sum(v for u, v in before.items() if u not in left)
        if removed < 4.0 or (not urgent and removed < 0.5 * total):
            return 0.0   # not a wipe worth forcing: leave it to the normal search
        now = h.chars(p)
        lost = sum(v for u, v in mine.items() if u not in now)   # e.g. the Olaf or Leviathan the Device banishes
        new_bodies = sum(char_value(h, u) for u in now if u not in mine)
        return removed + 1.5 * (lore0 - h.players[o].lore) - lost + 0.5 * new_bodies

    def dfs(h, first, steps):
        if nodes[0] >= budget:
            return
        acts = _branch(h, p, h.legal_actions(), None if h.players[p].inked else kv)
        for a in acts:
            if nodes[0] >= budget:
                return
            nodes[0] += 1
            k = h.clone()
            k.policies = h.policies
            try:
                k.do(a)
                k.state_check()
            except GameOver:
                pass
            f = first or a
            v = gain(k)
            if v > best[1] + 1e-6 or (abs(v - best[1]) <= 1e-6 and best[0] is not None and steps + 1 < best[2]):
                best[:] = [f, v, steps + 1, tuple(u for u in mine if u not in k.chars(p))]
            if k.ended or steps + 1 >= depth:
                continue
            s = _sig(k, p)
            if s in seen:
                continue
            seen.add(s)
            dfs(k, f, steps + 1)

    prev = policy.simulating
    policy.simulating = True
    try:
        dfs(root, None, 0)
    finally:
        policy.simulating = prev
    if best[0] is not None:
        # a character the line banishes (Olaf or an old Leviathan under the Device) quests first if it can
        for u in best[3]:
            if ("quest", u) in actions:
                return ("quest", u)
    return best[0]


# ------------------------------------------------------------------ 2. keep values (ink / discard choices)
def leviathan_cover(g, p):
    """Share of the opposing board (by char_value) that one Leviathan could banish now: it picks characters by
    total strength 10 or less, so low-strength boards (Amber/Steel's 0-1 strength walls, Dale) are nearly all
    of it. 0 with no opposing characters."""
    from .ai import char_value
    theirs = [(max(0, g.strength(u)), char_value(g, u)) for u in g.chars(g.opp(p))]
    total = sum(v for _, v in theirs)
    if total <= 0:
        return 0.0
    # greedy by value per strength point (0-strength characters are free)
    left, got = 10, 0.0
    for s_, v in sorted(theirs, key=lambda t: -t[1] / max(t[0], 0.5)):
        if s_ <= left:
            left -= s_
            got += v
    return got / total


def keep_bonus(g, p, u, hand):
    """Extra keep value for card u in hand: engine and combo pieces stay out of the inkwell and the discard.
    The Leviathan pieces count for more when Leviathan would clear most of the opposing board."""
    d = g.cr(u).d
    pl = g.players[p]
    in_play = {g.cr(x).def_id for x in pl.play}
    dup = max(1, sum(1 for x in hand if g.cr(x).def_id == d.id))
    lev = 1.0 + (leviathan_cover(g, p) if d.id in (RETRO, OLAF, LEVIATHAN) else 0.0)
    if d.id == RETRO:
        return lev * (6.0 if RETRO not in in_play else 1.0) / dup
    if d.id == RIVERA:
        return (4.0 if RIVERA not in in_play else 0.5) / dup
    if d.id == TORN:
        return (2.0 if TORN not in in_play else 0.5) / dup
    if d.id == OLAF:
        return lev * 4.0 / dup
    if d.id == LEVIATHAN:
        return lev * 5.0 / dup
    if d.id == PHILLIP:
        return 2.5 / dup
    if d.id == MMS:
        return 2.0 / dup
    if d.id == WITHER:
        # Malicious, Mean, and Scary's follow-up: finishes everything with 3 or less willpower
        return (2.0 if any(g.cr(x).def_id == MMS for x in hand) else 1.0) / dup
    return 0.0


def discard_bonus(g, p, u):
    """Discarding an action or song fuels Olaf (one less ink each) and Max Goof's playlist: prefer those."""
    d = g.cr(u).d
    return -1.0 if d.type == "action" and d.id not in (MMS, WITHER) else 0.0


def mms_hold(g, p, a):
    """Soft cost of singing / casting Malicious, Mean, and Scary on its own when it banishes nothing: it is the
    set-up for Prince Phillip or To Wither a Flower (whose line is scored separately), so spending it early
    wastes the wipe. Fades with the opponent's clock, like the rest of the plan. 0 for any other action."""
    if a[0] not in ("play", "sing") or g.cr(a[1]).def_id != MMS:
        return 0.0
    if any(g.willpower(u) - g.cr(u).damage <= 1 for u in g.chars(g.opp(p))):
        return 0.0   # it kills something now
    return 2.0 * clock_scale(g, p)


# ------------------------------------------------------------------ 3. discard fuel (evaluation)
def clock_scale(g, p, turns=3.0):
    """How much the plan is still worth against the opponent's lore clock: 1 while they need more than
    `turns` + 1 turns to reach 20 with their board, fading to 0 when they can win next turn. A combo that
    comes too late is worth nothing, so near the end questing, blocking and trading win the search."""
    from .ai import turns_to_win
    t = turns_to_win(g, g.opp(p))
    return min(1.0, max(0.0, (t - 1.0) / turns))


def fuel(g, p):
    """Value of p's discard pile for the plan: actions / songs (Olaf discount, up to 9), the 10-card line for
    Rivera Family Photo's lore and The Torn Corner's draw, and the Photo itself on the board."""
    pl = g.players[p]
    n = len(pl.discard)
    acts = sum(1 for u in pl.discard if g.cr(u).d.type == "action")
    v = 0.3 * min(acts, 9) + 0.1 * min(n, 10)
    if n >= 10:
        v += 1.0
    # the engine on the board: the Device ready to turn Olaf into Leviathan, the Photo milling (then lore)
    out = {g.cr(u).def_id for u in pl.play}
    v += 1.0 * (RETRO in out) + 1.0 * (RIVERA in out) + 0.5 * (TORN in out)
    # unspent wipe pieces in hand (2026-12-09 match: inked the only Retro Device, cast Malicious, Mean, and Scary
    # into a board it couldn't hurt, discarded To Wither a Flower). Worth more when one Leviathan would clear
    # most of the opposing board (low-strength boards such as Amber/Steel). Spending them on a real wipe still
    # wins: the banished characters are worth far more than this.
    held = {g.cr(u).def_id for u in pl.hand}
    cover = leviathan_cover(g, p)
    v += (1.0 + cover) * (0.8 * (RETRO in held and RETRO not in out) + 0.6 * (LEVIATHAN in held)
                          + 0.4 * (OLAF in held))
    v += 0.8 * (MMS in held) + 0.4 * (WITHER in held) + 0.4 * (PHILLIP in held)
    return v

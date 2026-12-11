"""'What I'm thinking': the AI's reasoning behind its suggestion, laid out so a strong player can check it.

thinking(g, me, ...) -> list of {"topic", "text"}: lethal-on-board checks, why it picked
its move over the runner-up (rollout scores), what its line leaves exposed to the opponent's board,
the threats it sees, and what it expects from the opponent next turn. Learned deck/matchup knowledge
lives apart, in matchup.py ('Matchup tips'). Every line is a number or a
concrete card, not general advice, so a wrong assumption is easy to spot and flag.
"""
from collections import Counter

from lorcana.ai import board_lore
from lorcana.decks import DECKS

WIN = 20


def _names(xs, limit=3):
    xs = list(dict.fromkeys(xs))
    if not xs:
        return ""
    if len(xs) > limit:
        return ", ".join(xs[:limit]) + f" +{len(xs) - limit} more"
    return xs[0] if len(xs) == 1 else ", ".join(xs[:-1]) + " and " + xs[-1]


def _can_banish(g, att, dfn):
    """att deals enough challenge damage to banish dfn (ignores tricks still in hand)."""
    if not g.can_challenge(att) or not g.can_be_challenged(dfn, att):
        return False
    if g.has_evasive(dfn) and not (g.has_evasive(att) or g.has_alert(att)):
        return False
    dmg = max(0, g.strength(att, challenging=True) - g.resist(dfn))
    return dmg >= g.willpower(dfn) - g.c(dfn).damage


def lethal_checks(g, me):
    """Lethal-on-board warnings. The score and race clock themselves are shown above the panel
    (advise._race), so they aren't repeated here."""
    o = 1 - me
    my, op = g.players[me].lore, g.players[o].lore
    my_rate, op_rate = board_lore(g, me), board_lore(g, o)
    tips = []
    if op_rate > 0 and WIN - op <= op_rate:
        tips.append({"topic": "Lethal check", "text": f"They have lethal on board ({op} + {op_rate}). The line must "
                                                      f"remove questers or win first."})
    if my_rate > 0 and WIN - my <= my_rate:
        tips.append({"topic": "Lethal check", "text": f"You have lethal on board ({my} + {my_rate})."})
    return tips


def move_choice(ranking, win=False):
    """ranking: [(score, text)] best first, as rank_actions scored them (rollout value, same seeds), or with
    win=True as the Rust search scored them (mean rollout win chance, in percent).
    A first entry with score "ink" means the move is an ink drop, which rollouts don't score."""
    if not ranking:
        return None
    pre = ""
    if ranking[0][0] == "info":
        return {"topic": "Why this move", "text": f"{ranking[0][1]}: it draws or looks at cards, so it goes first "
                                                  "(information first); the rest of the turn is planned once you see "
                                                  "what it finds."}
    if ranking[0][0] == "ink":
        pre = (f"{ranking[0][1]}: the AI inks first, choosing the card by its ink rule (not rollouts). Next decision: "
               if win else
               f"{ranking[0][1]}: the AI always inks first, choosing the card by its ink heuristic (not rollouts). Next decision: ")
        ranking = ranking[1:]
        if not ranking:
            return {"topic": "Why this move", "text": pre.strip()}
    if len(ranking) == 1:
        return {"topic": "Why this move", "text": pre + f"Only scored option: {ranking[0][1]}."}
    (s1, a1), (s2, a2) = ranking[0], ranking[1]
    gap = s1 - s2
    if win:
        close = (" The AI's own pick stands unless another move beats it by 3 points in the rollouts." if gap < 0 else
                 " Close call: the rollouts can't really separate these." if abs(gap) < 2.0 else "")
        return {"topic": "Why this move", "text": pre + f"Win chance in the search's rollouts: {a1} {s1:.0f}% vs {a2} "
                                                        f"{s2:.0f}% ({gap:+.1f} points).{close}"}
    close = (" Close call: the sampled rollouts can't really separate these."
             if abs(gap) < max(1.0, abs(s1) * 0.03) else "")
    return {"topic": "Why this move", "text": pre + f"Rollout scores: {a1} {s1:.1f} vs {a2} {s2:.1f} "
                                                    f"(gap {gap:.1f}).{close}"}


def exposure(g, me, after=None):
    """Which of our characters the opponent can banish by challenge on their next turn, after our line."""
    h = after if after is not None else g
    o = 1 - me
    theirs = [a for a in h.chars(o) if h.can_challenge(a)]
    hit = {}
    for u in h.chars(me):
        if not h.c(u).exerted:
            continue
        by = [h.name(a) for a in theirs if _can_banish(h, a, u)]
        if by:
            hit[h.name(u)] = by
    if not hit:
        if after is not None and h.chars(me):
            return {"topic": "Exposure", "text": "After this line nothing of yours that ends exerted can be banished "
                                                 "by a challenge from their current board."}
        return None
    parts = [f"{n} (by {_names(b, 2)})" for n, b in hit.items()]
    when = "After this line, exerted and banishable next turn" if after is not None else "Exerted and banishable now"
    return {"topic": "Exposure", "text": f"{when}: {'; '.join(parts)}. Doesn't count tricks in their hand."}


def threats(g, me):
    o = 1 - me
    theirs = g.chars(o)
    if not theirs:
        return None
    top = sorted(theirs, key=lambda u: (-g.lore_value(u), -g.strength(u)))[:2]
    parts = []
    for u in top:
        st = "exerted" if g.c(u).exerted else "ready"
        killers = [g.name(a) for a in g.chars(me) if not g.c(a).exerted and g.is_dry(a) and g.c(u).exerted
                   and _can_banish(g, a, u)]
        k = f", you can banish it with {_names(killers, 2)}" if killers else ""
        parts.append(f"{g.name(u)} ({g.lore_value(u)} lore, {g.strength(u)}/{g.willpower(u) - g.c(u).damage}, {st}{k})")
    return {"topic": "Their questers", "text": "; ".join(parts) + "."}


def opp_next(g, me, opp_deck):
    o = 1 - me
    op = g.players[o]
    ink_next = len(op.inkwell) + 1
    base = f"{len(op.hand)} cards in hand, up to {ink_next} ink"
    if isinstance(opp_deck, str) and opp_deck in DECKS:
        from lorcana.cards import CARDS
        seen = Counter(g.c(u).def_id for u in op.play + op.discard + op.inkwell)
        left = Counter(DECKS[opp_deck]) - seen
        cands = sorted(((CARDS[c].cost, CARDS[c].full_name) for c in left if c in CARDS
                        and ink_next - 1 <= CARDS[c].cost <= ink_next), reverse=True)
        if cands:
            return {"topic": "Their next turn", "text": f"{base}. Assuming {opp_deck}, likely plays at that cost: "
                                                        f"{_names([n for _, n in cands], 4)}."}
        return {"topic": "Their next turn", "text": f"{base} (assuming {opp_deck})."}
    return {"topic": "Their next turn", "text": base + ". Deck not identified yet, so it's modelled loosely."}


def thinking(g, me, my_deck=None, opp_deck=None, weights=None, my_turn=True, after=None, ranking=None, win=False):
    tips = lethal_checks(g, me)
    if my_turn:
        tips.append(move_choice(ranking, win))
    tips.append(exposure(g, me, after if my_turn else None))
    tips.append(threats(g, me))
    tips.append(opp_next(g, me, opp_deck))
    return [t for t in tips if t]


def mulligan_thinking(g, me, hand_ids, my_deck, opp_deck, info):
    """Reasoning behind the mulligan (info: lorcana.mulligan.explain_bottom output, or None)."""
    from lorcana.cards import CARDS
    D = [CARDS[c] for c in hand_ids if c in CARDS]
    first = g.first == me
    n = len(D)
    tips = [{"topic": "Hand", "text": f"{sum(d.inkable for d in D)}/{n} inkable, {sum(d.cost <= 2 for d in D)} plays at "
                                      f"2 or less, {sum(d.cost >= 5 for d in D)} at 5+. "
                                      f"On the {'play (no turn-1 draw)' if first else 'draw'}."}]
    if info:
        vs = f" vs {opp_deck}" if isinstance(opp_deck, str) else " (opponent unknown: averaged over matchups)"
        tips.append({"topic": "How it decides", "text": f"Scores all {2 ** n - 1} ways to send cards back: each kept set is "
                     f"refilled from 48 sampled draws and rated by a win-probability model fit on {my_deck} sim "
                     f"games{vs}. Keep 7 rates {info['keep_prob'] * 100:.1f}%, the pick {info['best_prob'] * 100:.1f}%."})
    else:
        tips.append({"topic": "How it decides", "text": "No learned model for this deck, so it uses the AI's simple "
                                                        "rule (send back expensive and uninkable cards)."})
    return tips

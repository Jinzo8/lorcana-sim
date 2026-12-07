"""Opponent prediction for the look-ahead AI.

1. Decklist tracking (feat "infer_deck"): the AI stops peeking at the opponent's real deck. It keeps a
   posterior over the known meta decks (decks.DECKS) from the cards it has seen (in play, discard,
   under shifted characters, and cards it saw go back to hand), then fills the opponent's hidden
   cards (hand + deck) from that list minus what it has seen. Inkwell cards are face down, so they
   are never "seen" and are left out of the counts.

2. Ink and cost reads (feat "play_around"): from the opponent's ink next turn (inkwell + 1 drop) and
   their singers on board, list the interaction cards (removal, wipes, discard) they could cast next
   turn and the exact odds they hold at least one (hand + next draw, from the remaining cards).
   The look-ahead then splits its guessed hands into "they have an answer" and "they don't" and
   weighs the two by those odds, so every move is checked against the likely answers instead of
   hoping 2-4 random hands happen to contain one.
"""
from collections import Counter
from math import comb, lgamma, exp, log

from .abilities import singer_value
from .cards import card as cdef

# characters whose on-play effect hurts our board or hand (actions are all treated as interaction)
INTERACTION_CHARS = {
    "13-15",   # Gaston: banish 5+ strength
    "14-206",  # Judy Always Vigilant: banish 5+ strength (2nd character)
    "12-79",   # Lenny: discard an action from our hand
    "11-77",   # Chernabog: shuffle a character away
    "14-88",   # Don Karnage: 1 damage to each opposing character
    "12-82",   # Milo Thatch: bounce
    "9-73",    # Prince Phillip: banish all damaged
    "10-19",   # Mowgli: we discard a non-character
    "14-182",  # Toulouse: no actions next turn
}


def is_interaction(def_id):
    d = cdef(def_id)
    return d.type == "action" or def_id in INTERACTION_CHARS


# ------------------------------------------------------------------ 1. decklist tracking
def seen_cards(g, o):
    """def_ids of opponent o's cards that the other player has seen and that are not hidden now."""
    op = g.players[o]
    out = []
    for u in op.play + op.discard:
        out.append(g.cr(u).def_id)
        out += [g.cr(x).def_id for x in g.cr(u).under]
    out += [g.cr(u).def_id for u in op.hand if u in op.known]
    return out


def _log_choose(n, k):
    if k < 0 or k > n:
        return float("-inf")
    return lgamma(n + 1) - lgamma(k + 1) - lgamma(n - k + 1)


def deck_posterior(seen, decks):
    """P(deck | seen cards), uniform prior, multivariate-hypergeometric likelihood. A deck that can't
    contain the seen cards gets a tiny floor so an off-list card doesn't zero everything."""
    s = Counter(seen)
    n_seen = sum(s.values())
    logs = {}
    for name, lst in decks.items():
        cnt = Counter(lst)
        miss = sum(max(0, k - cnt.get(c, 0)) for c, k in s.items())
        lp = sum(_log_choose(cnt.get(c, 0), min(k, cnt.get(c, 0))) for c, k in s.items())
        lp -= _log_choose(len(lst), n_seen - miss)
        lp += miss * log(1e-4)
        logs[name] = lp
    m = max(logs.values())
    z = sum(exp(v - m) for v in logs.values())
    return {k: exp(v - m) / z for k, v in logs.items()}


def infer_hidden(g, p, rng, decks):
    """Rewrite the opponent's hidden cards (unknown hand + deck) in the clone g as a draw from the
    inferred decklist minus what p has seen."""
    o = g.opp(p)
    op = g.players[o]
    seen = seen_cards(g, o)
    post = deck_posterior(seen, decks)
    r, acc, name = rng.random(), 0.0, None
    for k, v in post.items():
        acc += v
        name = k
        if r <= acc:
            break
    rest = Counter(decks[name]) - Counter(seen)
    pool = list(rest.elements())
    hidden = [u for u in op.hand if u not in op.known] + list(op.deck)
    rng.shuffle(pool)
    # pool also covers the face-down inkwell; if the list ran short (off-list cards), keep real ids
    for u, cid in zip(hidden, pool):
        c = g.c(u)
        c.def_id = cid
        c.d = cdef(cid)
    return name, post[name]


# ------------------------------------------------------------------ 2. ink and cost reads
def next_turn_ink(g, o):
    op = g.players[o]
    return len(op.inkwell) + 1


def castable_threats(g, o, pool_ids):
    """Interaction cards (by def_id) that opponent o could cast on their next turn."""
    ink = next_turn_ink(g, o)
    sing = max([singer_value(g, u) for u in g.chars(o)], default=0)
    out = set()
    for cid in set(pool_ids):
        if not is_interaction(cid):
            continue
        d = cdef(cid)
        if d.cost <= ink or (d.song and d.cost <= sing):
            out.add(cid)
    return out


def threat_odds(g, p):
    """(q, threat def_ids): chance the opponent holds a castable answer after their next draw."""
    o = g.opp(p)
    op = g.players[o]
    known = [u for u in op.hand if u in op.known]
    pool = [u for u in op.hand + op.deck if u not in op.known]
    ids = [g.cr(u).def_id for u in pool]
    threats = castable_threats(g, o, ids + [g.cr(u).def_id for u in known])
    if any(g.cr(u).def_id in threats for u in known):
        return 1.0, threats
    k = len(op.hand) - len(known) + (1 if op.deck else 0)   # unknown hand cards + next draw
    m = sum(1 for c in ids if c in threats)
    n = len(ids)
    if m == 0 or k <= 0:
        return 0.0, threats
    return 1.0 - comb(n - m, k) / comb(n, k), threats


def shuffle_with_stratum(g, p, rng, threats, want):
    """Shuffle the opponent's unknown cards so that their hand + next draw does (want=True) or
    doesn't (want=False) contain a castable threat; exact conditional sampling."""
    o = g.opp(p)
    op = g.players[o]
    known = [u for u in op.hand if u in op.known]
    pool = [u for u in op.hand + op.deck if u not in op.known]
    n_hand = len(op.hand) - len(known)
    k = n_hand + (1 if op.deck else 0)
    is_t = lambda u: g.cr(u).def_id in threats
    if want:
        for _ in range(60):
            rng.shuffle(pool)
            if any(is_t(u) for u in pool[:k]):
                break
        else:   # rare: force one threat into the hand
            t = [u for u in pool if is_t(u)]
            if t:
                pool.remove(t[0])
                pool.insert(0, t[0])
    else:
        safe = [u for u in pool if not is_t(u)]
        bad = [u for u in pool if is_t(u)]
        rng.shuffle(safe)
        rng.shuffle(bad)
        if len(safe) >= k:
            rest = safe[k:] + bad
            rng.shuffle(rest)
            pool = safe[:k] + rest
        else:
            pool = safe + bad
    # next draw comes from the top of the deck: keep pool[n_hand] there
    top = pool[n_hand:n_hand + 1]
    tail = pool[n_hand + 1:]
    rng.shuffle(tail)
    op.hand, op.deck = known + pool[:n_hand], top + tail
    for u in op.hand:
        g.c(u).zone = "hand"
    for u in op.deck:
        g.c(u).zone = "deck"

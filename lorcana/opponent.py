"""Opponent prediction for the look-ahead AI.

1. Decklist tracking (on by default; feat "peek_deck" turns it off): the AI stops peeking at the opponent's real deck. It keeps a
   posterior over the known meta decks (decks.DECKS) from the cards it has seen (in play, discard,
   under shifted characters, and cards it saw go back to hand), then fills the opponent's hidden
   cards (hand + deck) from that list minus what it has seen. Inkwell cards are face down, so they
   are never "seen" and are left out of the counts.

An "ink and cost reads" feature (play around castable answers) was tried and removed: it cost
-12 +- 8 win points over 99 paired games (results/predict/STATUS.md).
"""
from collections import Counter
from math import lgamma, exp, log

from .cards import card as cdef


# ------------------------------------------------------------------ decklist tracking
def seen_cards(g, o):
    """def_ids of opponent o's cards that the other player has seen and that are not hidden now."""
    op = g.players[o]
    out = []
    for u in op.play + op.discard:
        out.append(g.cr(u).def_id)
        out += [g.cr(x).def_id for x in g.cr(u).under]
    out += [g.cr(u).def_id for u in op.hand if u in op.known_hand]
    return out


def _log_choose(n, k):
    if k < 0 or k > n:
        return float("-inf")
    return lgamma(n + 1) - lgamma(k + 1) - lgamma(n - k + 1)


def deck_posterior(seen, decks, prior=None):
    """P(deck | seen cards); prior = P(deck) from earlier games of the match (default uniform); multivariate-hypergeometric likelihood. A deck that can't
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
        if prior is not None:
            lp += log(max(prior.get(name, 0.0), 1e-9))
        logs[name] = lp
    m = max(logs.values())
    z = sum(exp(v - m) for v in logs.values())
    return {k: exp(v - m) / z for k, v in logs.items()}


def infer_hidden(g, p, rng, decks, prior=None):
    """Rewrite the opponent's hidden cards (unknown hand + deck) in the clone g as a draw from the
    inferred decklist minus what p has seen."""
    o = g.opp(p)
    op = g.players[o]
    seen = seen_cards(g, o)
    post = deck_posterior(seen, decks, prior)
    r, acc, name = rng.random(), 0.0, None
    for k, v in post.items():
        acc += v
        name = k
        if r <= acc:
            break
    rest = Counter(decks[name]) - Counter(seen)
    pool = list(rest.elements())
    hidden = [u for u in op.hand if u not in op.known_hand] + list(op.deck)
    rng.shuffle(pool)
    # pool also covers the face-down inkwell; if the list ran short (off-list cards), keep real ids
    for u, cid in zip(hidden, pool):
        c = g.c(u)
        c.def_id = cid
        c.d = cdef(cid)
    return name, post[name]


def update_prior(g, p, decks, prior=None):
    """After a game of a match: what p now believes about the opponent's deck, for the next game
    (a real player remembers the cards they saw)."""
    return deck_posterior(seen_cards(g, g.opp(p)), decks, prior)

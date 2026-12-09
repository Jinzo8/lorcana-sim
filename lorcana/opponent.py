"""Opponent prediction for the look-ahead AI.

1. Decklist tracking (on by default; feat "peek_deck" turns it off): the AI stops peeking at the opponent's real deck. It keeps a
   posterior over the known meta decks (decks.DECKS) from the cards it has seen (in play, discard,
   under shifted characters, and cards it saw go back to hand), then fills the opponent's hidden
   cards (hand + deck) from that list minus what it has seen. Inkwell cards are face down, so they
   are never "seen" and are left out of the counts.

2. Inked cards are public (CR 4.2.1.1: a card inked from hand is revealed first), so they count as seen.
   Cards put into the inkwell by an effect stay hidden (CR 4.2.3.2); the engine only marks the first kind.

3. Meta prior: P(deck) before any card is seen comes from lorcana/data/meta_share.json when it exists
   (written by tools/meta.py), else uniform.

4. Open world: a deck that isn't on the list. Cards seen that the guessed list doesn't hold are assumed to
   be in the real deck at up to 4 copies each, replacing random cards of the guessed list.

An "ink and cost reads" feature (play around castable answers) was tried and removed: it cost
-12 +- 8 win points over 99 paired games (results/predict/STATUS.md).
"""
import json
import os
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
    out += [g.cr(u).def_id for u in op.inkwell if u in op.revealed_ink]
    return out


_META_FILE = os.path.join(os.path.dirname(__file__), "data", "meta_share.json")
_meta_cache = []


def meta_prior(decks):
    """P(deck) before anything is seen: the meta shares in data/meta_share.json, else None (uniform)."""
    if not _meta_cache:
        try:
            with open(_META_FILE) as f:
                _meta_cache.append({k: float(v) for k, v in json.load(f).items() if not k.startswith("_")})
        except (OSError, ValueError):
            _meta_cache.append(None)
    m = _meta_cache[0]
    if not m:
        return None
    out = {k: m.get(k, 0.0) for k in decks}
    z = sum(out.values())
    if z <= 0:
        return None
    floor = 0.02 / len(out)
    return {k: (v / z) * 0.98 + floor for k, v in out.items()}


def _log_choose(n, k):
    if k < 0 or k > n:
        return float("-inf")
    return lgamma(n + 1) - lgamma(k + 1) - lgamma(n - k + 1)


_POST_MEMO = {}


def deck_posterior(seen, decks, prior=None):
    """Memoised _deck_posterior: the answer depends only on the seen cards, the deck lists and the prior, and
    ISMCTS asks the same question every iteration of a decision. Returns a fresh dict each call."""
    key = (frozenset(Counter(seen).items()), tuple((k, tuple(v)) for k, v in decks.items()),
           None if prior is None else tuple(prior.items()))
    hit = _POST_MEMO.get(key)
    if hit is None:
        if len(_POST_MEMO) > 20000:
            _POST_MEMO.clear()
        hit = _POST_MEMO[key] = _deck_posterior(seen, decks, prior)
    return dict(hit)


def _deck_posterior(seen, decks, prior=None):
    """P(deck | seen cards); prior = P(deck) from earlier games of the match (default uniform); multivariate-hypergeometric likelihood. A deck that can't
    contain the seen cards gets a tiny floor so an off-list card doesn't zero everything."""
    s = Counter(seen)
    n_seen = sum(s.values())
    if prior is None:
        prior = meta_prior(decks)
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
    hidden = [u for u in op.hand if u not in op.known_hand] + list(op.deck)
    pool = open_world_pool(decks[name], seen, rng)
    rng.shuffle(pool)
    # pool also covers the face-down inkwell; if the list ran short (off-list cards), keep real ids
    for u, cid in zip(hidden, pool):
        c = g.c(u)
        c.def_id = cid
        c.d = cdef(cid)
    return name, post[name]


def open_world_pool(listed, seen, rng, copies=4):
    """The cards still unseen if the opponent plays `listed`, adjusted for an off-list deck: every seen card
    the list doesn't have (or has fewer copies of) is assumed to be in the deck up to `copies` copies, and
    each extra copy pushes out a random card of the list."""
    have, s = Counter(listed), Counter(seen)
    extra = []
    for c, k in s.items():
        if k > have.get(c, 0):
            # seen more than the list holds: an off-list card. Assume more copies are still hidden.
            extra += [c] * max(0, copies - k)
    rest = list((have - s).elements())
    # off-list cards seen displace that many list cards
    over = sum(max(0, k - have.get(c, 0)) for c, k in s.items())
    rng.shuffle(rest)
    drop = min(len(rest), over + len(extra))
    return rest[drop:] + extra


def update_prior(g, p, decks, prior=None):
    """After a game of a match: what p now believes about the opponent's deck, for the next game
    (a real player remembers the cards they saw)."""
    return deck_posterior(seen_cards(g, g.opp(p)), decks, prior)


# ------------------------------------------------------------------ hand reading
def hand_weight(g, o, u):
    """Relative likelihood that unseen card u is in player o's hand, from public signals of o's last turns
    (a Bayesian hand read: each signal is a likelihood ratio, multiplied together).
    - unspent ink: a card o could have played with the ink left unused is less likely held (players
      rarely sit on castable characters), unless it is a reactive card worth holding (actions, songs)
    - no ink last turn with cards in hand (early game): o probably held nothing inkable
    - kept all 7 at the mulligan: early on, the hand likely has cheap plays and ink (a hand they liked)
    """
    d = g.c(u).d
    op = g.players[o]
    w = 1.0
    spare = op.unspent_last
    if spare > 0 and d.cost <= spare:
        w *= 0.35 if d.type == "character" else 0.75
    if op.skipped_ink_last and op.turns_taken <= 6 and d.inkable:
        w *= 0.25
    if op.mulligan_n == 0 and op.turns_taken <= 2:
        w *= 1.25 if (d.inkable and d.cost <= 3) else 0.9
    return w


def weighted_hand(g, o, pool, k, rng):
    """Split pool (o's unseen cards) into a guessed hand of k cards and a shuffled deck, each card drawn
    into the hand with probability proportional to hand_weight (Efraimidis-Spirakis keys)."""
    wts = [hand_weight(g, o, u) for u in pool]
    keyed = sorted(range(len(pool)), key=lambda i: -(rng.random() ** (1.0 / wts[i])))
    pick = set(keyed[:k])
    hand = [pool[i] for i in sorted(pick)]
    deck = [pool[i] for i in range(len(pool)) if i not in pick]
    rng.shuffle(deck)
    return hand, deck

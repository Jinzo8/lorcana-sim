"""Mulligan from real duels.ink players' opening hands (data/duels_openers.json).

duels.ink's archetype pages publish, for every card in an opening hand, how often players kept it and the
win rate when kept vs bottomed, split by going first and going second. This mulligan keeps a card when
players keep it at least half the time, nudged by the kept-vs-bottomed win-rate gap:

    score = keep rate + gap / 100        (gap shrunk toward 0 when there are few hands)
    keep if score >= 0.5

Cards or decks with no data fall back to the caller's own mulligan (returns None).
Refresh the data from duels.ink with tools/duels_openers.js (see that file).
"""
import json
import os
from functools import lru_cache

PATH = os.path.join(os.path.dirname(__file__), "data", "duels_openers.json")
SHRINK = 500      # hands needed on each side (kept, bottomed) before the gap counts half
MIN_N = 100       # openers needed before a card's keep rate is trusted


@lru_cache(maxsize=1)
def load():
    with open(PATH) as f:
        return json.load(f)["decks"]


def card_stats(deck, cid, on_play):
    v = load().get(deck, {}).get(cid)
    if not v:
        return None
    _, n, kept, kept_won, tossed, tossed_won = v[0:6] if on_play else v[6:12]
    if n < MIN_N:
        return None
    keep_rate = kept / n
    gap = 0.0
    if kept and tossed:
        gap = 100 * (kept_won / kept - tossed_won / tossed)
        m = min(kept, tossed)
        gap *= m / (m + SHRINK)
    return keep_rate, gap


def keep_score(deck, cid, on_play):
    s = card_stats(deck, cid, on_play)
    return None if s is None else s[0] + s[1] / 100


def deck_key(def_ids):
    """Which deck in the data these cards come from (best overlap), or None."""
    ids = set(def_ids)
    best, best_n = None, 0
    for name, cards in load().items():
        n = len(ids & set(cards))
        if n > best_n:
            best, best_n = name, n
    # most of the deck must be in the data: Princess Aggro shares 8 of its 17 cards with Amber/Steel and was
    # mulliganed with Amber/Steel's keep rates (5.4 cards bottomed per hand, often all 7)
    return best if best_n >= max(8, 0.75 * len(ids)) else None


def choose_bottom(hand_ids, deck, on_play, cut=0.5):
    """Indices of hand cards to bottom, or None if the deck has no data.
    Cards without data are kept."""
    if deck not in load():
        return None
    back = []
    for i, cid in enumerate(hand_ids):
        s = keep_score(deck, cid, on_play)
        if s is not None and s < cut:
            back.append(i)
    return back


# --------------------------------------------------------------- whole-hand version
def card_value(deck, cid, on_play):
    """How much real players like this card in an opener, centred on 0 (keep rate - 50% + win-rate gap)."""
    s = keep_score(deck, cid, on_play)
    return 0.0 if s is None else s - 0.5


def choose_bottom_hand(hand_ids, library_ids, on_play, deck, model_deck=None, lam=0.5, samples=48, rng=None,
                       margin=0.003, values=None, model=None, extra=None):
    """Score whole hands: for every way to bottom part of the hand (all 128 subsets), draw the
    replacements from the library (same draws for every option) and score each resulting 7 as

        logit(learned hand model's win chance) + lam * sum of duels.ink card values

    The learned model (lorcana/mulligan.py) judges the hand's shape: ink count, early plays, curve,
    big uninkables. duels.ink says which cards real players want. A bottomed card only helps if what
    replaces it is expected to be better, so the cut is relative to this deck, not a fixed 50%.
    values: card values to use instead of the full data (panel_values, for decks with only the panel).
    model: a hand model to use instead of the deck's own (lorcana/matchup.py: averaged over the guessed opponent).
    extra: f(hand ids) -> logits added to each hand's score (lorcana/matchup.py's hand-shape term).
    Returns indices to bottom, or None when the deck has no duels.ink data."""
    import math
    import random
    if values is None and deck not in load():
        return None
    if model is None and model_deck:
        from . import mulligan as M
        if model_deck in M.load_models():
            model = M.HandModel(model_deck)
    rng = rng or random.Random()
    n = len(hand_ids)
    libs = []
    for _ in range(samples):
        lib = list(library_ids)
        rng.shuffle(lib)
        libs.append(lib[:n])
    vals = {}

    def val(c):
        if c not in vals:
            vals[c] = values.get(c, 0.0) if values is not None else card_value(deck, c, on_play)
        return vals[c]

    cache = {}

    def score(h):
        k = tuple(sorted(h))
        if k not in cache:
            v = lam * sum(val(c) for c in k)
            if model:
                p = min(max(model.win_prob(list(k), int(on_play)), 1e-6), 1 - 1e-6)
                v += math.log(p / (1 - p))
            if extra is not None:
                v += extra(k)
            cache[k] = v
        return cache[k]

    keep_v = score(hand_ids)
    best, best_v = [], keep_v
    for mask in range(1, 1 << n):
        back = [i for i in range(n) if mask >> i & 1]
        kept = [hand_ids[i] for i in range(n) if not mask >> i & 1]
        v = sum(score(kept + lib[:len(back)]) for lib in libs) / samples
        if v > best_v:
            best, best_v = back, v
    return best if best_v >= keep_v + margin else []
# ------------------------------------------------------------------ fallback: the public archetype panel
PANEL_PATH = os.path.join(os.path.dirname(__file__), "data", "duels_panel.json")


@lru_cache(maxsize=1)
def _panel():
    with open(PANEL_PATH) as f:
        return json.load(f)["archetypes"]


def panel_bottom(hand_ids, deck_ids, cut=0.5):
    """For decks with no entry in duels_openers.json: indices of hand cards to bottom using the ~15 cards
    per archetype shown on the public duels.ink archetype pages (data/duels_panel.json, read by hand).
    The archetype is the one whose listed cards overlap the decklist most (5+ cards, else None).
    A 2nd copy uses players' keep-both rate. Cards not listed are kept."""
    from collections import Counter
    from .cards import CARDS
    full = lambda c: CARDS[c].name + (" - " + CARDS[c].version if CARDS[c].version else "")
    names = {full(c) for c in set(deck_ids)}
    arch = max(_panel().values(), key=lambda a: len(names & set(a["cards"])))
    if len(names & set(arch["cards"])) < 5:
        return None
    back, seen = [], Counter()
    for i in sorted(range(len(hand_ids)), key=lambda i: CARDS[hand_ids[i]].cost):
        st = arch["cards"].get(full(hand_ids[i]))
        seen[hand_ids[i]] += 1
        if not st:
            continue
        p1 = st.get("keep1", st.get("keep"))
        p = p1 if seen[hand_ids[i]] == 1 else (st["keep2"] / max(p1, .05) if "keep2" in st else .3 * p1) \
            if seen[hand_ids[i]] == 2 else .1
        if p + st.get("delta", 0.0) / 100 < cut:
            back.append(i)
    return sorted(back)


def panel_values(deck_ids):
    """Card values (keep rate - 50% + kept-vs-bottomed gap) from the archetype panel, for decks with no
    full data, keyed by card id; None if no archetype matches. Cards the panel doesn't list are 0."""
    from .cards import CARDS
    full = lambda c: CARDS[c].name + (" - " + CARDS[c].version if CARDS[c].version else "")
    names = {full(c) for c in set(deck_ids)}
    arch = max(_panel().values(), key=lambda a: len(names & set(a["cards"])))
    if len(names & set(arch["cards"])) < 5:
        return None
    out = {}
    for c in set(deck_ids):
        st = arch["cards"].get(full(c))
        if st:
            out[c] = st.get("keep1", st.get("keep")) + st.get("delta", 0.0) / 100 - 0.5
    return out


def keep_prob(deck, cid, on_play, copy=1, deck_ids=None):
    """Share of opening hands in which duels.ink players kept this card (play or draw), or None.
    Full data (duels_openers.json) first, then the archetype panel's keep / keep-both rates."""
    if deck is not None:
        v = load().get(deck, {}).get(cid)
        if v:
            n, kept = (v[1], v[2]) if on_play else (v[7], v[8])
            if n >= MIN_N:
                return kept / n
    if deck_ids:
        from .cards import CARDS
        full = lambda c: CARDS[c].name + (" - " + CARDS[c].version if CARDS[c].version else "")
        names = {full(c) for c in set(deck_ids)}
        arch = max(_panel().values(), key=lambda a: len(names & set(a["cards"])))
        if len(names & set(arch["cards"])) >= 5 and cid in CARDS:
            st = arch["cards"].get(full(cid))
            if st:
                p1 = st.get("keep1", st.get("keep"))
                if copy >= 2 and "keep2" in st:
                    return min(1.0, st["keep2"] / max(p1, .05))
                return p1
    return None


def deck_keep_rate(deck):
    """Share of all opener cards players kept with this deck (the default for cards with no data)."""
    cards = load().get(deck) or {}
    n = sum(v[1] + v[7] for v in cards.values())
    k = sum(v[2] + v[8] for v in cards.values())
    return k / n if n else 0.55


def human_bottom(hand_ids, deck_ids, on_play, rng, temp=1.0):
    """Mulligan like duels.ink players: each card is kept with the probability players keep it (on the play or
    on the draw), so over many hands the AI keeps each card as often as people do, hand to hand varied as
    theirs are. temp < 1 sharpens toward the more common choice (temp 0: keep when players keep it half the
    time or more). Cards with no data use the deck's overall keep rate. Never bottoms all 7: if every card
    came up "bottom", the one players keep most stays. Returns indices to bottom."""
    import math
    from collections import Counter
    deck = deck_key(deck_ids)
    base = deck_keep_rate(deck) if deck else 0.55
    seen = Counter()
    probs = []
    for c in hand_ids:
        seen[c] += 1
        pk = keep_prob(deck, c, on_play, seen[c], deck_ids)
        pk = base if pk is None else min(0.99, max(0.01, pk))
        if temp <= 0:
            pk = 1.0 if pk >= 0.5 else 0.0
        elif temp != 1.0:
            z = math.log(pk / (1 - pk)) / temp
            pk = 1 / (1 + math.exp(-z))
        probs.append(pk)
    back = [i for i, pk in enumerate(probs) if rng.random() >= pk]
    if len(back) == len(hand_ids):
        back.remove(max(back, key=lambda i: probs[i]))
    return back

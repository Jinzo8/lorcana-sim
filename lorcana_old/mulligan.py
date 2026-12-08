"""Learned mulligan: a per-deck win-probability model of the opening hand, fit on keep-7 games.

Model (one per deck, see mulligan/fit.py): logistic regression on features of the 7-card hand
(which cards it holds, inkable count, early plays, curve) plus play/draw and the opponent's deck.
A matchup model is the deck's pooled model nudged toward that matchup's own data.

Deciding a mulligan: for each way to bottom some of the hand (all 128 subsets), sample the cards
that would replace them from the rest of the deck, and average the model's win probability of the
resulting 7. Bottom the subset with the highest average.
"""
import json
import math
import os
import random
from collections import Counter

from .cards import CARDS

WEIGHTS_PATH = os.path.join(os.path.dirname(__file__), "mulligan_weights.json")
DUELS_PATH = os.path.join(os.path.dirname(__file__), "data", "duels_panel.json")
_MODELS = None
_DUELS = None


def _logit(p):
    p = min(0.98, max(0.02, p))
    return math.log(p / (1 - p))


def duels_prior(deck, delta_w=0.1):
    """{def_id: [logit keep 1st copy, logit keep 2nd, logit keep 3rd+]} for the cards real players'
    keep rates are known for (lorcana/data/duels_panel.json, read from the public duels.ink archetype
    pages). delta_w: logit shift per win-rate point that keeping the card is worth on duels.ink."""
    global _DUELS
    if _DUELS is None:
        with open(DUELS_PATH) as f:
            _DUELS = json.load(f)
    by_name = {}
    for k, d in CARDS.items():
        by_name.setdefault(d.name + (" - " + d.version if d.version else ""), []).append(k)
    arch = _DUELS["deck_map"].get(deck)
    if arch is None:
        # a deck not in the map: the archetype whose listed cards overlap its decklist most (5+ cards)
        from .decks import DECKS
        ids = set(DECKS.get(deck, ()))
        hits = {a: sum(bool(ids & set(by_name.get(n, ()))) for n in v["cards"])
                for a, v in _DUELS["archetypes"].items()}
        arch = max(hits, key=hits.get) if hits and max(hits.values()) >= 5 else None
    if arch is None:
        return {}
    out = {}
    for name, st in _DUELS["archetypes"][arch]["cards"].items():
        p1 = st.get("keep1", st.get("keep"))
        # second copy: chance it is kept given the first one is (both-kept rate / one-copy keep rate)
        p2 = st["keep2"] / max(p1, 0.05) if "keep2" in st else 0.3 * p1
        shift = delta_w * st.get("delta", 0.0)
        row = [_logit(p1) + shift, _logit(min(p2, 0.95)) + shift, _logit(0.3 * min(p2, 0.95)) + shift]
        for k in by_name.get(name, ()):
            out[k] = row
    return out


def prior_score(kept_ids, prior):
    """Sum of keep log-odds for the kept cards that have a human keep rate."""
    s = 0.0
    for c, k in Counter(kept_ids).items():
        row = prior.get(c)
        if row:
            s += sum(row[min(j, 2)] for j in range(k))
    return s


def deck_key(def_ids):
    """Name of the known deck (lorcana.decks.DECKS) with exactly this card list, else None."""
    from .decks import DECKS
    c = Counter(def_ids)
    for name, d in DECKS.items():
        if Counter(d) == c:
            return name
    return None


def feature_names(deck_ids):
    cards = sorted(set(deck_ids))
    names = ["bias", "first"]
    names += [f"has:{c}" for c in cards] + [f"extra:{c}" for c in cards]
    names += [f"ink{k}" for k in ("<=3", "4", "6", "7")]          # vs 5 inkables
    names += [f"cheap{k}" for k in ("0", "1", "3", "4+")]          # cost 1-2 plays, vs 2
    names += ["n3", "n5+", "first*cheap", "has_play_by_3", "uninkable_big"]
    return names


def featurize(hand_ids, first, names, index=None):
    """Feature vector (list of floats) for a 7-card hand. first: 1 if this player goes first."""
    index = index or {n: i for i, n in enumerate(names)}
    x = [0.0] * len(names)
    x[0] = 1.0
    x[1] = float(first)
    cnt = Counter(hand_ids)
    for c, k in cnt.items():
        i = index.get(f"has:{c}")
        if i is not None:
            x[i] = 1.0
            x[index[f"extra:{c}"]] = float(min(k, 3) - 1)
    D = [CARDS[c] for c in hand_ids]
    ink = sum(d.inkable for d in D)
    key = "<=3" if ink <= 3 else str(ink) if ink != 5 else None
    if key:
        x[index[f"ink{key}"]] = 1.0
    cheap = sum(d.cost <= 2 for d in D)
    key = "4+" if cheap >= 4 else str(cheap) if cheap != 2 else None
    if key:
        x[index[f"cheap{key}"]] = 1.0
    x[index["n3"]] = float(sum(d.cost == 3 for d in D))
    x[index["n5+"]] = float(sum(d.cost >= 5 for d in D))
    x[index["first*cheap"]] = float(first) * min(cheap, 4)
    x[index["has_play_by_3"]] = float(any(d.cost <= 3 and d.type == "character" for d in D))
    x[index["uninkable_big"]] = float(sum((not d.inkable) and d.cost >= 4 for d in D))
    return x


def load_models():
    global _MODELS
    if _MODELS is None:
        with open(WEIGHTS_PATH) as f:
            _MODELS = json.load(f)
    return _MODELS


def _sig(z):
    return 1.0 / (1.0 + math.exp(-max(-30.0, min(30.0, z))))


class HandModel:
    def __init__(self, deck, opp=None):
        m = load_models()[deck]
        self.names = m["names"]
        self.index = {n: i for i, n in enumerate(self.names)}
        w = m["matchup"].get(opp) if opp else None
        self.w = w if w is not None else m["pooled"]
        # pooled model: average the per-opponent intercepts when the opponent is unknown
        self.b = m["opp_bias"].get(opp, 0.0) if (opp and w is None) else 0.0
        if not opp:
            self.b = sum(m["opp_bias"].values()) / max(1, len(m["opp_bias"]))

    def win_prob(self, hand_ids, first):
        x = featurize(hand_ids, first, self.names, self.index)
        return _sig(self.b + sum(a * b for a, b in zip(self.w, x)))


def _score_bottoms(hand_ids, library_ids, first, deck, opp, samples, rng, lam=0.0):
    """(model, keep-7 win prob, [(avg win prob, bottomed indices)] for every non-empty subset).
    lam > 0 adds lam * (keep log-odds of real duels.ink players) for each kept card with known stats."""
    rng = rng or random.Random()
    model = HandModel(deck, opp)
    n = len(hand_ids)
    # common random draws: the same shuffled libraries score every candidate
    libs = []
    for _ in range(samples):
        lib = list(library_ids)
        rng.shuffle(lib)
        libs.append(lib[:n])
    cache = {}

    def prob(h):
        k = tuple(sorted(h))
        if k not in cache:
            cache[k] = model.win_prob(list(k), first)
        return cache[k]

    prior = duels_prior(deck) if lam else {}
    pri = (lambda kept: lam * prior_score(kept, prior)) if prior else (lambda kept: 0.0)
    keep_v = prob(hand_ids) + pri(hand_ids)
    scored = []
    for mask in range(1, 1 << n):
        back = [i for i in range(n) if mask >> i & 1]
        kept = [hand_ids[i] for i in range(n) if not mask >> i & 1]
        scored.append((sum(prob(kept + lib[:len(back)]) for lib in libs) / samples + pri(kept), back))
    return model, keep_v, scored


def choose_bottom(hand_ids, library_ids, first, deck, opp=None, samples=48, rng=None, margin=0.003, lam=0.0):
    """Indices into hand_ids to bottom. library_ids: the cards left in the deck (order unknown).
    lam: weight of the duels.ink human keep-rate prior (0 = model only)."""
    _, keep_v, scored = _score_bottoms(hand_ids, library_ids, first, deck, opp, samples, rng, lam)
    best, best_v = [], keep_v
    for v, back in scored:
        if v > best_v:
            best, best_v = back, v
    if best_v < keep_v + margin:   # keep the hand unless bottoming clearly helps
        return [], keep_v
    return best, best_v


def explain_bottom(hand_ids, library_ids, first, deck, opp=None, samples=48, rng=None, margin=0.003, top=4):
    """choose_bottom plus what's behind it, for people: the pick, the next-best options, and for each
    card how much putting back just that card changes the estimated win chance.

    Returns {"back", "keep_prob", "best_prob", "options": [{"back", "prob"}...] (best first, includes
    keeping all 7), "solo": [win-prob change from bottoming only card i], "weights": {card: model weight}}.
    """
    model, keep_v, scored = _score_bottoms(hand_ids, library_ids, first, deck, opp, samples, rng)
    best, best_v = [], keep_v
    for v, back in scored:
        if v > best_v:
            best, best_v = back, v
    if best_v < keep_v + margin:
        best, best_v = [], keep_v
    solo = [0.0] * len(hand_ids)
    for v, back in scored:
        if len(back) == 1:
            solo[back[0]] = v - keep_v
    opts = sorted([(keep_v, [])] + scored, key=lambda t: -t[0])
    chosen = [{"back": best, "prob": best_v}]
    for v, back in opts:
        if len(chosen) > top:
            break
        if back != best:
            chosen.append({"back": back, "prob": v})
    weights = {c: model.w[model.index[f"has:{c}"]] for c in set(library_ids) | set(hand_ids)
               if f"has:{c}" in model.index}
    return {"back": best, "keep_prob": keep_v, "best_prob": best_v, "options": chosen, "solo": solo,
            "weights": weights}

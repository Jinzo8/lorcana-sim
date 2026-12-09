"""Matchup-aware mulligans: the opponent's ink colours are shown before the mulligan, and each named bot
(lorcana/bots.py) reacts to them in its own way.

Only the colour pair is revealed, never the list. A bot turns the colours into a guess about the deck the way a
player does: "which meta decks are Amber/Steel?" Every known list (decks.DECKS + decks.EXTRA_DECKS) with exactly
those colours is equally likely, and the guess is that mix. Amber/Emerald stays ambiguous on purpose: it is
either Princess Aggro (avg cost 2.6) or Circle of Life (4.2), as at a real table.

Switching it on: set Game.reveal_colors = True (the class default is False, so every other runner is unchanged).
Game.setup then fills Game.public_colors before anyone mulligans, and a policy reads its opponent's colours with
opp_colors(g, p). A policy only reacts if it has a mull_style (h2h_all.make sets it from the bot's config).

Styles (one per bot, to fit its personality):
  casual   CODY: notices the colours only half the time. When he does, against a fast deck he ships cards that cost
           6+; against a slow deck he keeps one more expensive card.
  steady   MOOO: the textbook adjustment. Against a fast deck ship every 5+ card and, with no cheap sturdy
           character (cost <= 3, willpower >= 3) to block with, dig for one by shipping 4+ cards. Against a slow
           deck keep up to two inkable 5+ cards.
  racer    MATT: thinks in tempo. Against a slow or controlling deck he wants pressure: ship 5+ cards and, without
           two characters costing 3 or less, ship 4+ cards too. Against a fast deck he keeps cheap characters that
           can block (MOOO's dig for a sturdy early character).
  thinker  ZACH: his normal whole-hand search (learned hand model + duels.ink keep rates, ai.duels_hand_mulligan),
           with the learned model's matchup weights averaged over the colour guess where the model has them, plus a
           small hand-shape term for the guessed speed.
"""
from collections import Counter

FAST, SLOW = 2.8, 3.6      # average card cost below FAST = fast deck, at or above SLOW = slow deck


def deck_colors(ids):
    from .cards import card
    cols = set()
    for c in ids:
        cols.update(card(c).colors)
    return frozenset(cols)


def reveal(g):
    """Game.setup hook: both players' colours become public."""
    g.public_colors = [deck_colors([g.c(u).def_id for u in pl.deck + pl.hand]) for pl in g.players]


def opp_colors(g, p):
    pc = getattr(g, "public_colors", None)
    return pc[g.opp(p)] if pc else None


_META = None


def meta():
    """{deck name: (colours, avg cost, character share)} for every known list."""
    global _META
    if _META is None:
        from .cards import card
        from .decks import DECKS, EXTRA_DECKS
        _META = {}
        for k, v in {**DECKS, **EXTRA_DECKS}.items():
            ds = [card(c) for c in v]
            _META[k] = (deck_colors(v), sum(d.cost for d in ds) / len(ds),
                        sum(d.type == "character" for d in ds) / len(ds))
    return _META


def guess(colors):
    """P(deck | colours): uniform over the known lists with exactly these colours ({} if none match)."""
    if not colors:
        return {}
    names = [k for k, (c, _, _) in meta().items() if c == frozenset(colors)]
    return {k: 1.0 / len(names) for k in names}


def profile(colors):
    """What a player reads from the colours: {"speed": fast|normal|slow, "fast": P(fast deck), "slow": P(slow
    deck), "control": P(deck under 60% characters), "avg_cost", "guess"}; None when nothing is known."""
    post = guess(colors)
    if not post:
        return None
    m = meta()
    avg = sum(w * m[k][1] for k, w in post.items())
    pf = sum(w for k, w in post.items() if m[k][1] < FAST)
    ps = sum(w for k, w in post.items() if m[k][1] >= SLOW)
    pc = sum(w for k, w in post.items() if m[k][2] < 0.6)
    speed = "fast" if avg < FAST else "slow" if avg >= SLOW else "normal"
    return {"speed": speed, "fast": pf, "slow": ps, "control": pc, "avg_cost": avg, "guess": post}


def _sturdy_early(d):
    return d.type == "character" and d.cost <= 3 and d.willpower >= 3


def adjust(policy, g, p, hand, back, style):
    """The checklist bots (CODY, MOOO, MATT): change GreedyPolicy.mulligan's pick `back` (uids) for the matchup.
    Returns the new list to bottom, in hand order."""
    prof = profile(opp_colors(g, p))
    if prof is None:
        return back
    D = lambda u: g.c(u).d
    back = set(back)
    speed = prof["speed"]
    if style == "casual":
        import random   # own coin, so CODY's move stream is untouched when he doesn't notice
        if random.Random(f"{p}:{sorted(g.c(u).def_id for u in hand)}").random() < 0.5:
            return [u for u in hand if u in back]   # didn't think about it this time
        if speed == "fast":
            back |= {u for u in hand if D(u).cost >= 6}
        elif speed == "slow":
            big = sorted([u for u in back if D(u).cost >= 5 and D(u).inkable], key=lambda u: D(u).cost)
            back -= set(big[:1])
    elif style == "steady":
        if speed == "fast":
            back |= {u for u in hand if D(u).cost >= 5}
            if not any(_sturdy_early(D(u)) for u in hand if u not in back):
                back |= {u for u in hand if D(u).cost >= 4}
        elif speed == "slow":
            kept_big = [u for u in hand if u not in back and D(u).cost >= 5]
            big = sorted([u for u in back if D(u).cost >= 5 and D(u).inkable], key=lambda u: D(u).cost)
            back -= set(big[:max(0, 2 - len(kept_big))])
    elif style == "racer":
        if speed == "slow" or prof["control"] >= 0.5:
            back |= {u for u in hand if D(u).cost >= 5}
            cheap = [u for u in hand if u not in back and D(u).type == "character" and D(u).cost <= 3]
            if len(cheap) < 2:
                back |= {u for u in hand if D(u).cost >= 4}
        elif speed == "fast":
            if not any(_sturdy_early(D(u)) for u in hand if u not in back):
                back |= {u for u in hand if D(u).cost >= 4}
    return [u for u in hand if u in back]


def shape_bonus(ids, prof, w=0.25):
    """ZACH's hand-shape term, in logits: against a likely fast deck reward cheap sturdy characters (up to 2) and
    penalise 5+ cards; against a likely slow deck reward one inkable 5+ card."""
    from .cards import card
    ds = [card(c) for c in ids]
    early = min(2, sum(_sturdy_early(d) for d in ds))
    big = sum(d.cost >= 5 for d in ds)
    big_ink = min(1, sum(d.cost >= 5 and d.inkable for d in ds))
    return w * (prof["fast"] * (early - big) + prof["slow"] * big_ink)


def mixed_model(model_deck, post):
    """The learned hand model averaged over the colour guess: matchup weights where the model has them, the pooled
    model for any guessed deck it doesn't know. None if the hand model doesn't cover this deck."""
    from . import mulligan as M
    models = M.load_models()
    if not model_deck or model_deck not in models:
        return None
    known = set(models[model_deck]["matchup"])
    parts = Counter()
    for k, w in post.items():
        parts[k if k in known else None] += w
    hm = [(w, M.HandModel(model_deck, k)) for k, w in parts.items()]

    class Mix:
        def win_prob(self, ids, first):
            return sum(w * m.win_prob(ids, first) for w, m in hm)
    return Mix()


def thinker_mulligan(policy, g, p, hand):
    """ZACH: ai.duels_hand_mulligan's whole-hand search, aware of the guessed opponent. None = no colours known."""
    prof = profile(opp_colors(g, p))
    if prof is None:
        return None
    from . import duels_mulligan as DM
    from . import mulligan as M
    me = g.players[p]
    all_ids = [g.c(u).def_id for u in me.deck + hand]
    deck = DM.deck_key(all_ids)
    values = None
    if not deck:
        values = DM.panel_values(all_ids)
    model = mixed_model(M.deck_key(all_ids), prof["guess"])
    back = DM.choose_bottom_hand([g.c(u).def_id for u in hand], [g.c(u).def_id for u in me.deck], g.first == p,
                                 deck, model_deck=M.deck_key(all_ids), lam=policy.duels_lam, rng=policy.rng,
                                 values=values, model=model, extra=lambda ids: shape_bonus(ids, prof))
    if back is None:   # no duels.ink data at all: the normal path decides
        return None
    return [hand[i] for i in back]

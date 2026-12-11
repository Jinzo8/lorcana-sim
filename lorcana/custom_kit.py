"""Small helpers for the hand-written Core card abilities in custom_cards*.py.

Every handler is fn(g, src, p, ctx): src is the card with the ability, p its controller, ctx the trigger
context ("prev" holds the card(s) the trigger is about). Event triggers ("ev:<name>") are emitted by the
engine (see generic.emit); the handler itself checks that the event concerns it.
"""
from .textparse import Ability, parse_body


def A(trigger, effects, name="", text="", **kw):
    if isinstance(trigger, str):
        trigger = (trigger,)
    return Ability(name=name, trigger=trigger, effects=effects, text=text or name, **kw)


def py(fn):
    return ("py", fn)


def E(text):
    """Effects parsed from (rephrased) card text, at import time."""
    effs, part = parse_body(text)
    if part:
        raise ValueError("partial parse: " + text)
    return effs


def T(text):
    """A handler that runs parsed text."""
    effs = E(text)

    def fn(g, src, p, ctx):
        from .generic import run_effects
        run_effects(g, src, p, effs, ctx)
    return fn


def run_text(g, src, p, effs, ctx=None):
    from .generic import run_effects
    run_effects(g, src, p, effs, ctx if ctx is not None else {"prev": []})


def on(trig, fn, name, **kw):
    """Ability on a parsed trigger name ('play', 'quest', 'challenges', 'start', 'end', ...) or an engine
    event 'ev:<name>'."""
    return A(trig, [py(fn)] if callable(fn) else fn, name, **kw)


def act(fn, name, ink=0, exert=False, **cost):
    """Activated ability. cost keys: ink, exert, banish_self, discard, can=fn(g,u), pay=fn(g,u)->value."""
    c = dict(cost)
    if ink:
        c["ink"] = ink
    if exert:
        c["exert"] = True
    return A(("activated",), [py(fn)] if callable(fn) else fn, name, cost=c)


def flag(name, flag_name, cond=None):
    return A(("static",), [("flag", flag_name, cond)], name)


def aflag(name, flag_name, fn):
    """Rule effect on other cards: fn(g, src, u, ctx) -> bool."""
    return A(("static",), [("aflag", flag_name, fn)], name)


def stat(name, key, fn):
    """Continuous stat/keyword bonus: key 'str'/'wp'/'lore'/'kw:<kw>', fn(g, src, u) -> amount for card u."""
    return A(("static",), [("stat_fn", key, fn)], name)


def cond(fn):
    return ("fn", fn)


NOTHING = []      # an ability the sim does not need (e.g. deck-building rules)


# ------------------------------------------------------------------ game helpers
def owner(g, u):
    return g.cr(u).owner


def d(g, u):
    return g.cr(u).d


def chars(g, p, pred=None):
    return [u for u in g.chars(p) if pred is None or pred(u)]


def in_play(g, u):
    return g.cr(u).zone == "play"


def prev(ctx):
    x = ctx.get("prev") or []
    return x[0] if x else None


def mine(g, src, u):
    return u is not None and g.cr(u).owner == g.cr(src).owner


def choose(g, p, opts, kind="debuff", may=False, **info):
    """p chooses one of opts (Ward respected for opposing cards); None if none / declined."""
    from .abilities import choosable
    from .generic import must_choose
    opts = must_choose(g, p, choosable(g, p, [u for u in opts if g.cr(u).zone == "play"]))
    if not opts:
        return None
    x = g.ask(p, kind, opts, may=may, **info)
    if x is None and not may:
        x = opts[0]
    if x is not None and g.ev_ids:
        from .generic import emit
        emit(g, "chosen", {"prev": [x], "player": p, "kind": kind})
    return x


def decide(g, p, kind, opts, default, may=False, **info):
    """A choice a hand-written card used to make by a fixed rule, asked as a typed Decision instead (roadmap step 2).
    `default` is that rule's answer: bots that don't read typed decisions get it without being asked, and the
    greedy bots answer with it too, so play is unchanged while search, the replay check and new bots can see and try
    the other answers. Returns one of opts, or None only when may=True and the answer is to decline."""
    opts = list(opts)
    if not opts:
        return None
    if len(opts) == 1 and not may:
        return opts[0]
    if default is None and not may:
        default = opts[0]
    pref = getattr(g.policies[p], "prefer", None)
    if pref is not None and not may:   # a policy with Game.prefer's hook answers it directly
        x = pref(g, p, kind, opts, default)
        return x if x in opts else default
    x = g.ask(p, kind, opts, may=may, default=default, **info)
    if x is None and not may:
        x = default
    return x


def decide_yes(g, p, kind, default, **info):
    """A yes/no a hand-written card used to answer by a fixed rule (see decide)."""
    dec = getattr(g.policies[p], "decide", None)
    if dec is not None:   # a policy with Game.decide's hook (e.g. the human-game check) answers it directly
        return bool(dec(g, p, kind, bool(default), info))
    return bool(g.ask(p, kind, [True, False], may=False, default=bool(default), **info))


def choose_char(g, p, side="any", pred=None, kind=None, may=False, src=None, other=False):
    pool = g.chars(g.opp(p)) if side == "opp" else g.chars(p) if side == "own" else g.chars(p) + g.chars(g.opp(p))
    pool = [u for u in pool if (pred is None or pred(u)) and not (other and u == src)]
    if kind is None:
        kind = "debuff" if side == "opp" else "buff" if side == "own" else "debuff"
    return choose(g, p, pool, kind, may)


def may(g, p, src, what=None):
    return g.ask(p, "may_effect", [True, False], uid=src, effects=what or []) is not False


def may_pay(g, p, src, n):
    if g.ink_available(p) < n:
        return False
    if g.ask(p, "may_pay", [True, False], amount=n, uid=src) is False:
        return False
    g.pay_ink(p, n)
    return True


def tmp(g, u, key, n=1):
    c = g.c(u)
    c.tmp[key] = c.tmp.get(key, 0) + n


def until(g, u, key, n, p):
    """Effect on u until the start of player p's next turn."""
    g.c(u).mods.append((key, n, p))


def draw(g, p, n=1):
    g.draw(p, n)


def lore(g, p, n=1):
    g.gain_lore(p, n)


def lose(g, p, n=1):
    pl = g.players[p]
    pl.lore = max(0, pl.lore - n)


def ink_top(g, p, exerted=True):
    g.ink_top_of_deck(p, exerted)


def to_ink(g, u, exerted=True):
    g.move(u, "inkwell")
    g.c(u).exerted = exerted


def reveal_top(g, p):
    deck = g.players[p].deck
    return deck[0] if deck else None


def to_hand(g, u):
    from .generic import _leave_play
    if g.cr(u).zone == "play":
        _leave_play(g, u, "hand")
    g.move(u, "hand")


def to_bottom(g, u):
    from .generic import _leave_play
    c = g.cr(u)
    if c.zone == "play":
        _leave_play(g, u, "deck")
    if c.zone != "deck":
        g.move(u, "deck")
    g.put_bottom(c.owner, [u])


def shuffle_into_deck(g, u):
    from .generic import _leave_play
    c = g.cr(u)
    if c.zone == "play":
        _leave_play(g, u, "deck")
    g.move(u, "deck")
    deck = g.players[c.owner].deck
    g.rng.shuffle(deck)


def discard_pick(g, p, pred=None, kind="return_to_hand", may=True, who=None):
    """p picks a card from player who's discard (default p's own) matching pred."""
    who = p if who is None else who
    opts = [u for u in g.players[who].discard if pred is None or pred(g.cr(u).d)]
    if not opts:
        return None
    x = g.ask(p, kind, opts, may=may)
    return x if x is not None else (None if may else opts[0])


def discard_to_hand(g, p, pred=None):
    x = discard_pick(g, p, pred)
    if x is not None:
        g.move(x, "hand")
    return x


def discard_own(g, p, n=1, pred=None):
    """p chooses and discards n cards (matching pred). Returns the discarded cards."""
    out = []
    for _ in range(n):
        hand = [u for u in g.players[p].hand if pred is None or pred(g.cr(u).d)]
        if not hand:
            break
        x = g.ask(p, "discard_own", hand, may=False) or hand[0]
        g.move(x, "discard")
        out.append(x)
    return out


def opp_reveals_discards(g, p, pred):
    """Chosen opponent reveals their hand and discards a card matching pred of p's choice."""
    o = g.opp(p)
    opts = [u for u in g.players[o].hand if pred(g.cr(u).d)]
    g.players[o].known_hand.update(g.players[o].hand)
    if opts:
        x = g.ask(p, "discard_from_opponent", opts) or opts[0]
        g.move(x, "discard")
        return x
    return None


def play_free(g, p, u):
    if u is not None and g.cr(u).zone in ("hand", "discard", "deck", "under", "inkwell"):
        if g.cr(u).zone == "deck":
            g.players[p].deck.remove(u)
            g.c(u).zone = "hand"
            g.players[p].hand.append(u)
        if g.cr(u).zone == "under":
            for x in g.players[p].play:
                if u in g.cr(x).under:
                    g.c(x).under = [y for y in g.cr(x).under if y != u]
            g.c(u).zone = "hand"
            g.players[p].hand.append(u)
        g.play_for_free(p, u)
        return True
    return False


def best_free(g, p, opts, may=True):
    if not opts:
        return None
    return g.ask(p, "play_free", list(opts), may=may)


def ready(g, u):
    if g.cr(u).zone == "play":
        g.c(u).exerted = False


def exert(g, u):
    if g.cr(u).zone == "play" and not g.cr(u).exerted:
        g.c(u).exerted = True
        if g.ev_ids:
            from .generic import emit
            emit(g, "exert", {"prev": [u], "player": g.cr(u).owner})


def cant(g, u, what, until_p=None):
    """u can't 'quest'/'challenge'/'ready'/'be_challenged' this turn (or until p's next turn)."""
    if until_p is None:
        g.c(u).tmp["cant_" + what] = 1
    else:
        g.c(u).mods.append(("cant_" + what, 1, until_p))


def damage(g, u, n, src=None):
    return g.deal_damage(u, n, source=src)


def banish(g, u):
    g.banish(u)


def move_to(g, u, loc, free=True):
    if g.cr(u).zone == "play" and g.cr(loc).zone == "play" and g.cr(u).owner == g.cr(loc).owner:
        g.c(u).at = loc
        if g.ev_ids:
            from .generic import emit
            emit(g, "moved", {"prev": [u], "loc": loc, "player": g.cr(u).owner})


def locations(g, p):
    return [u for u in g.players[p].play if g.cr(u).d.type == "location"]


def items(g, p):
    return [u for u in g.players[p].play if g.cr(u).d.type == "item"]


def best_location(g, p):
    """The location a "move ... to a location" effect uses: asked (default: the one with the most lore)."""
    locs = locations(g, p)
    return decide(g, p, "which_location", locs, max(locs, key=lambda x: g.cr(x).d.lore)) if locs else None


def at(g, u):
    a = g.cr(u).at
    return a if a is not None and a >= 0 and g.cr(a).zone == "play" else None


def here(g, loc):
    return [u for q in (0, 1) for u in g.chars(q) if g.cr(u).at == loc]


def named(dd, name):
    return dd.name == name or name in dd.name.split(" & ")


def has_cls(g, u, cls):
    return g.has_class(u, cls)


def is_type(dd, t):
    if t == "song":
        return bool(dd.song)
    return dd.type == t


def my_turn(g, p):
    return g.active == p


def char_val(g, u):
    from .ai import char_value
    return char_value(g, u)

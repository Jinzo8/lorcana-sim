"""Runs abilities parsed from card text (textparse.py) for cards without hand-written code.

Entry points are called from engine.py / abilities.py:
    on_play, on_quest, on_challenge, on_banished, start_of_turn, end_of_turn, after_play_any,
    activated_actions / use_activated, and the static helpers (stat_bonus, granted, flag, cost_mod).
"""
from .cards import CARDS
from . import decision as _decision
from .textparse import parse_card, STATS

_CACHE = {}


class CardAbilities:
    __slots__ = ("by_trigger", "statics", "activated", "flags", "unparsed")

    def __init__(self, abilities, unparsed):
        self.by_trigger = {}
        self.statics = []
        self.activated = []
        self.flags = {}
        self.unparsed = unparsed
        for a in abilities:
            t = a.trigger[0]
            if t == "static":
                for e in a.effects:
                    if e[0] == "flag":
                        self.flags[e[1]] = e[2] if len(e) > 2 else None
                    else:
                        self.statics.append(e)
            elif t == "activated":
                self.activated.append(a)
            elif t == "play+quest":
                self.by_trigger.setdefault("play", []).append(a)
                self.by_trigger.setdefault("quest", []).append(a)
            else:
                self.by_trigger.setdefault(t, []).append(a)


def abil(def_id):
    """Parsed abilities of a card (None for hand-written cards and vanilla cards)."""
    r = _CACHE.get(def_id, False)
    if r is not False:
        return r
    d = CARDS[def_id]
    from .custom import CUSTOM
    if d.handwritten or not d.abilities:
        r = None
    else:
        ab, bad = parse_card(d)
        if def_id in CUSTOM:
            # hand-written replacements for some ability lines (custom.py), keyed by ability text start
            repl = CUSTOM[def_id]
            ab = [a for a in ab if not any(a.text.startswith(k) for k in repl)]
            bad = [b for b in bad if not any(b.startswith(k) for k in repl)]
            for v in repl.values():
                ab += v if isinstance(v, list) else [v]
        r = CardAbilities(ab, bad)
        if not (r.by_trigger or r.statics or r.activated or r.flags):
            r = None
    _CACHE[def_id] = r
    return r


def card_status(def_id):
    """'hand-written' | 'vanilla' | 'full' | 'partial' | 'stub' and the ability lines not implemented."""
    d = CARDS[def_id]
    if d.handwritten:
        return "hand-written", []
    if not d.abilities:
        return "vanilla", []
    a = abil(def_id)
    if a is None:
        return "stub", list(d.abilities)
    every = [x for t in a.by_trigger.values() for x in t] + a.activated
    missing = list(a.unparsed) + [x.text for x in every if x.partial]
    implemented = bool(every or a.statics or a.flags)
    if not missing:
        return "full", []
    return ("partial" if implemented else "stub"), missing


# cards whose statics/auras can change other cards' numbers: decided per def id
_AURA = {}


def has_aura(def_id):
    v = _AURA.get(def_id)
    if v is None:
        a = abil(def_id)
        v = bool(a and a.statics)
        _AURA[def_id] = v
    return v


# =========================================================================== conditions
def cond_ok(g, src, cond, ctx=None):
    if cond is None:
        return True
    c = g.cr(src)
    p = c.owner
    o = g.opp(p)
    pl = g.players[p]
    k = cond[0]
    if k == "fn":
        return cond[1](g, src, ctx or {})
    if k == "and":
        return cond_ok(g, src, cond[1], ctx) and cond_ok(g, src, cond[2], ctx)
    if k == "not":
        return not cond_ok(g, src, cond[1], ctx)
    if k == "named":
        name, n, other = cond[1], cond[2], cond[3]
        cnt = sum(1 for u in pl.play if (u != src or not other) and _named(g.cr(u).d, name))
        return cnt >= n
    if k == "cls":
        cls, n, other = cond[1], cond[2], cond[3]
        return sum(1 for u in g.chars(p) if (u != src or not other) and g.has_class(u, cls)) >= n
    if k == "count":
        n, other = cond[1], cond[2]
        return sum(1 for u in g.chars(p) if u != src or not other) >= n
    if k == "kw_in_play":
        return any(granted(g, u, cond[1]) for u in g.chars(p))
    if k == "type_in_play":
        n = cond[2] if len(cond) > 2 else 1
        return sum(1 for u in pl.play if g.cr(u).d.type == cond[1]) >= n
    if k == "opp_more_lore":
        return g.players[o].lore > pl.lore
    if k == "opp_more_cards":
        return len(g.players[o].hand) > len(pl.hand)
    if k == "opp_more_ink":
        return len(g.players[o].inkwell) > len(pl.inkwell)
    if k == "hand_max":
        return len(pl.hand) <= cond[1]
    if k == "hand_min":
        return len(pl.hand) >= cond[1]
    if k == "self_exerted":
        return c.exerted
    if k == "self_undamaged":
        return c.damage == 0
    if k == "self_damaged":
        return c.damage > 0
    if k == "self_str_min":
        return g.strength(src) >= cond[1]
    if k == "my_turn":
        return g.active == p
    if k == "opp_turn":
        return g.active != p
    if k == "played_this_turn":
        return g.active == p and pl.played_types.get(cond[1], 0) > (1 if ctx and ctx.get("self_type") == cond[1] else 0)
    if k == "played_cls_this_turn":
        return g.active == p and pl.played_types.get("cls:" + cond[1], 0) > 0
    if k == "has_under":
        return bool(c.under)
    if k == "char_here":
        return any(g.cr(u).at == src for u in g.chars(p))
    if k == "shifted":
        return bool(ctx and ctx.get("shifted"))
    if k == "at_location":
        return c.at is not None and c.at >= 0
    if k == "discarded_min":
        return pl.discarded_turn >= cond[1]
    if k == "underdog":
        return p != g.first and pl.turns_taken <= 1 and g.active == p
    if k == "opp_has":
        return any(_match_simple(g, u, cond[1]) for u in g.chars(o))
    if k == "own_has":
        return any(u != src and _match_simple(g, u, cond[1]) for u in g.chars(p))
    if k == "opp_count":
        return sum(1 for u in g.chars(o) if _match_simple(g, u, cond[1])) >= cond[2]
    if k == "any_in_play":
        f, opp_only = cond[1], cond[2]
        pool = g.chars(o) if opp_only else g.all_chars()
        return any(_match_simple(g, u, f) for u in pool)
    if k == "banished_this_turn":
        if cond[1] is None:
            return g.banished_turn > 0
        return any(_named(CARDS[x], cond[1]) or cond[1] in CARDS[x].classifications for x in g.banished_ids)
    if k == "discard_has":
        typ, cls, n = cond[1], cond[2], cond[3]
        return sum(1 for u in pl.discard if _type_ok(g.cr(u).d, typ) and (cls is None or g.cr(u).d.has_class(cls))) >= n
    if k == "discard_named":
        return any(_named(g.cr(u).d, cond[1]) for u in pl.discard)
    if k == "being_challenged":
        return bool(g.challenge_ctx) and g.challenge_ctx[1] == src
    if k == "opp_lore_max":
        return g.players[o].lore <= cond[1]
    if k == "opp_lore_min":
        return g.players[o].lore >= cond[1]
    if k == "lore_min":
        return pl.lore >= cond[1]
    if k == "ink_min":
        return len(pl.inkwell) >= cond[1]
    if k == "challenged_this_turn":
        return pl.challenged_turn > 0
    if k == "quested_this_turn":
        return pl.quested_turn > 0
    if k == "ink_drop":
        return pl.ink_drops > 0
    if k == "own_under":
        return any(g.cr(u).under for u in pl.play)
    if k == "discard_min":
        return len(pl.discard) >= cond[1]
    if k == "ink_all_exerted":
        return all(g.cr(u).exerted for u in pl.inkwell)
    return False


def _named(d, name):
    return d.name == name or name in d.name.split(" & ") or d.full_name == name


def _type_ok(d, typ):
    if typ in (None, "card"):
        return True
    if typ == "song":
        return d.song
    return d.type == typ


def _match_simple(g, u, f):
    c = g.cr(u)
    if f.get("exerted") and not c.exerted:
        return False
    if f.get("ready") and c.exerted:
        return False
    if f.get("damaged") and c.damage == 0:
        return False
    if f.get("cls") and not any(g.has_class(u, x) for x in f["cls"]):
        return False
    if f.get("stat_min"):
        stat, n = f["stat_min"]
        v = g.strength(u) if stat == "str" else g.willpower(u) if stat == "wp" else g.lore_value(u)
        if v < n:
            return False
    return True


# =========================================================================== targets
def candidates(g, p, spec, src, ctx):
    """Cards matching a target spec, from player p's point of view."""
    sc = spec.get("scope")
    if sc == "self":
        return [src] if g.cr(src).zone == "play" else []
    if sc == "prev":
        return [u for u in ctx.get("prev", []) if g.cr(u).zone == "play"]
    types = spec.get("types") or ("character",)
    side = spec.get("side")
    players = [p] if side == "own" else [g.opp(p)] if side == "opp" else [p, g.opp(p)]
    out = []
    for q in players:
        for u in g.players[q].play:
            c = g.cr(u)
            d = c.d
            if d.type not in types and not ("card" in types):
                continue
            if spec.get("other") and u == src:
                continue
            if spec.get("exerted") and not c.exerted:
                continue
            if spec.get("ready") and c.exerted:
                continue
            if spec.get("damaged") and c.damage == 0:
                continue
            if spec.get("undamaged") and c.damage > 0:
                continue
            if spec.get("cls") and not any(g.has_class(u, x) for x in spec["cls"]):
                continue
            if spec.get("name") and not _named(d, spec["name"]):
                continue
            if "str_max" in spec and g.strength(u) > spec["str_max"]:
                continue
            if "str_min" in spec and g.strength(u) < spec["str_min"]:
                continue
            if "cost_max" in spec and d.cost > spec["cost_max"]:
                continue
            if "cost_min" in spec and d.cost < spec["cost_min"]:
                continue
            if spec.get("kw") and not granted(g, u, spec["kw"]):
                continue
            if spec.get("has_under") and not c.under:
                continue
            if spec.get("here") and c.at != src:
                continue
            out.append(u)
    if sc == "chosen":
        from .abilities import choosable
        out = choosable(g, p, out)
    return out


# polarity of effects for the AI: True = good for the target's controller
_GOOD = {"heal", "ready", "mods+", "grant"}


def must_choose(g, p, opts):
    """'Opponents must choose this character for actions and abilities if able.'"""
    if g.aura_ids and opts:
        forced = [u for u in opts if aura_flag(g, u, "must_choose", p)]
        if forced:
            return forced
    return opts


def pick(g, p, kind, opts, may, n=1, **info):
    """Ask p to pick up to n targets. Returns a list."""
    out = []
    opts = must_choose(g, p, list(opts))
    for i in range(n):
        if not opts:
            break
        x = g.ask(p, kind, opts, may=may or i > 0, max=n - i, **info)
        if x is None:
            if not (may or i > 0) and opts:
                x = opts[0]     # a forced choice left unanswered (strict mode raises in Game.ask instead)
            else:
                break
        out.append(x)
        opts.remove(x)
        if g.ev_ids:
            emit(g, "chosen", {"prev": [x], "player": p, "kind": kind})
    return out


# =========================================================================== effects
def run(g, src, ab, ctx=None):
    """Resolve ability ab of card src."""
    ctx = dict(ctx or {})
    c = g.cr(src)
    p = ctx.get("controller", c.owner)
    ctx.setdefault("prev", [])
    if ab.once:
        key = "once:" + ab.text[:24]
        if key in g.cr(src).used:
            return
        g.c(src).used.add(key)
    if ab.cond is not None and not cond_ok(g, src, ab.cond, ctx):
        return
    cost = ab.cost
    if cost and cost.get("optional"):
        if cost.get("ink"):
            if g.ink_available(p) < cost["ink"] or g.ask(p, "may_pay", [True, False], amount=cost["ink"],
                                                         uid=src, effects=ab.effects, ctx=ctx) is False:
                return
            g.pay_ink(p, cost["ink"])
        if cost.get("discard"):
            hand = g.players[p].hand
            if not hand or g.ask(p, "may_discard_for", [True, False], uid=src, effects=ab.effects, ctx=ctx) is False:
                return
            x = g.ask(p, "discard_own", list(hand), may=False) or hand[0]
            g.move(x, "discard")
    g.log(f"  {g.name(src)}: {ab.name or 'effect'}")
    was = g.resolving
    g.resolving = was + ((src, ab.text),)
    try:
        run_effects(g, src, p, ab.effects, ctx)
    finally:
        g.resolving = was


def run_effects(g, src, p, effects, ctx):
    for e in effects:
        if g.ended:
            return
        _effect(g, src, p, e, ctx)


def _effect(g, src, p, e, ctx):
    was, was_call = g.cur_effect, g.cur_call
    g.cur_effect = e        # Decision.raw_effect / Decision.ir for any choice this effect asks
    g.cur_call = (src, p, e, ctx)   # lets a bot replay this one effect on a copy with each answer (ai search)
    try:
        _effect1(g, src, p, e, ctx)
    finally:
        g.cur_effect, g.cur_call = was, was_call


def _effect1(g, src, p, e, ctx):
    k = e[0]
    o = g.opp(p)
    pl = g.players[p]
    if k == "py":
        e[1](g, src, p, ctx)
    elif k == "unsupported":
        g.log(f"    (not implemented: {e[1]})")
    elif k == "ifelse":
        run_effects(g, src, p, e[2] if cond_ok(g, src, e[1], ctx) else e[3], ctx)
    elif k == "may":
        if g.ask(p, "may_effect", [True, False], uid=src, effects=e[1], ctx=ctx) is False:
            ctx["did"] = False
            return
        ctx["did"] = True
        was = ctx.get("may", False)
        ctx["may"] = True
        run_effects(g, src, p, e[1], ctx)
        ctx["may"] = was
    elif k == "if":
        if cond_ok(g, src, e[1], ctx):
            run_effects(g, src, p, e[2], ctx)
    elif k == "ifdo":
        if ctx.get("did", True):
            run_effects(g, src, p, e[1], ctx)
    elif k == "choose":
        modes = e[1]
        i = g.ask(p, "choose_mode", list(range(len(modes))), may=False, modes=modes, src=src)
        run_effects(g, src, p, modes[i or 0], ctx)
    elif k == "self_to_hand":
        if g.cr(src).zone == "discard":
            g.move(src, "hand")
    elif k == "boost_free":
        opts = [u for u in pl.play if g.cr(u).d.boost is not None]
        if opts and pl.deck:
            x = g.ask(p, "buff", opts, may=True, effect="boost_free")
            if x is not None:
                g.put_under(x)
    elif k == "discard_hand":
        for x in list(pl.hand):
            g.move(x, "discard")
    elif k == "discard_random":
        for _ in range(e[1]):
            if pl.hand:
                g.move(g.rng.choice(pl.hand), "discard")
    elif k == "mill":
        for _ in range(e[1]):
            if pl.deck:
                g.move(pl.deck[0], "discard")
    elif k == "draw":
        who, n = e[1], e[2]
        if who == "each":
            for q in (p, o):
                g.draw(q, n)
        else:
            g.draw(p, n)
    elif k == "lore":
        who, n = e[1], e[2]
        for q in ((p,) if who == "you" else (o,) if who == "opp" else (p, o)):
            if n > 0:
                g.gain_lore(q, n)
            else:
                g.players[q].lore = max(0, g.players[q].lore + n)
        g.state_check()
    elif k == "ink_top":
        g.ink_top_of_deck(p, exerted=e[1])
    elif k == "ink_drop":
        g.get_drop(p, e[2])
        if e[1] == "each":
            g.get_drop(o, e[2])
    elif k == "ink_self":
        if g.cr(src).zone in ("play", "resolving", "discard", "hand"):
            _leave_play(g, src, "inkwell")
            g.move(src, "inkwell")
            g.c(src).exerted = True
    elif k == "ink_from_hand":
        opts = [u for u in pl.hand if e[1] is None or g.cr(u).d.type == e[1]]
        if opts:
            x = g.ask(p, "ink_from_hand", opts, may=True)
            if x is not None:
                g.move(x, "inkwell")
                if len(e) < 3 or e[2]:   # "facedown" alone is ready ink; "facedown and exerted" is exerted
                    g.c(x).exerted = True
    elif k == "ink_target":
        # "put chosen character into their player's inkwell facedown [and exerted]": optional only under "you may"
        kind = "ink_own" if e[1].get("side") == "own" else "debuff"
        for u in _targets(g, p, e[1], src, ctx, kind, effect="ink_target"):
            _leave_play(g, u, "inkwell")
            g.move(u, "inkwell")
            g.c(u).exerted = len(e) < 3 or bool(e[2])
    elif k == "must_quest":
        for u in candidates(g, p, e[1], src, ctx):
            g.c(u).mods.append(("must_quest", 1, p))
    elif k == "discard":
        who, n = e[1], e[2]
        for q in ((o,) if who == "opp" else (p,) if who == "you" else (p, o)):
            for _ in range(n):
                h = g.players[q].hand
                if not h:
                    break
                x = g.ask(q, "discard_own", list(h), may=False) or h[0]
                g.move(x, "discard")
                g.log(f"  P{q} discards {g.name(x)}")
    elif k == "opp_banishes":
        opts = g.chars(o)
        if opts:
            x = g.ask(o, "banish_own", opts, may=False) or min(opts, key=lambda u: g.cr(u).d.cost)
            g.banish(x)
    elif k == "opp_exerts":
        opts = [u for u in g.chars(o) if not g.cr(u).exerted]
        if opts:
            x = g.ask(o, "exert_own", opts, may=False) or opts[0]
            g.c(x).exerted = True
    elif k == "discount":
        if e[2]:    # "the next Princess or Queen character": only a character with one of those classes
            pl.class_discounts.append((e[1], tuple(c.strip() for c in e[2].split(" or "))))
        else:
            pl.discounts.append(e[1])
    elif k == "discount_type":
        pl.type_discounts[e[2]] = pl.type_discounts.get(e[2], 0) + e[1]
    elif k == "look":
        _look(g, p, e[1], e[2], e[3])
    elif k == "look_ink":
        _look_ink(g, p, e[1], e[2])
    elif k == "loot_per":
        n = _count_for_each(g, src, e[1])
        if n > 0:
            _effect1(g, src, p, ("draw", "you", n), ctx)
            _effect1(g, src, p, ("discard", "you", n), ctx)
    elif k == "scry":
        n = e[1]
        top = pl.deck[:n]
        if top:
            keep = g.ask(p, "scry_top", top, may=True)
            rest = [u for u in top if u != keep]
            g.put_bottom(p, rest)
    elif k == "reveal_hand":
        g.players[o].known_hand.update(g.players[o].hand)
    elif k == "from_discard":
        f, n = e[1], e[2]
        for _ in range(n):
            opts = [u for u in pl.discard if _card_ok(g.cr(u).d, f)]
            if not opts:
                break
            x = g.ask(p, "return_to_hand", opts, may=True)
            if x is None:
                break
            g.move(x, "hand")
            g.log(f"  returns {g.name(x)} to hand")
    elif k == "play_free":
        zone, f = e[1], e[2]
        pool = pl.discard if zone == "discard" else pl.hand
        opts = [u for u in pool if u != src and _card_ok(g.cr(u).d, f)]
        if opts:
            x = g.ask(p, "play_from_discard" if zone == "discard" else "play_free", opts, may=True)
            if x is not None:
                g.play_for_free(p, x)
                ctx["prev"] = [x]
    elif k == "damage":
        spec, n = e[1], e[2]
        targets = _targets(g, p, spec, src, ctx, "damage", amount=n, effect="damage")
        for u in targets:
            g.deal_damage(u, n, source=src, ignore_resist=e[3] if len(e) > 3 else False)
        ctx["prev"] = targets
        g.state_check()
    elif k == "put_damage":
        targets = _targets(g, p, e[1], src, ctx, "damage", amount=e[2], effect="put_damage")
        for u in targets:
            g.put_damage(u, e[2])
        ctx["prev"] = targets
        g.state_check()
    elif k == "banish":
        targets = _targets(g, p, e[1], src, ctx, "banish")
        ctx["did"] = bool(targets)
        g.banish_together(targets)
        ctx["prev"] = targets
    elif k == "bounce":
        # "return chosen character of yours to your hand" saves your own character: a choice of its own kind,
        # so the AIs don't treat it as removal aimed at the opponent (Olaf - Helping Hand)
        kind = "bounce_own" if e[1].get("side") == "own" else "bounce"
        targets = _targets(g, p, e[1], src, ctx, kind)
        ctx["did"] = bool(targets)
        for u in targets:
            _leave_play(g, u, "hand")
            g.move(u, "hand")
            g.log(f"  returns {g.name(u)} to hand")
        ctx["prev"] = targets
    elif k == "tuck":
        targets = _targets(g, p, e[1], src, ctx, "banish", effect="tuck")
        for u in targets:
            owner = g.cr(u).owner
            _leave_play(g, u, "deck")
            g.move(u, "deck")
            g.put_bottom(owner, [u])
        ctx["prev"] = targets
    elif k == "heal":
        targets = _targets(g, p, e[1], src, ctx, "heal", amount=e[2])
        healed = 0
        for u in targets:
            before = g.cr(u).damage
            g.heal(u, e[2])
            healed += before - g.cr(u).damage
        ctx["did"] = healed > 0
        ctx["prev"] = targets
    elif k == "exert":
        targets = _targets(g, p, e[1], src, ctx, "debuff", exert=True, effect="exert")
        for u in targets:
            if not g.cr(u).exerted:
                g.c(u).exerted = True
                if g.ev_ids:
                    emit(g, "exert", {"prev": [u], "player": g.cr(u).owner})
        ctx["prev"] = targets
    elif k == "ready":
        targets = _targets(g, p, e[1], src, ctx, "ready_target")
        for u in targets:
            g.c(u).exerted = False
        ctx["prev"] = targets
    elif k == "move_damage":
        a = _targets(g, p, e[1], src, ctx, "heal", amount=e[3], effect="move_damage_from")
        if a:
            n = min(e[3], g.cr(a[0]).damage)
            b = _targets(g, p, e[2], src, ctx, "damage", amount=n, effect="move_damage_to")
            if b and n:
                g.heal(a[0], n)
                g.put_damage(b[0], n)
                g.state_check()
    elif k == "mods":
        spec, changes, dur = e[1], e[2], e[3]
        good = all((ch[0] == "grant" and ch[1] not in ("reckless",)) or (ch[0] == "mod" and ch[2] > 0)
                   for ch in changes)
        targets = _targets(g, p, spec, src, ctx, "buff" if good else "debuff", changes=changes,
                           effect=("mods", tuple(changes), dur), polarity=_decision.changes_polarity(changes))
        for u in targets:
            apply_changes(g, u, changes, dur, p)
        ctx["prev"] = targets
    elif k == "cant":
        targets = _targets(g, p, e[1], src, ctx, "debuff", cant=tuple(e[2]), effect=("cant", tuple(e[2]), e[3]))
        for u in targets:
            for w in e[2]:
                if e[3] == "turn":
                    g.c(u).tmp["cant_" + w] = True
                else:
                    # "during their next turn" / "at the start of their next turn": until the start of p's next turn
                    g.c(u).mods.append(("cant_" + w, 1, p))
        ctx["prev"] = targets


def _targets(g, p, spec, src, ctx, kind, **info):
    opts = candidates(g, p, spec, src, ctx)
    if spec.get("scope") in ("chosen",):
        if spec.get("other") and ctx.get("picked"):
            # "another chosen character": not one already chosen by this ability (Three Arrows)
            opts = [u for u in opts if u not in ctx["picked"]]
        out = pick(g, p, kind, opts, may=bool(spec.get("upto")) or ctx.get("may", False),
                   n=spec.get("upto", 1), **info)
        ctx["picked"] = list(ctx.get("picked", ())) + list(out)
        return out
    return opts


def apply_changes(g, u, changes, dur, p):
    c = g.c(u)
    for ch in changes:
        if ch[0] == "mod":
            key, n = ch[1], ch[2]
        else:
            key, n = "kw:" + ch[1], ch[2]
        if dur == "turn":
            c.tmp[key] = c.tmp.get(key, 0) + n
        else:
            c.mods.append((key, n, p))


def _leave_play(g, u, zone="discard", exerted=True):
    """The cards under u (Shift, Boost) go to the zone u is going to (CR 5.1.1.7: if the top card in a stack
    leaves play, all cards in the stack move to the same zone). zone: discard | hand | deck (bottom) | inkwell."""
    c = g.c(u)
    under, c.under = list(c.under), []
    for x in under:
        g.move(x, zone)
        if zone == "inkwell":
            g.c(x).exerted = exerted


def _card_ok(d, f):
    if not f:
        return True
    alts = f.get("any")
    if alts:
        ok = False
        for a in alts:
            if a["type"] not in (None, "card") and not _type_ok(d, a["type"]):
                continue
            if a["cls"] and not d.has_class(a["cls"]) and not (a["cls"] == "Song" and d.song):
                continue
            if a.get("name") and not _named(d, a["name"]):
                continue
            ok = True
            break
        if not ok:
            return False
    if "cost_max" in f and d.cost > f["cost_max"]:
        return False
    if "cost_min" in f and d.cost < f["cost_min"]:
        return False
    return True


def _look(g, p, n, f, take):
    pl = g.players[p]
    top = pl.deck[:n]
    taken = []
    for _ in range(take):
        opts = [u for u in top if u not in taken and _card_ok(g.cr(u).d, f)]
        if not opts:
            break
        x = g.ask(p, "look_take", opts, allow_none=True)
        if x is None:
            break
        taken.append(x)
    for u in taken:
        g.move(u, "hand")
    g.put_bottom(p, [u for u in top if u not in taken])


def _look_ink(g, p, n, exerted):
    """How Far I'll Go: one of the top n into your hand, the rest into your inkwell facedown."""
    top = g.players[p].deck[:n]
    if not top:
        return
    x = g.ask(p, "look_take", list(top))
    if x is None:
        x = top[0]
    g.move(x, "hand")
    for u in top:
        if u != x:
            g.move(u, "inkwell")
            g.c(u).exerted = exerted


# =========================================================================== events
def has_ev(def_id):
    a = abil(def_id)
    return bool(a and any(k.startswith("ev:") for k in a.by_trigger))


def _bagged(fn):
    """Run an event hook inside a bag scope: the triggers it raises wait in the bag and resolve when it ends."""
    import functools

    @functools.wraps(fn)
    def w(g, *a, **k):
        with bag_scope(g):
            return fn(g, *a, **k)
    return w


def _bagged_late(fn):
    return _bagged(fn)


@_bagged_late
def emit(g, ev, ctx):
    """Engine event (engine.py): run every 'ev:<ev>' ability of cards in play. Custom abilities (custom*.py)
    check in their own code whether the event concerns them."""
    key = "ev:" + ev
    ids = g.ev_ids
    for q in (g.active, 1 - g.active):
        for u in list(g.players[q].play):
            c = g.cards[u]
            if c.def_id in ids and c.zone == "play":
                for ab in abil(c.def_id).by_trigger.get(key, ()):
                    if len(ab.trigger) < 2 or _ev_ok(g, u, ab.trigger[1], ctx):
                        trigger(g, u, ab, ctx)


def _ev_ok(g, u, who, ctx):
    """Filter of a parsed event trigger: "self" (the event is about this card), "here" (a character moved to this
    location), "own" / "opp" (the event's player, or the controller of the card it is about)."""
    prev = ctx.get("prev") or []
    if who == "self":
        return u in prev
    if who == "here":
        return ctx.get("loc") == u
    owner = g.cr(u).owner
    pl = ctx.get("player")
    if pl is None and prev:
        pl = g.cr(prev[0]).owner
    if who == "own":
        return pl == owner
    if who == "opp":
        return pl is not None and pl != owner
    return True


def aura_flag(g, u, name, ctx=None):
    """Continuous rule effects from cards in play: statics ("aflag", name, fn(g, src, u, ctx) -> bool)."""
    if not g.aura_ids:
        return False
    cards = g.cards
    for q in (0, 1):
        for s in g.players[q].play:
            sd = cards[s].def_id
            if sd in g.aura_ids:
                for st in abil(sd).statics:
                    if st[0] == "aflag" and st[1] == name and st[2](g, s, u, ctx):
                        return True
    return False


# =========================================================================== the bag
# Triggered abilities raised by one event wait in the bag (CR 6.2.3) and are resolved after it: the active player
# resolves all of theirs first, choosing the order when they have more than one (Decision kind "order"), then the
# other player. Triggers raised while the bag resolves join it, so the active player again picks among everything
# waiting. "If" conditions are checked when an ability resolves (run -> cond_ok), and a game state check follows
# every resolution (CR 1.8). Actions and activated abilities resolve at once; only these trigger hooks use the bag.
# Hand-written cards in abilities.py fire their own triggers outside the bag.

class BagEntry:
    __slots__ = ("id", "controller", "source", "ability", "ctx", "state")

    def __init__(self, id, controller, source, ability, ctx, state):
        self.id, self.controller, self.source, self.ability, self.ctx, self.state = \
            id, controller, source, ability, ctx, state

    def __repr__(self):
        return f"BagEntry({self.id}, P{self.controller}, {self.source}, {self.ability.name or self.ability.text[:20]!r})"


# engine globals an ability may read when it resolves; kept as they were when it triggered
_BAG_STATE = ("banish_info", "challenge_ctx", "banish_batch", "singers")


def trigger(g, u, ab, ctx=None):
    """A triggered ability of card u: into the bag while one is open, else resolved at once."""
    bag = g.bag
    if bag is None:
        run(g, u, ab, ctx)
        return
    ctx = dict(ctx or {})
    p = ctx.get("controller", g.cr(u).owner)
    g.bag_seq += 1
    bag.append(BagEntry(g.bag_seq, p, u, ab, ctx, tuple(getattr(g, k, None) for k in _BAG_STATE)))


class bag_scope:
    """`with bag_scope(g):` collects the triggers an event raises, and resolves them when the outermost scope
    closes."""
    __slots__ = ("g", "outer")

    def __init__(self, g):
        self.g = g

    def __enter__(self):
        g = self.g
        self.outer = g.bag is None
        if self.outer:
            g.bag = []
        return g.bag

    def __exit__(self, et, ev, tb):
        if not self.outer:
            return False
        g = self.g
        try:
            if et is None:
                resolve_bag(g)
        finally:
            g.bag = None
        return False


def resolve_bag(g):
    bag = g.bag
    while bag and not g.ended:
        a = g.active
        mine = [e for e in bag if e.controller == a]
        group = mine or [e for e in bag if e.controller != a]
        if len(group) > 1:
            p = group[0].controller
            # default: the order the engine raised them in (what the sim always did)
            e = g.ask(p, "order", group, may=False, default=group[0], src=None)
            if e not in group:
                e = group[0]
        else:
            e = group[0]
        bag.remove(e)
        _resolve_entry(g, e)


def _resolve_entry(g, e):
    if e.source not in g.cards:
        return
    saved = tuple(getattr(g, k, None) for k in _BAG_STATE)
    for k, v in zip(_BAG_STATE, e.state):
        setattr(g, k, v)
    try:
        run(g, e.source, e.ability, e.ctx)
    finally:
        for k, v in zip(_BAG_STATE, saved):
            setattr(g, k, v)
    if not g.ended:
        g.state_check()


# =========================================================================== hooks
def fire(g, uid, trig, ctx=None):
    a = abil(g.cr(uid).def_id)
    if a is None:
        return
    with bag_scope(g):
        for ab in a.by_trigger.get(trig, ()):
            trigger(g, uid, ab, ctx)


@_bagged
def on_play(g, uid, shifted=False):
    d = g.cr(uid).d
    a = abil(d.id)
    if a is not None:
        if d.type == "action":
            for ab in a.by_trigger.get("action", ()):
                run(g, uid, ab, {"self_type": "song" if d.song else "action"})   # an action resolves at once
        else:
            for ab in a.by_trigger.get("play", ()):
                trigger(g, uid, ab, {"shifted": shifted, "self_type": d.type})


@_bagged
def after_play_any(g, uid):
    """'Whenever you play a ...' triggers on the player's other cards."""
    c = g.cr(uid)
    p = c.owner
    d = c.d
    for u in list(g.players[g.opp(p)].play):
        a = abil(g.cr(u).def_id)
        if a is not None:
            for ab in a.by_trigger.get("opp_play", ()):
                if _type_ok(d, ab.trigger[1]):
                    trigger(g, u, ab, {"played": uid})
    for u in list(g.players[p].play):
        if u == uid:
            continue
        a = abil(g.cr(u).def_id)
        if a is None:
            continue
        for ab in a.by_trigger.get("you_play", ()):
            _, typ, cls, other = ab.trigger
            if not _type_ok(d, typ):
                continue
            if cls and not d.has_class(cls):
                continue
            trigger(g, u, ab, {"prev": [uid] if g.cr(uid).zone == "play" else [], "played": uid})


@_bagged
def on_quest(g, uid):
    fire(g, uid, "quest")
    on_quest_here(g, uid)
    p = g.cr(uid).owner
    for u in list(g.players[p].play):
        a = abil(g.cr(u).def_id)
        if a is None:
            continue
        for ab in a.by_trigger.get("your_quests", ()):
            _, cls, other = ab.trigger
            if other and u == uid:
                continue
            if cls and not g.has_class(uid, cls):
                continue
            trigger(g, u, ab, {"prev": [uid]})


@_bagged
def _fire_others(g, p, trig, subject, ctx, check=None):
    for u in list(g.players[p].play):
        a = abil(g.cr(u).def_id)
        if a is None:
            continue
        for ab in a.by_trigger.get(trig, ()):
            if check is not None and not check(u, ab):
                continue
            trigger(g, u, ab, dict(ctx))


def _cls_ok(g, subject):
    return lambda u, ab: (len(ab.trigger) < 2 or not ab.trigger[1] or g.has_class(subject, ab.trigger[1]))


@_bagged
def on_challenge(g, att, dfn):
    fire(g, att, "challenges", {"prev": [dfn]})
    _fire_others(g, g.cr(att).owner, "your_challenges", att, {"prev": [dfn]}, _cls_ok(g, att))
    fire(g, dfn, "challenged", {"prev": [att]})


@_bagged
def on_boost(g, uid):
    """A card was put under uid."""
    fire(g, uid, "boosted")
    _fire_others(g, g.cr(uid).owner, "you_boost", uid, {"prev": [uid]})


@_bagged
def on_quest_here(g, uid):
    loc = g.cr(uid).at
    if loc is not None and loc >= 0 and g.cr(loc).zone == "play":
        fire(g, loc, "here_quests", {"prev": [uid]})


@_bagged
def on_banished(g, uid, in_challenge, by=None):
    """uid has just been banished (it is in the discard now)."""
    c = g.cr(uid)
    a = abil(c.def_id)
    if a is not None:
        for ab in a.by_trigger.get("banished", ()):
            trigger(g, uid, ab, {"controller": c.owner})
        if in_challenge:
            for ab in a.by_trigger.get("banished_challenge", ()):
                trigger(g, uid, ab, {"controller": c.owner})
            # "when this character is challenged and banished": only as the defender
            cc = g.challenge_ctx
            if cc is not None and cc[1] == uid:
                for ab in a.by_trigger.get("banished_challenged", ()):
                    trigger(g, uid, ab, {"controller": c.owner})
    # the challenger still "banishes another character" when it is banished by the same damage
    if in_challenge and by is not None and (g.cr(by).zone == "play" or by in g.banish_batch):
        fire(g, by, "banishes", {"prev": [uid]})
        _fire_others(g, g.cr(by).owner, "your_banishes", by, {"prev": [uid]}, _cls_ok(g, by))
    if c.d.type == "character":
        _fire_others(g, g.opp(c.owner), "opp_banished", uid, {"prev": [uid]})
        for q in (c.owner, g.opp(c.owner)):
            _fire_others(g, q, "any_banished", uid, {"prev": [uid]})
        if in_challenge:
            _fire_others(g, c.owner, "your_banished_ch", uid, {"prev": [uid]},
                         lambda u, ab: u != uid and (not ab.trigger[1] or c.d.has_class(ab.trigger[1])))
        your_banished(g, uid)
        if in_challenge:
            for u in list(g.players[g.opp(c.owner)].play):
                a2 = abil(g.cr(u).def_id)
                if a2 is not None:
                    for ab in a2.by_trigger.get("opp_banished_challenge", ()):
                        trigger(g, u, ab, {"prev": [uid]})


def sees_own_banish(ab):
    """Does this "whenever one of your characters is banished" ability also trigger for its own card? Yes unless
    it says "your other characters". tests/test_engine_audit.py lists every such card with its answer."""
    return " other " not in f" {ab.text.lower()} "


@_bagged
def your_banished(g, uid):
    """Character uid was just banished: run its owner's "whenever one of your characters is banished" abilities.
    Called for every banished character, also hand-written ones (on_banished only runs for those in a challenge)."""
    c = g.cr(uid)
    for u in list(g.players[c.owner].play):
        a2 = abil(g.cr(u).def_id)
        if a2 is not None:
            for ab in a2.by_trigger.get("your_banished", ()):
                trigger(g, u, ab, {"prev": [uid]})
    # an ability that triggers as its card leaves play sees its own event: "whenever one of your characters is
    # banished" (not "other") triggers for the card itself, and for the other characters banished in the same
    # event (Belle - Snowfield Strategist under The Leviathan); those still in play were covered above
    batch = getattr(g, "banish_batch", ())
    gone = [x for x in batch if x != uid] if uid in batch else []
    for u in [uid] + gone:
        x = g.cr(u)
        if x.owner != c.owner or x.zone == "play":
            continue
        a2 = abil(x.def_id)
        if a2 is not None:
            for ab in a2.by_trigger.get("your_banished", ()):
                if sees_own_banish(ab):
                    trigger(g, u, ab, {"prev": [uid]})


@_bagged
def start_of_turn(g, p):
    for u in list(g.players[p].play):
        fire(g, u, "start")


@_bagged
def end_of_turn(g, p):
    """'At the end of your turn' triggers of p's cards, with a game state check after each one resolves
    (a character the first trigger leaves with lethal damage is banished before the next trigger chooses)."""
    for u in list(g.players[p].play):
        if g.cr(u).zone != "play":
            continue
        fire(g, u, "end")
        g.state_check()


def activated_actions(g, p):
    acts = []
    ink = g.ink_available(p)
    for u in g.players[p].play:
        c = g.cr(u)
        a = abil(c.def_id)
        if a is None or not a.activated:
            continue
        for i, ab in enumerate(a.activated):
            cost = ab.cost
            if cost.get("other_exert"):
                if not _users(g, u, cost["other_exert"]):
                    continue
            elif cost.get("exert"):
                if c.exerted:
                    continue
                if c.d.type == "character" and not g.is_dry(u):
                    continue
            if cost.get("ink", 0) > ink:
                continue
            if cost.get("discard") and not g.players[p].hand:
                continue
            if cost.get("needs_char") and not g.chars(p):
                continue
            if cost.get("can") and not cost["can"](g, u):
                continue
            if ab.once and ("once:" + ab.text[:24]) in c.used:
                continue
            if not cost.get("exert") and not cost.get("other_exert") and not cost.get("ink") and ("act%d" % i) in c.used:
                continue   # free abilities with no exert: once per turn to keep the search finite
            if cost.get("ink") and c.tmp.get("acts%d" % i, 0) >= 4:
                continue   # ink-cost abilities repeat while ink lasts, as the rules allow (cap 4 a turn, a safety net)
            acts.append(("gen_ability", u, i))
    return acts


def _users(g, src, pred):
    """Ready, dry characters that may use a '{E} - ...' ability granted by src."""
    p = g.cr(src).owner
    return [x for x in g.players[p].play if not g.cr(x).exerted and g.cr(x).d.type in ("character", "item")
            and (g.cr(x).d.type != "character" or g.is_dry(x)) and pred(g, src, x)]


def use_activated(g, act):
    _, u, i = act
    c = g.c(u)
    p = c.owner
    ab = abil(c.def_id).activated[i]
    cost = ab.cost
    user = None
    if cost.get("other_exert"):
        users = _users(g, u, cost["other_exert"])
        user = g.ask(p, "exert_own", users, may=False) or users[0]
        g.c(user).exerted = True
    elif cost.get("exert"):
        c.exerted = True
    else:
        c.used.add("act%d" % i)
    if cost.get("ink"):
        g.pay_ink(p, cost["ink"])
        c.tmp["acts%d" % i] = c.tmp.get("acts%d" % i, 0) + 1
    if cost.get("discard"):
        hand = g.players[p].hand
        x = g.ask(p, "discard_own", list(hand), may=False) or hand[0]
        g.move(x, "discard")
    ctx = {"controller": p, "user": user}
    if cost.get("pay"):
        ctx["paid"] = cost["pay"](g, u)
    g.log(f"{g.name(u)}: {ab.name or 'ability'}")
    if cost.get("banish_self"):
        g.banish(u)
    run(g, u, ab, ctx)


# =========================================================================== statics
def _who_ok(g, src, who, u):
    sc = who.get("scope")
    if sc == "self":
        return u == src
    s = g.cr(src)
    c = g.cr(u)
    side = who.get("side")
    if side == "own" and c.owner != s.owner:
        return False
    if side == "opp" and c.owner == s.owner:
        return False
    if who.get("other") and u == src:
        return False
    types = who.get("types") or ("character",)
    if c.d.type not in types:
        return False
    if who.get("here") and c.at != src:
        return False
    if who.get("cls") and not any(c.d.has_class(x) for x in who["cls"]):
        return False
    if who.get("exerted") and not c.exerted:
        return False
    if who.get("damaged") and c.damage == 0:
        return False
    if who.get("name") and not _named(c.d, who["name"]):
        return False
    if "str_min" in who and g.strength(u) < who["str_min"]:
        return False   # Donald Duck - Ruby Champion: "with 7 {S} or more"
    return True


def static_total(g, u, key):
    """Sum of static (aura) bonuses for card u: key is 'str'/'wp'/'lore' or 'kw:<keyword>'."""
    if not g.aura_ids:
        return 0
    total = 0
    cards = g.cards
    for q in (0, 1):
        for s in g.players[q].play:
            sd = cards[s].def_id
            if sd not in g.aura_ids:
                continue
            for st in abil(sd).statics:
                if st[0] == "aura":
                    who, changes, cond = st[1], st[2], st[3]
                    hit = None
                    for ch in changes:
                        k = ch[1] if ch[0] == "mod" else "kw:" + ch[1]
                        if k == key:
                            hit = ch[2]
                            break
                    if hit is None or not _who_ok(g, s, who, u):
                        continue
                    if cond is not None and not cond_ok(g, s, cond):
                        continue
                    total += hit
                elif st[0] == "stat_fn":
                    if st[1] == key:
                        total += st[2](g, s, u)
                elif st[0] == "aura_per" and s == u and st[2] == key:
                    if st[5] is not None and not cond_ok(g, s, st[5]):
                        continue
                    total += st[3] * _count_for_each(g, s, st[4])
    return total


def _count_for_each(g, s, what):
    c = g.cr(s)
    p = c.owner
    w = what.rstrip(".")
    if w.startswith("card under"):
        return len(c.under)
    if w.startswith("other character you have in play"):
        return len(g.chars(p)) - 1
    if w.startswith("character you have in play"):
        return len(g.chars(p))
    if w.startswith("damage on"):
        return c.damage
    if w.startswith("card in your hand"):
        return len(g.players[p].hand)
    if w.startswith("item you have in play"):
        return sum(1 for u in g.players[p].play if g.cr(u).d.type == "item")
    if w.startswith("location you have in play"):
        return sum(1 for u in g.players[p].play if g.cr(u).d.type == "location")
    if w.startswith("opposing character"):
        return len(g.chars(g.opp(p)))
    if w.startswith("card in opponents' hands"):
        return len(g.players[g.opp(p)].hand)
    if w.startswith("card in your discard"):
        return len(g.players[p].discard)
    if w.startswith("exerted character you have in play"):
        return sum(1 for u in g.chars(p) if g.cr(u).exerted)
    return 0


def temp_total(c, key):
    n = c.tmp.get(key, 0) if c.tmp else 0
    if c.mods:
        n += sum(m[1] for m in c.mods if m[0] == key)
    return n


def granted(g, u, kw):
    """Does u currently have keyword kw (lower case) from its card, a temporary effect, or an aura?"""
    c = g.cr(u)
    d = c.d
    base = getattr(d, kw, None)
    if base:
        return True
    if temp_total(c, "kw:" + kw) > 0:
        return True
    return static_total(g, u, "kw:" + kw) > 0


def flag(g, u, name):
    """Static flags like 'cant_challenge' from the card's own text, or temporary 'cant_*' effects."""
    c = g.cr(u)
    if c.tmp and c.tmp.get(name):
        return True
    if c.mods and any(m[0] == name for m in c.mods):
        return True
    a = abil(c.def_id)
    if a is not None and name in a.flags:
        if name == "cant_ready" and g.aura_ids and any(x.startswith("STONE BY DAY") for x in c.d.abilities) \
                and aura_flag(g, u, "no_stone"):
            return False
        cond = a.flags[name]
        return cond is None or not isinstance(cond, tuple) or cond_ok(g, u, cond)
    return False


def play_ok(g, p, u):
    """Play restrictions: statics ("play_if", fn(g, u, p)) on the card, ("cant_play" aura flags) of cards in play."""
    a = abil(g.cr(u).def_id)
    if a is not None:
        for st in a.statics:
            if st[0] == "play_if" and not st[1](g, u, p):
                return False
    return not aura_flag(g, u, "cant_play", p)


def shift_cost(g, u, base):
    """Shift cost of u in hand: statics ("shift_fn", fn(g, u, base) -> cost or None) on u itself."""
    a = abil(g.cr(u).def_id)
    if a is not None:
        for st in a.statics:
            if st[0] == "shift_fn":
                return st[1](g, u, base)
    return base


def move_mod(g, u, loc):
    """Change to the ink cost of moving u to loc: statics ("move_fn", fn(g, src, u, loc) -> change)."""
    n = 0
    cards = g.cards
    for q in (0, 1):
        for s in g.players[q].play:
            sd = cards[s].def_id
            if sd in g.aura_ids:
                for st in abil(sd).statics:
                    if st[0] == "move_fn":
                        n += st[1](g, s, u, loc)
    return n


def cost_mod(g, p, uid):
    a = abil(g.cr(uid).def_id)
    n = 0
    if g.aura_ids:
        # cost changes from other cards in play: statics ("cost_fn", fn(g, src, uid, p) -> change)
        cards = g.cards
        for q in (0, 1):
            for s in g.players[q].play:
                sd = cards[s].def_id
                if sd in g.aura_ids:
                    for st in abil(sd).statics:
                        if st[0] == "cost_fn":
                            n += st[1](g, s, uid, p)
    if a is not None:
        for st in a.statics:
            if st[0] == "cost" and (st[2] is None or cond_ok(g, uid, st[2])):
                n -= st[1]
            elif st[0] == "cost_self":
                n += st[1](g, uid, p)
            elif st[0] == "cost_per":
                where, typ, cls = st[2]
                pl = g.players[p]
                pool = pl.discard if where == "discard" else pl.play
                if cls in ("action", "item", "character", "location"):
                    # "each action card" / "each item card": parsed as class of a "card" (Olaf, Stegmutt).
                    # As a class it never matched, so Olaf always cost 9 and Stegmutt 8.
                    typ, cls = cls, None
                cnt = sum(1 for u in pool if _type_ok(g.cr(u).d, typ) and (cls is None or g.cr(u).d.has_class(cls)))
                n -= st[1] * cnt
    return n

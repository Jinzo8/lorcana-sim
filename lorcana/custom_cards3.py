"""Hand-written abilities, Core sets 11-12. See custom_kit.py for the helpers."""
from .custom_kit import (A, decide, decide_yes, on, act, flag, aflag, stat, cond, NOTHING, prev, choose, choose_char, may,
                         may_pay, tmp, until, draw, lore, lose, ink_top, to_ink, reveal_top, to_hand, to_bottom,
                         shuffle_into_deck, discard_pick, discard_to_hand, discard_own, play_free, best_free, ready,
                         exert, cant, damage, banish, move_to, locations, items, at, here, named, my_turn, char_val)


def _scry1(g, s, p, ctx):
    top = reveal_top(g, p)
    if top is not None and g.cr(top).d.cost > len(g.players[p].inkwell) + 2:
        to_bottom(g, top)


def _fx(g, p, name):
    return (p, name) in g.turn_fx


def _own_char_healed(g, s, p, ctx):
    u = prev(ctx)
    return u is not None and g.cr(u).owner == p and g.cr(u).d.type == "character"


def _paid_le2(g, p, ctx):
    return ctx.get("player") == p and ctx.get("cost", 99) <= 2


def _item_banished_my_turn(g, p, ctx):
    u = prev(ctx)
    return u is not None and my_turn(g, p) and g.cr(u).d.type == "item"


# 11-159 Mickey Mouse - Bob Cratchit
def _giving_heart(g, s, p, ctx):
    bi = g.banish_info
    if not bi or bi[0] != s or not bi[1]:
        return
    opts = [u for u in g.players[p].play if u != s]
    if not opts:
        return
    t = decide(g, p, "pick_own", opts, max(opts, key=lambda u: (g.cr(u).d.type == "character", g.cr(u).d.cost)),
               uid=s, effect="put_under")
    for x in bi[1]:
        if g.cr(x).zone == "discard":
            g.players[p].discard.remove(x)
            g.c(x).zone = "under"
            g.c(t).under.append(x)


# 11-160 Scrooge McDuck - Miserly Ebenezer
def _bah_humbug(g, s, p, ctx):
    if ctx.get("player") == p and my_turn(g, p):
        t = choose_char(g, p, "opp")
        if t is not None:
            tmp(g, t, "str", -1)


# 11-161 Chief Tui - Weaving a Tale
def _and_then(g, s, p, ctx):
    if ctx.get("player") == p and my_turn(g, p) and "once:andthen" not in g.cr(s).used:
        g.c(s).used.add("once:andthen")
        _scry1(g, s, p, ctx)


# 11-162 Visiting Christmas Past
def _visiting_past(g, s, p, ctx):
    for u in g.players[p].play:
        under = list(g.cr(u).under)
        if under:
            g.c(u).under = []
            for x in under:
                to_ink(g, x)


# 11-165 Wipe Out!
def _wipe_out(g, s, p, ctx):
    o = g.opp(p)
    opts = [u for u in g.players[o].play if (g.cr(u).d.type == "character" and g.has_bodyguard(u))
            or g.cr(u).d.type == "item"]
    t = choose(g, p, opts, "banish_target")
    if t is not None:
        from .generic import _leave_play
        _leave_play(g, t, "inkwell")
        to_ink(g, t)


# 11-168 Darkwing's Chair Set
def _sudden_spin(g, s, p, ctx):
    t = choose(g, p, [u for u in g.chars(p) if g.cr(u).damage], "heal")
    if t is not None:
        g.heal(t, 4 if named(g.cr(t).d, "Darkwing Duck") else 2)


# 11-177 Launchpad - Trusty Sidekick
def _what_did_you_need(g, s, p, ctx):
    draw(g, p)
    if not any(named(g.cr(u).d, "Darkwing Duck") for u in g.chars(p)):
        discard_own(g, p)


# 11-187 Angela - Night Warrior
def _shadow_power(g, s, p, ctx):
    t = choose_char(g, p, "own", may=True)
    if t is not None:
        until(g, t, "kw:challenger", 2, p)
        until(g, t, "kw:resist", 2, p)


# 11-188 Darkwing Duck - Darkwarrior
def _insta_armor(g, s, p, ctx):
    if _item_banished_my_turn(g, p, ctx):
        until(g, s, "kw:resist", 1, p)


# 11-192 Darkwing Duck - Cool Under Pressure
def _take_that(g, s, p, ctx):
    if not _item_banished_my_turn(g, p, ctx):
        return
    opts = [u for u in g.chars(g.opp(p)) if g.willpower(u) - g.cr(u).damage <= 2 - g.resist(u)]
    if opts and may_pay(g, p, s, 1):
        t = choose(g, p, opts, "damage", amount=2)
        if t is not None:
            damage(g, t, 2, s)


# 11-196 Keep the Ancient Ways
def _keep_ancient_ways(g, s, p, ctx):
    o = g.opp(p)
    g.locks = g.locks + ((o, p, "action"), (o, p, "item"))


# 11-198 Let's Get Dangerous
def _lets_get_dangerous(g, s, p, ctx):
    for q in (p, g.opp(p)):
        g.rng.shuffle(g.players[q].deck)
        top = reveal_top(g, q)
        if top is None:
            continue
        if g.cr(top).d.type == "character":
            play_free(g, q, top)
        else:
            to_bottom(g, top)


# 11-203 Containment Unit
def _got_you_now(g, s, p, ctx):
    t = choose_char(g, p, "opp")
    if t is not None:
        g.c(s).mods.append(("link", t, -9))


def _linked(g, s, u):
    return any(m[0] == "link" and m[1] == u for m in g.cr(s).mods)


def _power_supply(g, s, p, ctx):
    if g.players[p].hand and any(g.cr(m[1]).zone == "play" for m in g.cr(s).mods if m[0] == "link"):
        discard_own(g, p)
    else:
        banish(g, s)


# 11-204 Darkwing Tower - Icy Headquarters
def _evil_vanquished(g, s, p, ctx):
    u = prev(ctx)
    if u is None or not my_turn(g, p) or g.cr(u).owner == p or g.cr(u).d.type != "character":
        return
    if not g.has_class(u, "Villain"):     # The Thunderquack makes opposing characters Villains
        return
    opts = [x for x in here(g, s) if g.cr(x).exerted]
    if opts:
        t = decide(g, p, "ready_target", opts, max(opts, key=lambda x: g.strength(x)), uid=s)
        ready(g, t)
        cant(g, t, "quest")


# 12-2 Monterey Jack - Watchful Ranger
def _birds_eye(g, s, p, ctx):
    top = reveal_top(g, p)
    if top is None:
        return
    if g.cr(top).d.type == "character":
        g.move(top, "hand")
    else:
        to_bottom(g, top)


# 12-21 Woody - Leader of the Toys
def _lets_go_home(g, s, p, ctx):
    top = g.players[p].deck[:4]
    opts = [u for u in top if (g.cr(u).d.type == "character" and g.cr(u).d.has_class("Toy"))
            or (g.cr(u).d.type == "location" and named(g.cr(u).d, "Andy's Room"))]
    x = g.ask(p, "look_take", opts, allow_none=True) if opts else None
    if x is not None:
        g.move(x, "hand")
    for u in top:
        if u != x:
            to_bottom(g, u)


# 12-28 Ranger Team-Up
def _ranger_team_up(g, s, p, ctx):
    t = choose_char(g, p, "own")
    if t is not None:
        tmp(g, t, "str", g.willpower(t))


# 12-31 Metamorphosis
def _metamorphosis(g, s, p, ctx):
    pl = g.players[p]
    best = None
    for u in pl.discard:
        dd = g.cr(u).d
        if dd.type != "character" or dd.shift is None:
            continue
        names = dd.shift_names or tuple(dd.name.split(" & "))
        for t in g.chars(p):
            td = g.cr(t).d
            if dd.shift_any or td.name in names or any(n in td.name.split(" & ") for n in names):
                if best is None or dd.cost > g.cr(best[0]).d.cost:
                    best = (u, t)
    if best is None:
        return
    u, t = best
    g.move(u, "hand")
    g.enter_play(u, shift_onto=t)


# 12-32 When You Need Help, Just Call
def _need_help(g, s, p, ctx):
    if len(g.chars(g.opp(p))) <= len(g.chars(p)):
        return
    opts = [u for u in g.players[p].hand if g.cr(u).d.type == "character" and g.cr(u).d.cost <= 4]
    x = best_free(g, p, opts)
    if x is not None:
        play_free(g, p, x)


# 12-33 Safety Rope
def _grab_hold(g, s, p, ctx):
    x = discard_pick(g, p, lambda dd: dd.type == "character", "play_from_discard", may=True)
    if x is not None:
        g.move(x, "deck")
        deck = g.players[p].deck
        deck.remove(x)
        deck.insert(0, x)


def _pack_it_up(g, s, p, ctx):
    if len(g.players[p].hand) <= 2:
        banish(g, s)
        draw(g, p)


# 12-34 Andy's Room - Home Base
def _only_one_here(g, s, u):
    h = [x for x in g.chars(g.cr(s).owner) if g.cr(x).at == s]
    return len(h) == 1 and h[0] == u


# 12-37 Snow White - Merry as the Morning
def _clarion_call(g, s, p, ctx):
    opts = [u for u in g.chars(p) if u != s and g.has_class(u, "Seven Dwarfs") and g.cr(u).exerted]
    if opts:
        t = decide(g, p, "bounce_own", opts, min(opts, key=lambda u: g.cr(u).d.cost), uid=s)
        to_hand(g, t)
        draw(g, p)


# 12-54 Edna Mode - Fashion Designer
def _no_capes(g, s, p, ctx):
    o = g.opp(p)
    opts = [u for u in items(g, o) if g.cr(u).d.cost <= 2]
    t = choose(g, p, opts, "banish_target", may=True)
    if t is not None:
        to_hand(g, t)
        draw(g, o)


# 12-56 Pepa Madrigal - Calm Before the Storm
def _silver_lining(g, s, p, ctx):
    if _own_char_healed(g, s, p, ctx) and my_turn(g, p) and "once:silver" not in g.cr(s).used:
        g.c(s).used.add("once:silver")
        draw(g, p)


# 12-58 Alma Madrigal - Keeper of the Flame
def _thats_enough(g, s, p, ctx):
    if _own_char_healed(g, s, p, ctx):
        t = choose_char(g, p, "opp", lambda u: not g.cr(u).exerted, may=True)
        if t is not None:
            exert(g, t)


# 12-60 Luisa Madrigal - Confident Climber
def _i_can_take_it(g, s, p, ctx):
    opts = [u for u in g.chars(p) if u != s and g.cr(u).damage]
    if opts:
        t = decide(g, p, "heal", opts, max(opts, key=lambda u: char_val(g, u)), uid=s, effect="move_damage_from")
        g.c(t).damage -= 1
        g.put_damage(s, 1)
    if g.cr(s).damage >= 3:
        t = choose_char(g, p, "opp")
        if t is not None:
            n = g.cr(s).damage
            g.c(s).damage = 0
            g.put_damage(t, n)


def _i_can_take_it_can(g, u):
    # useful when another of ours is damaged, or when Luisa already has 3+ damage (moving "up to 1" can be 0,
    # then all of hers goes to an opposing character), e.g. right after she challenges and survives
    p = g.cr(u).owner
    return (any(g.cr(x).damage for x in g.chars(p) if x != u)
            or (g.cr(u).damage >= 3 and bool(g.chars(g.opp(p)))))


# 12-63 Super Relocation Program
def _super_relocation(g, s, p, ctx):
    opts = g.chars(p)
    if not opts:
        return
    heroes = [u for u in opts if g.has_class(u, "Hero")]
    t = choose(g, p, heroes or opts, "return_to_hand")
    if t is None:
        return
    hero = g.has_class(t, "Hero")
    to_hand(g, t)
    if hero:
        draw(g, p, 2)


# 12-67 DunBroch Family Tapestry
def _mend_the_bond(g, s, p, ctx):
    for q in (p, g.opp(p)):
        pl = g.players[q]
        for u in [x for x in pl.discard if g.cr(x).d.type == "character"]:
            g.move(u, "deck")
        g.rng.shuffle(pl.deck)


# 12-68 Ring of Stones - Place of Legends
def _part_the_veil(g, s, p, ctx):
    if ctx.get("loc") == s and my_turn(g, p) and "once:veil" not in g.cr(s).used:
        g.c(s).used.add("once:veil")
        lore(g, p, 1)


# 12-77 RC - Remote-Controlled Car
def _pay_battery(g, s, p, ctx):
    if g.ink_available(p) >= 1:
        g.pay_ink(p, 1)


# 12-78 Lord MacGuffin - Clever Swordsman
def _wait_for_it(g, s, p, ctx):
    opts = [u for u in g.chars(g.opp(p)) if g.cr(u).damage]
    if not opts or g.cr(s).exerted:
        return
    t = choose(g, p, opts, "damage", may=True, amount=3)
    if t is not None:
        g.c(s).exerted = True
        damage(g, t, 3, s)


# 12-83 Alien - True Believer
def _he_has_been_chosen(g, s, p, ctx):
    if not my_turn(g, p):
        return
    opts = [u for u in g.players[p].discard if u != s and g.cr(u).d.type == "character" and named(g.cr(u).d, "Alien")]
    if opts:
        g.move(opts[0], "hand")


# 12-85 Buzz Lightyear - On the Way
def _secret_mission(g, s, p, ctx):
    u = prev(ctx)
    if _paid_le2(g, p, ctx) and u is not None and g.cr(u).d.type != "character":
        draw(g, p)
        discard_own(g, p)


def _worlds_greatest_toy(g, s, p, ctx):
    u = prev(ctx)
    if _paid_le2(g, p, ctx) and u is not None and g.cr(u).d.type == "character":
        t = choose_char(g, p, "opp", lambda x: g.cr(x).damage > 0)
        if t is not None:
            damage(g, t, 1, s)


# 12-86 Elinor - Renowned Diplomat
def _coordinated_efforts(g, s, p, ctx):
    if sum(1 for u in g.chars(p) if g.cr(u).exerted) < 3:
        return
    t = choose_char(g, p, "opp")
    if t is not None:
        damage(g, t, 1, s)
    lore(g, p, 1)
    draw(g, p)


# 12-89 Merida - Gifted Archer
def _fierce_protection(g, s, p, ctx):
    a = prev(ctx)
    if a is not None and g.cr(a).owner != p and g.cr(s).exerted and g.cr(a).zone == "play":
        damage(g, a, 1, s)


# 12-90 The Queen - Devious Disguise
def _evil_scheme(g, s, p, ctx):
    if g.players[g.opp(p)].lore <= 12:
        draw(g, p)
        lore(g, g.opp(p), 2)


# 12-93 Helga Sinclair - Prepared for Anything
def _combat_training(g, s, p, ctx):
    n = 2 if g.players[p].discarded_turn >= 2 else 1
    t = choose_char(g, p, "opp")
    if t is not None:
        damage(g, t, n, s)


# 12-96 Sabotage
def _sabotage(g, s, p, ctx):
    o = g.opp(p)
    opts = [u for u in g.players[o].play if g.cr(u).d.type in ("item", "location")]
    t = choose(g, p, opts, "banish_target")
    if t is None:
        return
    name = g.cr(t).d.name
    for q in (o, p):
        for u in list(g.players[q].play):
            if g.cr(u).d.type in ("item", "location") and g.cr(u).d.name == name:
                banish(g, u)


# 12-97 The Family Scattered
def _family_scattered(g, s, p, ctx):
    o = g.opp(p)
    mine = sorted(g.chars(o), key=lambda u: char_val(g, u))[:3]
    if not mine:
        return
    # the opponent returns the best of them to hand, the next to the top of the deck, the worst to the bottom
    mine.sort(key=lambda u: -char_val(g, u))
    to_hand(g, mine[0])
    if len(mine) > 1:
        to_bottom(g, mine[-1])
    if len(mine) > 2:
        from .generic import _leave_play
        _leave_play(g, mine[1], "deck")
        g.move(mine[1], "deck")
        deck = g.players[o].deck
        deck.remove(mine[1])
        deck.insert(0, mine[1])


# 12-99 The Claw
def _the_claw(g, s, p, ctx):
    t = choose_char(g, p, "opp", kind="bounce")
    if t is not None:
        to_hand(g, t)


def _claw_pay(g, s):
    p = g.cr(s).owner
    u = decide(g, p, "banish_own", g.chars(p), min(g.chars(p), key=lambda x: char_val(g, x)), uid=s)
    banish(g, u)


# 12-102 Pizza Planet - Spaceport
def _heavily_guarded(g, s, p, ctx):
    t = ctx.get("target")
    if t is not None and g.cr(t).at == s:
        lose(g, g.opp(g.cr(t).owner), 1)


# 12-111 Jingle Joe - Sid's Toy
def _turn_out_the_light(g, s, p, ctx):
    u = prev(ctx)
    if u is None or u == s or not my_turn(g, p) or g.cr(u).owner != p or not g.cr(u).d.has_class("Toy"):
        return
    t = choose_char(g, p, "own")
    if t is not None:
        until(g, t, "kw:evasive", 1, p)


# 12-113 Roller Bob - Sid's Toy
def _time_to_move(g, s, p, ctx):
    opts = [u for u in g.players[p].discard if g.cr(u).d.type == "character"]
    if len(opts) < 2 or not g.chars(g.opp(p)):
        return
    for u in sorted(opts, key=lambda x: g.cr(x).d.cost)[:2]:
        to_bottom(g, u)
    tmp(g, s, "kw:rush", 1)


# 12-114 Hand-in-the-Box - Sid's Toy
def _spring_loaded_pay(g, s, p, ctx):
    if ctx.get("free"):
        return
    opts = [u for u in g.players[p].discard if g.cr(u).d.type == "character" and g.cr(u).d.has_class("Toy")]
    if opts:
        to_bottom(g, decide(g, p, "bottom_from_discard", opts, min(opts, key=lambda x: g.cr(x).d.cost), uid=s))


# 12-119 Babyhead - Leader of Sid's Toys
def _tighten_bolts(g, s, p, ctx):
    if _paid_le2(g, p, ctx):
        t = choose_char(g, p, "own")
        if t is not None:
            tmp(g, t, "str", 2)


# 12-120 Bouncing Ducky - Sid's Toy
def _repurposed(g, s, p, ctx):
    for u in [x for x in g.players[p].discard if g.cr(x).d.type == "character" and g.cr(x).d.has_class("Toy")]:
        to_bottom(g, u)


# 12-121 Jack-Jack Parr - Incredible Potential
def _weird_things(g, s, p, ctx):
    top = reveal_top(g, p)
    if top is None:
        return
    g.move(top, "discard")
    t = g.cr(top).d.type
    if t == "character":
        tmp(g, s, "str", 2)
    elif t in ("action", "item"):
        tmp(g, s, "lore", 2)
    elif t == "location":
        x = choose_char(g, p, "opp")
        if x is not None:
            banish(g, x)


_SELF_MY_TURN = lambda g, s, u, c: u == s and my_turn(g, g.cr(s).owner)


CARDS3 = {
    "11-159": {"HARD WORK": on("quest", lambda g, s, p, c: g.put_under(s), "HARD WORK"),
               "A GIVING HEART": on("banished_challenge", _giving_heart, "A GIVING HEART")},
    "11-160": {"BAH, HUMBUG": on("ev:ink", _bah_humbug, "BAH, HUMBUG")},
    "11-161": {"AND THEN...": on("ev:ink", _and_then, "AND THEN...")},
    "11-162": {"Put any number of cards from under": on("action", _visiting_past, "Visiting Christmas Past")},
    "11-165": {"Put chosen character with Bodyguard": on("action", _wipe_out, "Wipe Out!")},
    "11-168": {"SUDDEN SPIN": act(_sudden_spin, "SUDDEN SPIN", exert=True, banish_self=True,
                                  can=lambda g, u: any(g.cr(x).damage for x in g.chars(g.cr(u).owner)))},
    "11-177": {"WHAT DID YOU NEED?": act(_what_did_you_need, "WHAT DID YOU NEED?", exert=True)},
    "11-179": {"GOOD RIDDANCE": act(lambda g, s, p, c: draw(g, p), "GOOD RIDDANCE", exert=True,
                                    can=lambda g, u: _fx(g, 1 - g.cr(u).owner, "ch_banished"))},
    "11-187": {"SHADOW POWER": on("play", _shadow_power, "SHADOW POWER"),
               "ETERNAL NIGHT": aflag("ETERNAL NIGHT", "no_stone", lambda g, s, u, c: g.cr(u).owner == g.cr(s).owner
                                      and g.cr(u).d.has_class("Gargoyle"))},
    "11-188": {"INSTA-ARMOR": on("ev:banished", _insta_armor, "INSTA-ARMOR")},
    "11-192": {"TAKE THAT!": on("ev:banished", _take_that, "TAKE THAT!"),
               "EVILDOERS BEWARE!": A(("static",), [("flag", "challenge_ready_villain", None)], "EVILDOERS BEWARE!")},
    "11-193": {"DO YOUR WORST": aflag("DO YOUR WORST", "must_choose", lambda g, s, u, chooser: u == s and
                                      chooser is not None and chooser != g.cr(s).owner)},
    "11-196": {"Opponents can't play actions or items": on("action", _keep_ancient_ways, "Keep the Ancient Ways")},
    "11-197": {"Deal 2 damage to chosen opposing": on("action", lambda g, s, p, c: [damage(g, t, 3 if any(
        named(g.cr(u).d, "Darkwing Duck") for u in g.chars(p)) else 2, s) for t in [choose_char(g, p, "opp")] if t is not None],
        "The Terror That Flaps in the Night")},
    "11-198": {"Each player shuffles their deck": on("action", _lets_get_dangerous, "Let's Get Dangerous")},
    "11-202": {"VIGILANTE JUSTICE": aflag("VIGILANTE JUSTICE", "cls:Villain", lambda g, s, u, c: g.cr(u).owner != g.cr(s).owner
                                          and g.cr(u).d.type == "character"),
               "LAY OF THE LAND": act(lambda g, s, p, c: lore(g, p, 1), "LAY OF THE LAND", exert=True,
                                      can=lambda g, u: _fx(g, 0, "ch_banished") or _fx(g, 1, "ch_banished"))},
    "11-203": {"GOT YOU NOW": [on("play", _got_you_now, "GOT YOU NOW"),
                               aflag("GOT YOU NOW", "cant_quest", lambda g, s, u, c: _linked(g, s, u)),
                               aflag("GOT YOU NOW", "cant_challenge", lambda g, s, u, c: _linked(g, s, u))],
               "POWER SUPPLY": on("start", _power_supply, "POWER SUPPLY")},
    "11-204": {"EVIL VANQUISHED": on("ev:banished", _evil_vanquished, "EVIL VANQUISHED")},
    "12-2": {"BIRD'S-EYE VIEW": on("play", _birds_eye, "BIRD'S-EYE VIEW")},
    "12-12": {"BREAK THE TRANCE": flag("BREAK THE TRANCE", "cant_quest", cond(lambda g, s, c: not any(
        g.willpower(u) >= 4 for u in g.chars(g.cr(s).owner))))},
    "12-14": {"THERE YOU ARE!": on("play", lambda g, s, p, c: discard_to_hand(
        g, p, lambda d: d.type == "character" and d.willpower >= 4), "THERE YOU ARE!")},
    "12-16": {"NEW MOTIF": on("play", lambda g, s, p, c: lore(g, p, 1) if _fx(g, p, "healed") else None, "NEW MOTIF")},
    "12-19": {"DO NO WRONG": on("ev:heal", lambda g, s, p, c: lore(g, p, c.get("amount", 0))
                                if _own_char_healed(g, s, p, c) else None, "DO NO WRONG")},
    "12-20": {"YODEL-AY-HEE-HOO!": on("ev:paid", lambda g, s, p, c: [until(g, t, "str", -1, p) for t in
                                      [choose_char(g, p, "opp")] if t is not None] if _paid_le2(g, p, c) else None,
                                      "YODEL-AY-HEE-HOO!")},
    "12-21": {"LET'S GO HOME": on("play", _lets_go_home, "LET'S GO HOME")},
    "12-28": {"Chosen character gets +{S} equal": on("action", _ranger_team_up, "Ranger Team-Up")},
    "12-31": {"Shift a character from your discard": on("action", _metamorphosis, "Metamorphosis")},
    "12-32": {"If an opponent has more characters": on("action", _need_help, "When You Need Help, Just Call")},
    "12-33": {"GRAB HOLD!": on("play", _grab_hold, "GRAB HOLD!"),
              "PACK IT UP": on("end", _pack_it_up, "PACK IT UP")},
    "12-34": {"ANDY'S FAVORITE": [stat("ANDY'S FAVORITE", "wp", lambda g, s, u: 2 if _only_one_here(g, s, u) else 0),
                                  stat("ANDY'S FAVORITE", "lore", lambda g, s, u: 1 if _only_one_here(g, s, u) else 0)]},
    "12-37": {"CLARION CALL": on("quest", _clarion_call, "CLARION CALL")},
    "12-38": {"TONGUE-TIED": A(("static",), [("flag", "cant_sing", None), ("noop",)], "TONGUE-TIED")},
    "12-54": {"NO CAPES!": on("play", _no_capes, "NO CAPES!")},
    "12-56": {"SILVER LINING": on("ev:heal", _silver_lining, "SILVER LINING")},
    "12-57": {"FEROCIOUS ROAR": on("play", lambda g, s, p, c: [exert(g, u) for u in g.chars(p)
                                                               if not named(g.cr(u).d, "Mor'du")], "FEROCIOUS ROAR"),
              "ROOTED BY FEAR": aflag("ROOTED BY FEAR", "cant_ready", lambda g, s, u, c: g.cr(u).owner == g.cr(s).owner
                                      and g.cr(u).d.type == "character" and not named(g.cr(u).d, "Mor'du"))},
    "12-58": {"THAT'S ENOUGH": on("ev:heal", _thats_enough, "THAT'S ENOUGH")},
    "12-60": {"I CAN TAKE IT": act(_i_can_take_it, "I CAN TAKE IT", ink=1,
                                   can=_i_can_take_it_can)},
    "12-61": {"RECORD TIME": A(("static",), [("flag", "quest_fresh", None)], "RECORD TIME")},
    "12-63": {"Return chosen character of yours to your hand. If": on("action", _super_relocation, "Super Relocation Program")},
    "12-67": {"MEND THE BOND": act(_mend_the_bond, "MEND THE BOND", exert=True, banish_self=True,
                                   can=lambda g, u: len([x for x in g.players[g.cr(u).owner].discard
                                                         if g.cr(x).d.type == "character"]) >= 4)},
    "12-68": {"FOLLOW YOUR FATE": A(("static",), [("move_fn", lambda g, s, u, loc: -99 if loc == s and g.cr(u).exerted
                                                   and g.cr(u).owner == g.cr(s).owner else 0)], "FOLLOW YOUR FATE"),
              "PART THE VEIL": on("ev:moved", _part_the_veil, "PART THE VEIL")},
    "12-77": {"LOW BATTERIES": [flag("LOW BATTERIES", "cant_quest", cond(lambda g, s, c: g.ink_available(g.cr(s).owner) < 1)),
                                flag("LOW BATTERIES", "cant_challenge", cond(lambda g, s, c: g.ink_available(g.cr(s).owner) < 1)),
                                on("quest", _pay_battery, "LOW BATTERIES"), on("challenges", _pay_battery, "LOW BATTERIES")]},
    "12-78": {"WAIT FOR IT...": on("play", _wait_for_it, "WAIT FOR IT...")},
    "12-83": {"WE ARE ONE": stat("WE ARE ONE", "str", lambda g, s, u: sum(1 for x in g.chars(g.cr(s).owner) if x != s
                                                                         and g.has_class(x, "Toy")) if u == s else 0),
              "HE HAS BEEN CHOSEN": on("banished", _he_has_been_chosen, "HE HAS BEEN CHOSEN")},
    "12-85": {"SECRET MISSION": on("ev:paid", _secret_mission, "SECRET MISSION"),
              "WORLD'S GREATEST TOY": on("ev:paid", _worlds_greatest_toy, "WORLD'S GREATEST TOY")},
    "12-86": {"COORDINATED EFFORTS": on("end", _coordinated_efforts, "COORDINATED EFFORTS")},
    "12-89": {"FIERCE PROTECTION": on("ev:challenge", _fierce_protection, "FIERCE PROTECTION")},
    "12-90": {"EVIL SCHEME": on("play", _evil_scheme, "EVIL SCHEME")},
    "12-93": {"COMBAT TRAINING": on("quest", _combat_training, "COMBAT TRAINING")},
    "12-96": {"Banish chosen item or location": on("action", _sabotage, "Sabotage")},
    "12-97": {"Chosen opponent chooses 3": on("action", _family_scattered, "The Family Scattered")},
    "12-98": {"MISSING PIECE": A(("static",), [("cost_self", lambda g, u, p: -g.cr(u).d.cost if any(
                  named(CARDS_[x], "Buzz Lightyear") for x in g.banished_ids) else 0)], "MISSING PIECE"),
              "SOME ASSEMBLY REQUIRED": act(lambda g, s, p, c: [g.players[p].type_discounts.__setitem__(
                  t, g.players[p].type_discounts.get(t, 0) + 1) for t in ("action", "item")], "SOME ASSEMBLY REQUIRED",
                  exert=True)},
    "12-99": {"THE CLAW CHOOSES": act(_the_claw, "THE CLAW CHOOSES", ink=2, exert=True, pay=_claw_pay,
                                      can=lambda g, u: bool(g.chars(g.cr(u).owner)) and bool(g.chars(1 - g.cr(u).owner)))},
    "12-102": {"YOU ARE CLEAR TO ENTER": A(("static",), [("move_fn", lambda g, s, u, loc: -99 if loc == s
                                                          and g.has_class(u, "Toy") else 0)], "YOU ARE CLEAR TO ENTER"),
               "HEAVILY GUARDED": on("ev:challenge", _heavily_guarded, "HEAVILY GUARDED")},
    "12-108": {"FASCINATING DISCOVERY": stat("FASCINATING DISCOVERY", "lore", lambda g, s, u: 1 if u == s and my_turn(
        g, g.cr(s).owner) and g.players[g.cr(s).owner].discarded_turn >= 2 else 0)},
    "12-111": {"TURN OUT THE LIGHT": on("ev:banished", _turn_out_the_light, "TURN OUT THE LIGHT")},
    "12-113": {"TIME TO MOVE": on("play", _time_to_move, "TIME TO MOVE")},
    "12-114": {"SPRING-LOADED": [A(("static",), [("cost_self", lambda g, u, p: -g.cr(u).d.cost if any(
        g.cr(x).d.type == "character" and g.cr(x).d.has_class("Toy") for x in g.players[p].discard) else 0)], "SPRING-LOADED"),
        on("play", _spring_loaded_pay, "SPRING-LOADED")]},
    "12-119": {"TIGHTEN THE BOLTS": on("ev:paid", _tighten_bolts, "TIGHTEN THE BOLTS")},
    "12-120": {"REPURPOSED": on("play", _repurposed, "REPURPOSED")},
    "12-121": {"WEIRD THINGS ARE HAPPENING": on("start", _weird_things, "WEIRD THINGS ARE HAPPENING"),
               "• action or item": NOTHING, "• location": NOTHING},
}

from .cards import CARDS as CARDS_  # noqa: E402

"""Hand-written abilities, Core sets 10-11. See custom_kit.py for the helpers."""
from .custom_kit import (A, decide, decide_yes, py, on, act, flag, aflag, stat, cond, NOTHING, prev, choose, choose_char, may,
                         may_pay, tmp, until, draw, lore, lose, ink_top, to_ink, reveal_top, to_hand, to_bottom,
                         shuffle_into_deck, discard_pick, discard_to_hand, discard_own, opp_reveals_discards,
                         play_free, best_free, ready, exert, cant, damage, banish, move_to, locations, items,
                         best_location, at, here, named, my_turn, char_val)


def _scry1(g, s, p, ctx):
    top = reveal_top(g, p)
    if top is not None and g.cr(top).d.cost > len(g.players[p].inkwell) + 2:
        to_bottom(g, top)


def _bottom_from_discard(g, s, p, ctx):
    """'You may put a card from chosen player's discard on the bottom of their deck.'"""
    o = g.opp(p)
    x = discard_pick(g, p, lambda dd: dd.type in ("character", "action"), "keep_card", may=True, who=o)
    if x is not None:
        to_bottom(g, x)


# 10-136 Sleepy Hollow - The Bridge
def _head_for_bridge(g, s, p, ctx):
    u = prev(ctx)
    if u is None or g.players[p].lore < 14:
        return
    banish(g, s)
    lore(g, p, 2)
    if g.cr(u).zone == "play":
        until(g, u, "kw:evasive", 1, p)


# 10-148 Ichabod Crane - Bookish Schoolmaster
def _well_read(g, s, p, ctx):
    if g.players[p].played_types.get("char5"):
        ink_top(g, p)


# 10-155 Cinderella - Dream Come True
def _whatever_you_wish(g, s, p, ctx):
    pl = g.players[p]
    if not pl.played_types.get("cls:Princess") or not pl.hand:
        return
    x = g.ask(p, "ink_from_hand", list(pl.hand), may=True)
    if x is not None:
        to_ink(g, x, exerted=False)
        draw(g, p)


# 10-157 Pluto - Clever Cluefinder
def _on_the_trail(g, s, p, ctx):
    x = discard_pick(g, p, lambda dd: dd.type == "item", "return_to_hand", may=False)
    if x is None:
        return
    if any(g.has_class(u, "Detective") for u in g.chars(p)):
        g.move(x, "hand")
    else:
        g.move(x, "deck")
        deck = g.players[p].deck
        deck.remove(x)
        deck.insert(0, x)


# 10-158 Daisy Duck - Sapphire Champion
def _look_ahead(g, s, p, ctx):
    u = prev(ctx)
    if u is not None and "sapphire" in g.cr(u).d.colors:
        _scry1(g, s, p, ctx)


# 10-163 Might Solve a Mystery
def _might_solve(g, s, p, ctx):
    top = g.players[p].deck[:4]
    taken = []
    for typ in ("character", "item"):
        opts = [u for u in top if g.cr(u).d.type == typ]
        if opts:
            x = g.ask(p, "look_take", opts, allow_none=True)
            if x is not None:
                taken.append(x)
                g.move(x, "hand")
    for u in top:
        if u not in taken:
            to_bottom(g, u)


# 10-164 Sudden Scare
def _sudden_scare(g, s, p, ctx):
    t = choose_char(g, p, "opp")
    if t is None:
        return
    o = g.cr(t).owner
    from .generic import _leave_play
    _leave_play(g, t, "inkwell", exerted=False)
    to_ink(g, t, exerted=False)
    ink_top(g, o, exerted=False)


# 10-165 Spooky Sight
def _spooky_sight(g, s, p, ctx):
    from .generic import _leave_play
    for u in g.all_chars():
        if g.cr(u).d.cost <= 3:
            _leave_play(g, u, "inkwell")
            to_ink(g, u)


# 10-166 Detective's Badge
def _protect_and_serve(g, s, p, ctx):
    t = choose_char(g, p, "own")
    if t is not None:
        until(g, t, "kw:resist", 1, p)
        until(g, t, "cls:Detective", 1, p)


# 10-167 Ink Amplifier
def _energy_capture(g, s, p, ctx):
    q = ctx.get("player")
    if q == p or g.active != q:
        return
    tmp(g, s, "opp_draws")
    if g.cr(s).tmp.get("opp_draws") == 2:
        ink_top(g, p)


# 10-168 Fairy Godmother's Wand
def _only_till_midnight(g, s, p, ctx):
    if ctx.get("player") != p or not my_turn(g, p):
        return
    t = choose_char(g, p, "own", lambda u: g.has_class(u, "Princess"))
    if t is not None:
        until(g, t, "kw:ward", 1, p)


# 10-174 The Headless Horseman - Cursed Rider
def _witching_hour(g, s, p, ctx):
    actions = 0
    for q in (p, g.opp(p)):
        draw(g, q, 3)
        for _ in range(3):
            hand = g.players[q].hand
            if not hand:
                break
            x = g.rng.choice(hand)
            if g.cr(x).d.type == "action":
                actions += 1
            g.move(x, "discard")
    if actions:
        t = choose_char(g, p, "opp")
        if t is not None:
            damage(g, t, 2 * actions, s)


# 10-192 Fairy Godmother - Magical Benefactor
def _stunning_transformation(g, s, p, ctx):
    t = choose_char(g, p, "opp", lambda u: char_val(g, u) >= 2.0, may=True)
    if t is None:
        return
    o = g.cr(t).owner
    banish(g, t)
    top = reveal_top(g, o)
    if top is None:
        return
    if g.cr(top).d.type in ("character", "item"):
        play_free(g, o, top)
    else:
        to_bottom(g, top)


# 10-198 The Game's Afoot!
def _games_afoot(g, s, p, ctx):
    loc = best_location(g, p)
    if loc is None:
        return
    mine = sorted([u for u in g.chars(p) if g.cr(u).at != loc], key=lambda u: -g.cr(u).d.lore)[:2]
    for u in mine:
        move_to(g, u, loc)
    until(g, loc, "kw:resist", 2, p)


# 10-199 The Robot Queen
def _major_malfunction(g, s, p, ctx):
    if g.cr(s).zone != "play":
        return
    kills = [u for u in g.chars(g.opp(p)) if g.willpower(u) - g.cr(u).damage <= max(0, 2 - g.resist(u)) + 0
             and 2 - g.resist(u) > 0]
    if not kills or g.ink_available(p) < 1:
        return
    t = choose(g, p, kills, "damage", amount=2)
    if t is None:
        return
    g.pay_ink(p, 1)
    banish(g, s)
    damage(g, t, 2, s)


# 10-203 Zootopia - Police Headquarters
def _new_information(g, s, p, ctx):
    if ctx.get("loc") != s or ctx.get("player") != p or "once:newinfo" in g.cr(s).used:
        return
    g.c(s).used.add("once:newinfo")
    draw(g, p)
    discard_own(g, p)


# 11-21 Reuben - Sandwich Expert
def _lunch_special(g, s, p, ctx):
    t = choose(g, p, [u for u in g.chars(p) if g.cr(u).damage], "heal")
    if t is None:
        return
    before = g.cr(t).damage
    g.heal(t, 2)
    n = before - g.cr(t).damage
    if n:
        g.players[p].discounts.append(n)


# 11-24 Bambi - Ethereal Fawn
def _come_see(g, s, p, ctx):
    if prev(ctx) != s or not my_turn(g, p):
        return
    top = g.players[p].deck[:len(g.cr(s).under)]
    for u in top:
        if g.cr(u).d.type == "character":
            g.move(u, "hand")
        else:
            to_bottom(g, u)


# 11-26 Widow Tweed - Kindly Soul
def _ive_got_you(g, s, p, ctx):
    x = discard_pick(g, p, lambda dd: dd.type == "character", "play_from_discard", may=False)
    if x is None:
        return
    g.move(x, "hand")
    if named(g.cr(x).d, "Tod"):
        play_free(g, p, x)


# 11-31 Wisdom of the Willow
def _wisdom_of_willow(g, s, p, ctx):
    g.turn_fx = g.turn_fx + ((p, "quest_draw"),)


# 11-32 Ohana Means Family
def _ohana(g, s, p, ctx):
    t = choose(g, p, [u for u in g.chars(p) if g.cr(u).damage] or g.chars(p), "heal")
    if t is None:
        return
    n = g.cr(t).damage
    g.heal(t, n)
    draw(g, p, n)


# 11-33 John Smith's Compass
def _your_path(g, s, p, ctx):
    if g.players[p].challenged_turn:
        return
    top = reveal_top(g, p)
    if top is None:
        return
    dd = g.cr(top).d
    if dd.type == "character" and (dd.cost <= 3 or named(dd, "Pocahontas")):
        g.move(top, "hand")
    else:
        to_bottom(g, top)


# 11-36 Alice - Well-Read Whisper
def _mystical_insight(g, s, p, ctx):
    under = list(g.cr(s).under)
    g.c(s).under = []
    for u in under:
        g.move(u, "hand")


# 11-42 Pocahontas - Following the Wind
def _what_is_my_path(g, s, p, ctx):
    opts = [u for u in g.chars(p) + g.chars(g.opp(p)) if u != s and g.cr(u).exerted]
    from .abilities import choosable
    opts = choosable(g, p, opts)
    if opts:
        t = decide(g, p, "lore_from", opts, max(opts, key=lambda u: g.lore_value(u)), uid=s)
        lore(g, p, g.lore_value(t))


# 11-45 Eeyore - In the Way
def _sorry_about_that(g, s, p, ctx):
    t = choose_char(g, p, "opp", may=True)
    if t is not None:
        until(g, t, "cant_ready", 1, g.cr(t).owner)


# 11-46 Meeko - Skittish Scrounger
def _bottomless_pit(g, s, p, ctx):
    if not g.cr(s).exerted:
        return
    if g.players[p].hand:
        discard_own(g, p)
    else:
        banish(g, s)


# 11-47 Morgana Macawber - Reformed Spellcaster
def _just_for_you(g, s, p, ctx):
    t = choose_char(g, p, "opp", may=True)
    if t is None:
        return
    for u in g.all_chars():
        if u != t and g.cr(u).damage:
            g.c(u).damage -= 1
            g.put_damage(t, 1)


# 11-50 Anna - Soothing Sister
def _warm_heart(g, s, p, ctx):
    opts = [u for u in g.players[p].discard if g.cr(u).d.type == "character" and g.cr(u).d.lore]
    if opts:
        x = decide(g, p, "bottom_from_discard", opts, max(opts, key=lambda u: g.cr(u).d.lore), may=True, uid=s)
        if x is None:
            return
        lore(g, p, g.cr(x).d.lore)
        to_bottom(g, x)


# 11-51 Kristoff - Icy Explorer
def _stroke_of_luck(g, s, p, ctx):
    if ctx.get("player") != p or not my_turn(g, p) or "once:stroke" in g.cr(s).used:
        return
    g.c(s).used.add("once:stroke")
    draw(g, p)


# 11-53 Marshmallow - Cranky Climber
def _icy_blast(g, s, p, ctx):
    o = g.opp(p)
    ex = sorted([u for u in g.chars(o) if g.cr(u).exerted], key=lambda u: -char_val(g, u))
    for u in ex[1:]:
        until(g, u, "cant_ready", 1, o)


# 11-61 Do You Want to Build A Snowman?
def _snowman(g, s, p, ctx):
    o = g.opp(p)
    worst = min(g.chars(o), key=lambda u: char_val(g, u), default=None)
    if worst is None:
        lore(g, p, 3)
        return
    # the opponent's own AI picks YES! (we gain 3 lore) or NO! (they bottom their least valuable character)
    yes = [("py", lambda g2, s2, q, c: lore(g2, g2.opp(q), 3))]
    # NO!: the opponent chooses which of their characters goes to the bottom (default: their least valuable)
    no = [("py", lambda g2, s2, q, c: to_bottom(g2, decide(g2, q, "banish_own", g2.chars(q), worst, effect="tuck"))
           if g2.cr(worst).zone == "play" else None)]
    i = g.ask(o, "choose_mode", [0, 1], may=False, modes=[yes, no], src=s)
    from .generic import run_effects
    run_effects(g, s, o, no if i == 1 else yes, dict(ctx or {}, prev=[]))


# 11-64 Colors of the Wind
def _colors_of_the_wind(g, s, p, ctx):
    inks = set()
    for q in (p, g.opp(p)):
        top = reveal_top(g, q)
        if top is not None:
            inks.update(g.cr(top).d.colors)
    draw(g, p, len(inks))


# 11-68 The Frozen Vine - Monstrous Plant
def _persistent_problem(g, s, p, ctx):
    bi = g.banish_info
    if bi and bi[0] == s and bi[3] and g.cr(s).zone == "discard":
        g.move(s, "hand")


# 11-78 Dinky - Has the Brains
def _get_him(g, s, p, ctx):
    o = g.opp(p)
    opts = g.chars(o)
    if opts:
        # the opponent chooses which of their characters takes the damage
        t = decide(g, o, "pick_opp", opts, max(opts, key=lambda u: (g.willpower(u) - g.cr(u).damage > 1,
                                                                   -char_val(g, u))), uid=s, effect="damage")
        damage(g, t, 1, s)


# 11-79 Stegmutt - Clumsy Dinosaur
def _collateral_damage(g, s, p, ctx):
    its = [u for u in g.players[p].discard if g.cr(u).d.type == "item"]
    if len(its) < 3:
        return
    t = choose_char(g, p, "opp", may=True)
    if t is None:
        return
    for u in its[:3]:
        to_bottom(g, u)
    damage(g, t, 3, s)


# 11-83 Goofy - Ghost of Jacob Marley
def _grave_outcome(g, s, p, ctx):
    bi = g.banish_info
    if bi and bi[0] == s and bi[1]:
        discard_own(g, g.opp(p), len(bi[1]))


# 11-92 Tod - Knows All the Tricks
def _impressive_leaps(g, s, p, ctx):
    if prev(ctx) != s or not my_turn(g, p) or ctx.get("player") != p:
        return
    n = g.cr(s).tmp.get("leaps", 0)
    if n < 2 and g.cr(s).exerted:
        tmp(g, s, "leaps")
        ready(g, s)


# 11-93 Donald Duck - Fred Honeywell
def _spirit_of_giving(g, s, p, ctx):
    u = prev(ctx)
    if u is not None and ctx.get("player") == p and g.cr(u).d.type == "character":
        g.put_under(u)


def _well_wishes(g, s, p, ctx):
    u = prev(ctx)
    bi = g.banish_info
    if u is None or u == s or g.active == p or g.cr(u).owner != p or g.cr(u).d.type != "character":
        return
    if bi and bi[0] == u and bi[1]:
        draw(g, p, len(bi[1]))


# 11-103 Wreck-it Ralph - Raging Wrecker
def _whos_comin(g, s, p, ctx):
    bi = g.banish_info
    if not bi or bi[0] != s:
        return
    for u in g.all_chars():
        if g.strength(u) <= bi[2]:
            banish(g, u)


# 11-118 Beast - Snowfield Troublemaker
def _dynamic_maneuver(g, s, p, ctx):
    if at(g, s) is not None:
        tmp(g, s, "shield")


# 11-123 Elsa - Ice Artisan
def _endless_winter(g, s, p, ctx):
    t = choose_char(g, p, "opp", lambda u: not g.cr(u).exerted and g.strength(u) <= 3, may=True)
    if t is not None:
        exert(g, t)


def _endless_winter_loc(g, s, p, ctx):
    u = ctx.get("played")
    if u is not None and g.cr(u).d.type == "location":
        _endless_winter(g, s, p, ctx)


# 11-124 Scrooge McDuck - Ebenezer Scrooge
def _payment_due(g, s, p, ctx):
    o = g.opp(p)
    if g.players[o].lore > 0:
        lose(g, o, 1)
        draw(g, p)


# 11-132 Lonely Grave
def _boost_targets(g, p, exclude=None):
    return [u for u in g.players[p].play if u != exclude and g.cr(u).d.boost is not None]


def _haunting_presence(g, s, p, ctx):
    t = choose(g, p, g.chars(p), "banish_own")
    if t is None:
        return
    banish(g, t)
    opts = _boost_targets(g, p)
    if opts:
        g.put_under(decide(g, p, "boost_target", opts, max(opts, key=lambda u: g.cr(u).d.cost), uid=s))


# 11-133 Kristoff's Lute
def _moment_of_inspiration(g, s, p, ctx):
    top = reveal_top(g, p)
    if top is None:
        return
    dd = g.cr(top).d
    cost = g.char_cost(p, top, dd.cost) if dd.type == "character" else g.other_cost(p, top)
    if cost <= g.ink_available(p):
        g.pay_ink(p, cost)
        play_free(g, p, top)
    else:
        g.move(top, "discard")


# 11-135 Graveyard of Christmas Future
def _new_arrival(g, s, p, ctx):
    if ctx.get("loc") == s and ctx.get("player") == p:
        g.put_under(s)


def _another_chance(g, s, p, ctx):
    under = list(g.cr(s).under)
    if len(under) < 3:
        return
    g.c(s).under = []
    for u in under:
        g.move(u, "hand")
    banish(g, s)


# 11-136 Beast's Castle - Winter Gardens
def _snowball_standoff(g, s, p, ctx):
    u = prev(ctx)
    t = ctx.get("target")
    if u is not None and g.cr(u).at == s and t is not None and g.cr(t).d.type == "character":
        lore(g, p, 1)


# 11-137 Roo - Little Helper
def _hopping_in(g, s, p, ctx):
    opts = _boost_targets(g, p, exclude=s)
    if not opts:
        return
    t = decide(g, p, "boost_target", opts, max(opts, key=lambda u: g.cr(u).d.cost), uid=s)
    from .generic import _leave_play
    _leave_play(g, s)
    pl = g.players[p]
    pl.play.remove(s)
    c = g.c(s)
    c.zone = "under"
    c.exerted = False
    c.damage = 0
    c.at = -1
    g.c(t).under.append(s)
    from .generic import on_boost
    on_boost(g, t)


# 11-146 Jiminy Cricket - Ghost of Christmas Past
def _look_into_past(g, s, p, ctx):
    x = discard_pick(g, p, None, "ink_from_hand", may=True)
    if x is not None:
        to_ink(g, x)


# 11-150 Darkwing Duck - Dashing Gadgeteer
def _modern_marvel(g, s, p, ctx):
    its = [u for u in g.players[p].discard if g.cr(u).d.type == "item"]
    if len(its) < 2:
        return
    cheap = decide(g, p, "bottom_from_discard", its, min(its, key=lambda u: g.cr(u).d.cost), may=True, uid=s)
    if cheap is None:
        return
    to_bottom(g, cheap)
    opts = [u for u in g.players[p].discard if g.cr(u).d.type == "item" and g.cr(u).d.cost <= 5]
    x = best_free(g, p, opts)
    if x is not None:
        play_free(g, p, x)


# 11-152 Scrooge McDuck - Reformed Ebenezer
def _spreading_joy(g, s, p, ctx):
    for u in g.chars(p):
        if u != s and g.players[p].deck:
            g.put_under(u)
            until(g, u, "kw:ward", 1, p)


# 11-154 Pete - Ghost of Christmas Future
def _foreboding_glance(g, s, p, ctx):
    top = g.players[p].deck[:len(g.cr(s).under)]
    if not top:
        return
    x = g.ask(p, "look_take", top, allow_none=False) or top[0]
    g.move(x, "hand")
    for u in top:
        if u != x:
            to_bottom(g, u)


# 11-157 Morty Fieldmouse - Tiny Tim
def _holiday_spirit(g, s, p, ctx):
    u = prev(ctx)
    if u is None or u == s or g.cr(u).d.type != "character" or "once:holiday" in g.cr(s).used:
        return
    g.c(s).used.add("once:holiday")
    g.put_under(s)


def _got_under(g, s, p, ctx):
    tmp(g, s, "got_under")


_MY_TURN_SELF = lambda g, s, u, c: u == s and my_turn(g, g.cr(s).owner)


CARDS2 = {
    "10-136": {"HEAD FOR THE BRIDGE!": on("here_quests", _head_for_bridge, "HEAD FOR THE BRIDGE!")},
    "10-148": {"WELL-READ": on("quest", _well_read, "WELL-READ")},
    "10-154": {"STRANGE HAPPENINGS": aflag("STRANGE HAPPENINGS", "ink_exerted",
                                           lambda g, s, u, c: g.cr(s).exerted and g.cr(u).owner != g.cr(s).owner)},
    "10-155": {"WHATEVER YOU WISH FOR": on("end", _whatever_you_wish, "WHATEVER YOU WISH FOR")},
    "10-157": {"ON THE TRAIL": act(_on_the_trail, "ON THE TRAIL", exert=True,
                                   can=lambda g, u: any(g.cr(x).d.type == "item" for x in g.players[g.cr(u).owner].discard))},
    "10-158": {"LOOK AHEAD": on(("your_quests", None, True), _look_ahead, "LOOK AHEAD")},
    "10-163": {"Look at the top 4 cards": on("action", _might_solve, "Might Solve a Mystery")},
    "10-164": {"Put chosen opposing character into": on("action", _sudden_scare, "Sudden Scare")},
    "10-165": {"Put all characters with cost 3": on("action", _spooky_sight, "Spooky Sight")},
    "10-166": {"PROTECT AND SERVE": act(_protect_and_serve, "PROTECT AND SERVE", ink=1, exert=True)},
    "10-167": {"ENERGY CAPTURE": on("ev:draw", _energy_capture, "ENERGY CAPTURE")},
    "10-168": {"ONLY TILL MIDNIGHT": on("ev:ink", _only_till_midnight, "ONLY TILL MIDNIGHT")},
    "10-174": {"WITCHING HOUR": on("play", _witching_hour, "WITCHING HOUR")},
    "10-185": {"MY JURISDICTION": aflag("MY JURISDICTION", "no_damage", _MY_TURN_SELF),
               "DEPUTIZE": aflag("DEPUTIZE", "cls:Detective",
                                 lambda g, s, u, c: u != s and g.cr(u).owner == g.cr(s).owner and g.cr(u).d.type == "character")},
    "10-189": {"PROTECTIVE PRESENCE": aflag("PROTECTIVE PRESENCE", "cant_challenge",
                                            lambda g, s, u, c: g.players[g.active].challenged_turn >= 1)},
    "10-192": {"STUNNING TRANSFORMATION": on("boosted", _stunning_transformation, "STUNNING TRANSFORMATION")},
    "10-198": {"Move up to 2 of your characters": on("action", _games_afoot, "The Game's Afoot!")},
    "10-199": {"MAJOR MALFUNCTION": on(("you_play", "character", None, True), _major_malfunction, "MAJOR MALFUNCTION")},
    "10-202": {"SUBTERRANEAN NETWORK": stat("SUBTERRANEAN NETWORK", "lore", lambda g, s, u: len(locations(g, g.cr(s).owner)) - 1
                                            if u == s and any(g.cr(x).at == s for x in g.chars(g.cr(s).owner)) else 0),
               "LOCUS": A(("static",), [("cost_fn", lambda g, s, u, p: -1 if p == g.cr(s).owner and g.cr(u).d.type == "location"
                                         and any(g.cr(x).at == s for x in g.chars(p)) else 0)], "LOCUS")},
    "10-203": {"NEW INFORMATION": on("ev:moved", _new_information, "NEW INFORMATION")},
    "11-16": {"GET RID OF THAT": on("play", lambda g, s, p, c: opp_reveals_discards(g, p, lambda d: d.type != "character"),
                                    "GET RID OF THAT")},
    "11-21": {"LUNCH SPECIAL": act(_lunch_special, "LUNCH SPECIAL", exert=True,
                                   can=lambda g, u: any(g.cr(x).damage for x in g.chars(g.cr(u).owner)))},
    "11-24": {"COME SEE!": on("ev:exert", _come_see, "COME SEE!")},
    "11-26": {"I'VE GOT YOU": on("play", _ive_got_you, "I'VE GOT YOU")},
    "11-31": {"For the rest of this turn, whenever": on("action", _wisdom_of_willow, "Wisdom of the Willow")},
    "11-32": {"Remove all damage from chosen": on("action", _ohana, "Ohana Means Family")},
    "11-33": {"YOUR PATH": on("end", _your_path, "YOUR PATH")},
    "11-36": {"MYSTICAL INSIGHT": on("quest", _mystical_insight, "MYSTICAL INSIGHT")},
    "11-42": {"WHAT IS MY PATH?": on("quest", _what_is_my_path, "WHAT IS MY PATH?")},
    "11-45": {"THANKS FOR NOTICIN' ME": A(("static",), [("cost_self", lambda g, u, p: -sum(
                  1 for x in g.all_chars() if g.cr(x).exerted))], "THANKS FOR NOTICIN' ME"),
              "SORRY ABOUT THAT": on("play", _sorry_about_that, "SORRY ABOUT THAT")},
    "11-46": {"BOTTOMLESS PIT": on("end", _bottomless_pit, "BOTTOMLESS PIT")},
    "11-47": {"JUST FOR YOU": on("play", _just_for_you, "JUST FOR YOU")},
    "11-50": {"UNUSUAL TRANSFORMATION": A(("static",), [("shift_fn", lambda g, u, base: 0 if g.left_discard_turn else base)],
                                          "UNUSUAL TRANSFORMATION"),
              "WARM HEART": on("quest", _warm_heart, "WARM HEART")},
    "11-51": {"HIDDEN DEPTHS": on("play", lambda g, s, p, c: _bottom_from_discard(g, s, p, c) if any(
                  named(g.cr(u).d, "Anna") for u in g.chars(p)) else None, "HIDDEN DEPTHS"),
              "STROKE OF LUCK": on("ev:leave_discard", _stroke_of_luck, "STROKE OF LUCK")},
    "11-52": {"UNEXPECTED DISCOVERY": on("play", _bottom_from_discard, "UNEXPECTED DISCOVERY")},
    "11-53": {"ICY BLAST": on("quest", _icy_blast, "ICY BLAST")},
    "11-61": {"Chosen opponent chooses YES!": on("action", _snowman, "Do You Want to Build A Snowman?"),
              "* YES!": NOTHING, "* NO!": NOTHING},
    "11-64": {"Each player reveals the top card": on("action", _colors_of_the_wind, "Colors of the Wind")},
    "11-68": {"PERSISTENT PROBLEM": on("banished", _persistent_problem, "PERSISTENT PROBLEM")},
    "11-69": {"RIGOROUS TRAINING": on("quest", lambda g, s, p, c: lore(g, p, min(6, g.strength(s))), "RIGOROUS TRAINING")},
    "11-78": {"GET HIM!": on("play", _get_him, "GET HIM!")},
    "11-79": {"COLLATERAL DAMAGE": on("play", _collateral_damage, "COLLATERAL DAMAGE")},
    "11-83": {"GRAVE OUTCOME": on("banished", _grave_outcome, "GRAVE OUTCOME")},
    "11-85": {"FOUND YA": on("play", lambda g, s, p, c: g.players[g.opp(p)].known_hand.update(g.players[g.opp(p)].hand),
                             "FOUND YA")},
    "11-91": {"SLIPPERY SLOPE": [on("play", lambda g, s, p, c: discard_own(g, g.opp(p)), "SLIPPERY SLOPE"),
                                 on("leaves_play", lambda g, s, p, c: discard_own(g, g.opp(p)), "SLIPPERY SLOPE")]},
    "11-92": {"IMPRESSIVE LEAPS": on("ev:chosen", _impressive_leaps, "IMPRESSIVE LEAPS")},
    "11-93": {"SPIRIT OF GIVING": on("ev:boost_used", _spirit_of_giving, "SPIRIT OF GIVING"),
              "WELL WISHES": on("ev:banished", _well_wishes, "WELL WISHES")},
    "11-102": {"EASY TO MISS": stat("EASY TO MISS", "kw:evasive", lambda g, s, u: 1 if u == s and any(
        g.has_evasive(x) for x in here(g, s)) else 0)},
    "11-103": {"WHO'S COMIN' WITH ME?": on("banished", _whos_comin, "WHO'S COMIN' WITH ME?")},
    "11-104": {"COUNTING COINS": [stat("COUNTING COINS", "str", lambda g, s, u: len(g.cr(s).under) if u == s else 0),
                                  stat("COUNTING COINS", "wp", lambda g, s, u: len(g.cr(s).under) if u == s else 0)]},
    "11-112": {"FOREVER STRONG": aflag("FOREVER STRONG", "str_floor", lambda g, s, u, c: g.cr(u).owner == g.cr(s).owner)},
    "11-118": {"DYNAMIC MANEUVER": on("challenges", _dynamic_maneuver, "DYNAMIC MANEUVER")},
    "11-123": {"ENDLESS WINTER": [on("play", _endless_winter, "ENDLESS WINTER"),
                                  on(("you_play", "location", None, True), _endless_winter_loc, "ENDLESS WINTER")]},
    "11-124": {"PAYMENT DUE": on("quest", _payment_due, "PAYMENT DUE")},
    "11-126": {"THE FOOD OF GENEROSITY": [
        on("boosted", _got_under, "THE FOOD OF GENEROSITY"),
        flag("THE FOOD OF GENEROSITY", "cant_quest", cond(lambda g, s, c: not g.cr(s).tmp.get("got_under"))),
        flag("THE FOOD OF GENEROSITY", "cant_challenge", cond(lambda g, s, c: not g.cr(s).tmp.get("got_under")))]},
    "11-132": {"HAUNTING PRESENCE": act(_haunting_presence, "HAUNTING PRESENCE", exert=True,
                                        can=lambda g, u: bool(g.chars(g.cr(u).owner)) and bool(_boost_targets(g, g.cr(u).owner)))},
    "11-133": {"MOMENT OF INSPIRATION": act(_moment_of_inspiration, "MOMENT OF INSPIRATION", ink=2, exert=True)},
    "11-134": {"Good Business": [stat("Good Business", "wp", lambda g, s, u: len(g.cr(s).under) if u == s else 0),
                                 stat("Good Business", "lore", lambda g, s, u: len(g.cr(s).under) if u == s else 0)]},
    "11-135": {"NEW ARRIVAL": on("ev:moved", _new_arrival, "NEW ARRIVAL"),
               "ANOTHER CHANCE": on("start", _another_chance, "ANOTHER CHANCE")},
    "11-136": {"SNOWBALL STANDOFF": on("ev:challenge", _snowball_standoff, "SNOWBALL STANDOFF")},
    "11-137": {"HOPPING IN": act(_hopping_in, "HOPPING IN", exert=True,
                                 can=lambda g, u: bool(_boost_targets(g, g.cr(u).owner, exclude=u)))},
    "11-146": {"LOOK INTO YOUR PAST": on("boosted", _look_into_past, "LOOK INTO YOUR PAST")},
    "11-148": {"ANCESTORS' GIFT": A(("static",), [("cost_self", lambda g, u, p: -len(g.players[p].inkwell))],
                                    "ANCESTORS' GIFT")},
    "11-150": {"MODERN MARVEL": on("quest", _modern_marvel, "MODERN MARVEL")},
    "11-152": {"SPREADING JOY": on("play", _spreading_joy, "SPREADING JOY")},
    "11-154": {"FOREBODING GLANCE": on("quest", _foreboding_glance, "FOREBODING GLANCE")},
    "11-155": {"ANCESTRAL LEGACY": A(("static",), [("flag", "ink_from_discard", None), ("noop",)], "ANCESTRAL LEGACY")},
    "11-157": {"HOLIDAY SPIRIT": on(("you_boost",), _holiday_spirit, "HOLIDAY SPIRIT")},
}

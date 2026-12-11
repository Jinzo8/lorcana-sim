"""Hand-written abilities, Core sets 13-14. See custom_kit.py for the helpers."""
from .custom_kit import (A, decide, decide_yes, on, act, flag, aflag, stat, cond, NOTHING, prev, choose, choose_char, may,
                         may_pay, tmp, until, draw, lore, lose, ink_top, to_ink, reveal_top, to_hand, to_bottom,
                         shuffle_into_deck, discard_pick, discard_to_hand, discard_own, opp_reveals_discards,
                         play_free, best_free, ready, exert, cant, damage, banish, move_to, locations, items,
                         best_location, at, here, named, my_turn, char_val)

NOOP = ("noop",)     # a static marker so the card counts as having continuous effects (engine checks)


def _fx(g, p, name):
    return (p, name) in g.turn_fx


def _scry1(g, s, p, ctx=None):
    top = reveal_top(g, p)
    if top is not None and g.cr(top).d.cost > len(g.players[p].inkwell) + 2:
        to_bottom(g, top)


def _reveal_take(g, p, pred):
    """Reveal the top card: into hand if pred(def) else on the bottom."""
    top = reveal_top(g, p)
    if top is None:
        return None
    if pred(g.cr(top).d):
        g.move(top, "hand")
        return top
    to_bottom(g, top)
    return None


def _look_take(g, p, n, pred, take=1, rest="bottom"):
    top = g.players[p].deck[:n]
    got = []
    for _ in range(take):
        opts = [u for u in top if u not in got and pred(g.cr(u).d)]
        if not opts:
            break
        x = g.ask(p, "look_take", opts, allow_none=True)
        if x is None:
            break
        got.append(x)
        g.move(x, "hand")
    for u in top:
        if u not in got:
            g.move(u, "discard") if rest == "discard" else to_bottom(g, u)
    return got


def _pay_play(g, p, u):
    """Play u (hand, discard or top of deck) paying its cost, if affordable."""
    dd = g.cr(u).d
    cost = g.char_cost(p, u, dd.cost) if dd.type == "character" else g.other_cost(p, u)
    if cost > g.ink_available(p):
        return False
    g.pay_ink(p, cost)
    return play_free(g, p, u)


def _move_pair(g, s, p, buff=None):
    loc = best_location(g, p)
    if loc is None:
        return
    move_to(g, s, loc)
    others = [u for u in g.chars(p) if u != s and g.cr(u).at != loc]
    if others:
        u = decide(g, p, "move_to_location", others, max(others, key=lambda x: (not g.cr(x).exerted, g.cr(x).d.lore)),
                   uid=s)
        move_to(g, u, loc)
        if buff:
            tmp(g, u, buff[0], buff[1])


def _move_self(g, s, p, pred=None):
    locs = [x for x in locations(g, p) if x != g.cr(s).at and (pred is None or pred(x))]
    if locs:
        move_to(g, s, decide(g, p, "which_location", locs, max(locs, key=lambda x: g.cr(x).d.lore), uid=s))


def _floodborn_banished(g, p, ctx):
    u = prev(ctx)
    return u is not None and g.cr(u).owner == p and g.cr(u).d.type == "character" and g.cr(u).d.has_class("Floodborn")


def _moved_here(g, s, p, ctx, key):
    if ctx.get("loc") != s or key in g.cr(s).used:
        return False
    g.c(s).used.add(key)
    return True


def _drop(g, p, n=1):
    g.get_drop(p, n)


def _song_in_discard(g, p):
    return any(g.cr(u).d.song for u in g.players[p].discard)


def _unique_item(g, p, u):
    nm = g.cr(u).d.name
    return not any(x != u and g.cr(x).d.type == "item" and g.cr(x).d.name == nm for x in g.players[p].play)


# 13-88 Kevin - Flightless Bird
def _back_to_nest(g, s, p, ctx):
    from .generic import _leave_play
    _leave_play(g, s, "deck")
    g.move(s, "deck")
    deck = g.players[p].deck
    deck.remove(s)
    deck.insert(0, s)


# 13-89 Peter Pan - Created by the Vine
def _clever_trick(g, s, p, ctx):
    t = ctx.get("target")
    if t is not None and g.cr(t).owner == p and g.cr(t).d.type == "character" and g.has_class(t, "Floodborn"):
        discard_own(g, ctx.get("player"))


# 13-93 Mother Gothel / 13-200 Look What You've Done: 'when you discard this card, you may play it'
def _mummys_back(g, s, p, ctx):
    if my_turn(g, p) and g.cr(s).zone == "discard":
        _pay_play(g, p, s)


# 13-100 Rapunzel & Flynn Rider - Unlikely Pair
def _fresh_start(g, s, p, ctx):
    u = prev(ctx)
    if u is not None and my_turn(g, p) and ctx.get("player") == p and g.cr(u).d.type == "character":
        _pay_play(g, p, u)


# 13-107 Vine Pod
def _vine_pod_can(g, s):
    p = g.cr(s).owner
    names = {g.cr(u).d.name for u in g.players[p].hand if g.cr(u).d.type == "character"}
    return any(g.cr(u).d.name in names for u in g.chars(p))


def _regenerate(g, s, p, ctx):
    names = {g.cr(u).d.name for u in g.players[p].hand if g.cr(u).d.type == "character"}
    opts = [u for u in g.chars(p) if g.cr(u).d.name in names]
    if not opts:
        return
    t = decide(g, p, "banish_own", opts, min(opts, key=lambda u: char_val(g, u)), uid=s)
    nm = g.cr(t).d.name
    banish(g, t)
    new = [u for u in g.players[p].hand if g.cr(u).d.type == "character" and g.cr(u).d.name == nm]
    x = best_free(g, p, new)
    if x is not None:
        play_free(g, p, x)


# 13-109 Dash Parr - Super Fast
def _follow_me(g, s, p, ctx):
    top = reveal_top(g, p)
    if top is not None and not _pay_play(g, p, top):
        g.move(top, "discard")


# 13-113 Carl Fredricksen - On the Move
def _moving_partner(g, s, p, ctx):
    loc = ctx.get("played")
    if loc is None or g.cr(loc).zone != "play" or g.cr(loc).d.type != "location":
        return
    move_to(g, s, loc)
    others = [u for u in g.chars(p) if u != s and g.cr(u).at != loc]
    if others:
        move_to(g, decide(g, p, "move_to_location", others, max(others, key=lambda x: g.cr(x).d.lore), uid=s), loc)


# 13-126 Tigger - Hunny Barbarian
def _protective_charge(g, s, p, ctx):
    t = ctx.get("prev") and prev(ctx)
    if t is None or g.cr(t).d.type != "character" or "once:tigger" in g.cr(s).used:
        return
    opts = [u for u in g.chars(p) if g.cr(u).exerted and g.has_class(u, "Hunny")]
    x = choose(g, p, opts, "ready_target", may=True)
    if x is not None:
        g.c(s).used.add("once:tigger")
        ready(g, x)
        cant(g, x, "quest")


# 13-137 Prophetic Vision
def _prophetic_vision(g, s, p, ctx):
    g.rng.shuffle(g.players[p].deck)
    top = reveal_top(g, p)
    if top is None:
        return
    if g.cr(top).d.type == "action":
        play_free(g, p, top)
    else:
        to_bottom(g, top)
        lose(g, g.opp(p), 1)
        lore(g, p, 1)


# 13-139 Scream Canister
def _erratic_screams(g, s, p, ctx):
    for u in g.players[p].inkwell:
        g.c(u).exerted = True
    t = choose_char(g, p, "opp", lambda u: g.strength(u) <= 2 and not g.cr(u).exerted)
    if t is not None:
        exert(g, t)


# 13-140 Bunch of Balloons
def _balloons(g, s, p, ctx):
    locs = locations(g, p)
    if locs:
        g.c(s).mods.append(("link", decide(g, p, "which_location", locs, max(locs, key=lambda x: g.cr(x).d.lore),
                                           uid=s), -9))


def _linked(g, s, u):
    return any(m[0] == "link" and m[1] == u for m in g.cr(s).mods)


# 13-142 Carl's House - Flying High
def _moving_day(g, s, p, ctx):
    h = [u for u in g.chars(p) if g.cr(u).at == s]
    locs = [x for x in locations(g, p) if x != s]
    if h and locs:
        move_to(g, h[0], decide(g, p, "which_location", locs, max(locs, key=lambda x: g.cr(x).d.lore), uid=s))
        lore(g, p, 1)


# 13-146 Merlin - Envisioning the Future
def _draw_bottom(g, s, p, ctx):
    deck = g.players[p].deck
    if deck:
        g.move(deck[-1], "hand")


# 13-147 Quackerjack - Loony Toymaker
def _evil_design(g, s, p, ctx):
    top = g.players[p].deck[:4]
    n = 0
    for u in top:
        g.move(u, "discard")
        if g.cr(u).d.type == "item":
            n += 1
    for _ in range(n):
        t = choose_char(g, p, "opp", may=True)
        if t is None:
            break
        damage(g, t, 1, s)


# 13-157 Antonio Madrigal - Animal Doctor
def _healing_hands(g, s, p, ctx):
    t = choose(g, p, [u for u in g.chars(p) if g.cr(u).damage], "heal", may=True)
    if t is not None:
        g.heal(t, 3)
        ink_top(g, p)


# 13-162 Charles Muntz - Obsessive Explorer
def _find_that_bird(g, s, p, ctx):
    top = reveal_top(g, p)
    if top is None:
        return
    if g.cr(top).d.type == "character" and named(g.cr(top).d, "Kevin"):
        g.move(top, "hand")
        lore(g, p, 3)
    else:
        _scry1(g, s, p)


# 13-170 Closet Door Portal
def _whos_there(g, s, p, ctx):
    top = g.players[p].deck[:4][:3]
    opts = [u for u in top if g.cr(u).d.type in ("character", "item", "location") and g.cr(u).d.cost <= 6]
    x = best_free(g, p, opts)
    for u in top:
        if u != x:
            to_bottom(g, u)
    if x is not None:
        play_free(g, p, x)
    if g.cr(s).zone == "play":
        to_ink(g, s)


# 13-171 Hana's Inkcaster
def _rejuvenating(g, s, p, ctx):
    t = choose(g, p, [u for u in g.chars(p) if g.cr(u).damage], "heal")
    if t is not None:
        g.heal(t, 2)
        if g.cr(t).under:
            until(g, t, "kw:resist", 1, p)


# 13-176 Violet Parr - Super Resilient
def _heroic_synergy(g, s, p, ctx):
    draw(g, p)
    discard_own(g, p)


# 13-179 Sprout - Experiment 509
def _botanical_evil(g, s, p, ctx):
    fodder = [u for u in g.players[p].hand if g.cr(u).d.type == "location" or
              (g.cr(u).d.type == "character" and g.cr(u).d.has_class("Alien"))]
    if not fodder or not g.chars(g.opp(p)):
        return
    t = choose_char(g, p, "opp", may=True)
    if t is None:
        return
    g.move(decide(g, p, "discard_cost", fodder, min(fodder, key=lambda u: g.cr(u).d.cost), uid=s), "discard")
    damage(g, t, 2, s)


# 13-189 Flynn Rider - High-Climbing Rogue
def _we_can_work_this_out(g, s, p, ctx):
    q = ctx.get("player")
    if prev(ctx) == s and q is not None and q != p:
        discard_own(g, q)


# 13-196 Omnidroid - Ultimate Iteration
def _return_on_investment(g, s, p, ctx):
    if not ctx.get("shifted"):
        return
    under = list(g.cr(s).under)
    g.c(s).under = []
    for u in under:
        g.move(u, "hand")


# 13-203 Windstorm
def _windstorm(g, s, p, ctx):
    o = g.opp(p)
    for u in list(g.players[o].play):
        if g.cr(u).d.type in ("character", "location"):
            damage(g, u, 1, s)
    g.state_check()
    for u in list(g.players[o].play):
        if g.cr(u).d.type in ("character", "location") and g.has_evasive(u):
            damage(g, u, 2, s)


# 13-207 Vine Entrance - Ominous Passageway
def _root_of_power(g, s, p, ctx):
    u = prev(ctx)
    if ctx.get("loc") == s and u is not None and g.has_class(u, "Floodborn") and "root" not in g.cr(s).used:
        g.c(s).used.add("root")
        t = choose_char(g, p, "opp", may=True)
        if t is not None:
            damage(g, t, 1, s)


# 14-19 Aurora - Delightful Musician
def _melodic_refrain(g, s, p, ctx):
    if g.players[p].played_types.get("song"):
        discard_to_hand(g, p, lambda dd: dd.song and dd.cost <= 3)


# 14-27 Shed Your Weary Load
def _shed_load(g, s, p, ctx):
    o = g.opp(p)
    for u in [x for x in g.players[o].hand if g.cr(x).d.type != "character"]:
        g.move(u, "discard")


# 14-29 Remember Me
def _remember_me(g, s, p, ctx):
    g.turn_fx = g.turn_fx + ((p, "discard_play"),)


# 14-51 Mamá Imelda - No-Nonsense Ancestor
def _let_me_through(g, s, p, ctx):
    disc = g.players[p].discard
    if len(disc) >= 3:
        for u in sorted(disc, key=lambda x: g.cr(x).d.cost)[:3]:
            to_bottom(g, u)
    else:
        banish(g, s)


# 14-53 Goliath - Transformed Warrior
def _when_night_falls(g, s, p, ctx):
    t = choose_char(g, p, "opp")
    if t is not None:
        n = min(2, g.cr(s).damage)
        g.c(s).damage -= n
        g.put_damage(t, n)


# 14-55 Rapunzel - Outgoing Artist
def _picture_perfect(g, s, p, ctx):
    names = {g.cr(u).d.name for u in g.players[p].hand if g.cr(u).d.type == "character"}
    if any(u != s and g.cr(u).d.name in names for u in g.all_chars()):
        draw(g, p)


# 14-63 Un Poco Loco
def _un_poco_loco(g, s, p, ctx):
    mine = sorted(g.chars(p), key=lambda u: (not g.cr(u).exerted, g.cr(u).d.cost))
    if len(mine) >= 2 and min(g.cr(mine[0]).d.cost, g.cr(mine[1]).d.cost) <= 3:
        to_hand(g, mine[0])
        to_hand(g, mine[1])


# 14-66 Merlin's Wand
def _pairs(g, p):
    from collections import Counter
    c = Counter(g.cr(u).d.name for u in g.players[p].hand)
    return [n for n, k in c.items() if k >= 2]


# 14-81 Shere Khan - Opportunistic Tycoon
def _one_sided_deal(g, s, p, ctx):
    o = g.opp(p)
    if len(g.players[o].hand) > 3:
        discard_own(g, o)
    else:
        _drop(g, p)


# 13-128 Sulley - Protective Monster
def _fearsome_glare(g, s, p, ctx):
    ink = g.players[p].inkwell
    if not ink or all(g.cr(u).exerted for u in ink):
        return
    if decide_yes(g, p, "may_hoisted", False, uid=s, effect="exert_inkwell"):
        for u in ink:
            g.c(u).exerted = True
        g.refresh_auras()


# 14-90 Belle - Exceptional Writer
def _city_tips(g, s, p, ctx):
    if prev(ctx) == s and my_turn(g, p):
        td = g.players[p].type_discounts
        td["action"] = td.get("action", 0) + 2


def _city_secrets(g, s, p, ctx):
    pt = g.players[p].played_types
    if my_turn(g, p) and pt.get("action", 0) == 3:
        lore(g, p, 3)


# 14-93 Honey Lemon - Testing the Limits
def _advanced_chemistry(g, s, p, ctx):
    its = [u for u in items(g, p) if g.cr(u).d.cost <= 2]
    if its:
        x = decide(g, p, "item_cost", its, min(its, key=lambda u: g.cr(u).d.cost), may=True, uid=s)
        if x is None:
            return
        banish(g, x)
        draw(g, p)
        _drop(g, p)


# 14-97 This Is Business
def _this_is_business(g, s, p, ctx):
    o = g.opp(p)
    if len(g.players[o].hand) >= 3:
        opp_reveals_discards(g, p, lambda d: True)
        _drop(g, o, 2)
    else:
        draw(g, p)
        _drop(g, p, 2)


# 14-103 Heihei - At the Crosswalk
def _aimless(g, s, p, ctx):
    _move_self(g, s, p)
    lore(g, p, 1)


# 14-106 Héctor Rivera - Worldwide Sensation
def _big_hit(g, s, p, ctx):
    _look_take(g, p, 3, lambda dd: dd.song, rest="discard")


def _big_hit_sing(g, s, p, ctx):
    if prev(ctx) == s and "once:bighit" not in g.cr(s).used:
        g.c(s).used.add("once:bighit")
        _big_hit(g, s, p, ctx)


# 14-125 Wasabi - Called into Battle
def _twin_blades(g, s, p, ctx):
    cc = g.challenge_ctx
    if ctx.get("source") != s or not cc or s not in cc or not my_turn(g, p):
        return
    hit = prev(ctx)
    if hit is None or g.cr(hit).d.type != "character":
        return   # "deals damage to another character": not a location
    n = g.strength(s)
    t = choose_char(g, p, "opp", lambda u: u != hit)
    if t is not None:
        damage(g, t, n, None)
        return
    # "another chosen character" is not optional: with no opposing character to choose, one of ours takes it
    # (Wasabi included). By default the least valuable one that survives, else the least valuable.
    mine = [u for u in g.chars(p) if u != hit]
    if not mine:
        return
    lives = [u for u in mine if n - g.resist(u) < g.willpower(u) - g.cr(u).damage]
    t = g.prefer(p, "twin_blades_own", mine, min(lives or mine, key=lambda u: char_val(g, u)))
    damage(g, t, n, None)


# 14-126 Lady Tremaine - Scornful Snob
def _harsh_critique(g, s, p, ctx):
    u = ctx.get("played")
    if u is not None and g.cr(u).zone == "play" and g.cr(u).d.type == "character" and g.cr(u).d.singer is not None:
        g.put_damage(u, 1)


# 14-131 Though I Have to Say Goodbye
def _goodbye(g, s, p, ctx):
    for u in g.players[p].deck[:3]:
        g.move(u, "discard")
    t = choose_char(g, p, "own")
    if t is not None:
        tmp(g, t, "str", sum(1 for u in g.players[p].discard if g.cr(u).d.song))


# 14-134 Jukebox
def _on_repeat(g, s, p, ctx):
    u = ctx.get("played")
    if u is None or "once:jukebox" in g.cr(s).used:
        return
    nm = g.cr(u).d.full_name
    if not any(x != u and g.cr(x).d.full_name == nm for x in g.players[p].discard):
        return
    t = choose(g, p, [x for x in g.chars(p) if g.cr(x).exerted], "ready_target", may=True)
    if t is not None:
        g.c(s).used.add("once:jukebox")
        ready(g, t)
        cant(g, t, "quest")


# 14-139 Wasabi - Future Thinker
def _safety_first(g, s, p, ctx):
    if g.drop_used:
        for u in g.chars(p):
            if u != s:
                until(g, u, "kw:resist", 1, p)
                until(g, u, "kw:ward", 1, p)


# 14-152 Thomas O'Malley - Savvy Vagabond
def _lucky_break(g, s, p, ctx):
    tops = [(q, reveal_top(g, q)) for q in (p, g.opp(p))]
    tops = [(q, u) for q, u in tops if u is not None]
    if not tops:
        return
    hi = max(g.cr(u).d.cost for _, u in tops)
    for q, u in tops:
        if g.cr(u).d.cost == hi:
            g.move(u, "hand")
        else:
            to_bottom(g, u)


# 14-153 Duchess - Cosmopolitan Cat
def _upper_crust(g, s, u):
    if u != s:
        return 0
    p = g.cr(s).owner
    mine = max((g.cr(x).d.cost for x in g.chars(p)), default=-1)
    theirs = max((g.cr(x).d.cost for x in g.chars(1 - p)), default=-1)
    return 1 if mine >= theirs and mine >= 0 else 0


# 14-155 Minnie Mouse - Urban Visionary
def _all_by_design(g, s, p, ctx):
    pl = g.players[p]
    if not g.cr(s).exerted or pl.hand or len(pl.inkwell) < 8:
        return
    x = decide(g, p, "look_take", pl.inkwell, max(pl.inkwell, key=lambda u: g.cr(u).d.cost), uid=s)
    g.move(x, "hand")
    for u in pl.inkwell:
        g.c(u).exerted = True


# 14-156 Ariel - Collector of Oddities
def _one_of_a_kind(g, s, p, ctx):
    u = ctx.get("played")
    if u is not None and g.cr(u).d.type == "item" and _unique_item(g, p, u):
        draw(g, p)


# 14-157 Cinderella - Unintentional Icon
def _bespoke_design(g, s, p, ctx):
    top = g.players[p].deck[:2]
    if len(top) < 2:
        return
    from .ai import card_value_in_hand
    keep, ink = sorted(top, key=lambda u: -card_value_in_hand(g, u))
    to_ink(g, ink)
    if g.cr(keep).d.cost > len(g.players[p].inkwell) + 2:
        to_bottom(g, keep)


# 14-158 Baymax - Amped Up: 'Shift: Remove 2 ink drops'
def _baymax_pay(g, s, p, ctx):
    pl = g.players[p]
    if ctx.get("shifted") and pl.ink_drops >= 2:
        pl.ink_drops -= 2


# 14-160 Clarabelle - Out for a Stroll
def _improve_the_view(g, s, p, ctx):
    t = choose(g, p, items(g, g.opp(p)), "banish_target", may=True)
    if t is not None:
        q = g.cr(t).owner
        banish(g, t)
        ink_top(g, q)


# 14-163 Everything Else Is Obsolete
def _obsolete(g, s, p, ctx):
    from .ai import card_value_in_hand
    top = sorted(g.players[p].deck[:3], key=lambda u: -card_value_in_hand(g, u))
    if not top:
        return
    to_ink(g, top[-1])
    if len(top) == 3:
        to_bottom(g, top[1])


# 14-164 Intense Research
def _intense_research(g, s, p, ctx):
    n = 5 if g.drop_used else 2
    _look_take(g, p, n, lambda dd: True)


# 14-168 Spyglass Hat
def _hat_couture(g, s, p, ctx):
    u = ctx.get("played", s)
    if u is None or g.cr(u).d.type != "item" or not _unique_item(g, p, u):
        return
    hand = g.players[p].hand
    if hand:
        x = g.ask(p, "ink_from_hand", list(hand), may=True)
        if x is not None:
            to_ink(g, x)


# 14-169 Upgraded Chem Purse
def _pockets_pay(g, s):
    p = g.cr(s).owner
    its = [u for u in items(g, p) if u != s]
    banish(g, decide(g, p, "item_cost", its, min(its, key=lambda u: g.cr(u).d.cost), uid=s))


# 14-196 Tiana - Party Hostess
def _ideal_venue(g, s, p, ctx):
    draw(g, p, 2)
    hand = g.players[p].hand
    locs = [u for u in hand if g.cr(u).d.type == "location"]
    if locs:
        x = decide(g, p, "play_free", locs, max(locs, key=lambda u: g.cr(u).d.cost), uid=s)
        g.move(x, "discard")
        play_free(g, p, x)
    else:
        discard_own(g, p)


# 14-200 People Gonna Come Here
def _people_gonna_come(g, s, p, ctx):
    pl = g.players[p]
    opts = [u for u in pl.hand + pl.discard if g.cr(u).d.type == "location"]
    x = best_free(g, p, opts, may=False)
    if x is None:
        return
    play_free(g, p, x)
    if g.cr(x).zone == "play":
        for u in g.singers:
            if g.cr(u).zone == "play":
                move_to(g, u, x)


# 14-201 Hyperia City Express
def _easy_commute(g, s, p, ctx):
    loc = best_location(g, p)
    opts = [u for u in g.chars(p) if g.cr(u).at != loc]
    if loc is not None and opts:
        move_to(g, decide(g, p, "move_to_location", opts, max(opts, key=lambda u: (not g.cr(u).exerted, g.cr(u).d.lore)),
                          uid=s), loc)


def _hyperia(g, u):
    return "Hyperia City" in g.cr(u).d.name


_DROP_ONCE = lambda key: (lambda g, s, p, c: (g.c(s).used.add(key), _drop(g, p)) if prev(c) == s and c.get("loc") is not None
                          and key not in g.cr(s).used else None)


CARDS5 = {
    "13-78": {"FORTIFYING MEAL": stat("FORTIFYING MEAL", "kw:resist", lambda g, s, u: 1 if u != s and g.cr(s).exerted
                                      and g.active != g.cr(s).owner and g.cr(u).owner == g.cr(s).owner
                                      and g.has_class(u, "Hunny") else 0)},
    "13-79": {"BASE CAMP": stat("BASE CAMP", "str", lambda g, s, u: 1 if g.cr(u).owner == g.cr(s).owner
                                and g.cr(u).d.type == "character" and at(g, u) is not None else 0),
              "GOOD LEADERSHIP": on(("your_quests", None, False), lambda g, s, p, c: lore(g, p, 1)
                                    if g.strength(prev(c)) >= 4 else None, "GOOD LEADERSHIP")},
    "13-82": {"ASSISTING THE ELDERLY BADGE": on("quest", lambda g, s, p, c: _move_pair(g, s, p),
                                                "ASSISTING THE ELDERLY BADGE")},
    "13-86": {"JUST HOW I LIKE IT": A(("static",), [("flag", "all_inkable", None), NOOP], "JUST HOW I LIKE IT")},
    "13-88": {"BACK TO THE NEST": on("quest", _back_to_nest, "BACK TO THE NEST")},
    "13-89": {"CLEVER TRICK": on("ev:challenge", _clever_trick, "CLEVER TRICK")},
    "13-93": {"MUMMY'S BACK": on("self_discarded", _mummys_back, "MUMMY'S BACK")},
    "13-95": {"THE CALL OF ADVENTURE": act(lambda g, s, p, c: (until(g, s, "lore", 1, p), until(g, s, "kw:evasive", 1, p)),
                                           "THE CALL OF ADVENTURE", discard=1)},
    "13-98": {"OUTDOOR SKILLS": [
        stat("OUTDOOR SKILLS", "lore", lambda g, s, u: 1 if at(g, s) is not None and g.cr(u).at == at(g, s) else 0),
        stat("OUTDOOR SKILLS", "kw:evasive", lambda g, s, u: 1 if at(g, s) is not None and g.cr(u).at == at(g, s) else 0)]},
    "13-99": {"THINKING OF YOU": A(("static",), [("flag", "banish_to_ink", None)], "THINKING OF YOU")},
    "13-100": {"FRESH START": on("ev:discard", _fresh_start, "FRESH START")},
    "13-102": {"Deal 2 damage to chosen character. This damage": on("action", lambda g, s, p, c: [
        g.deal_damage(t, 2, source=s, ignore_resist=True) for t in [choose_char(g, p, "opp", kind="damage")]
        if t is not None], "Piercing Attack")},
    "13-106": {"NEW MEMORIES": act(lambda g, s, p, c: _reveal_take(g, p, lambda d: d.type != "character" or named(d, "Kevin")),
                                   "NEW MEMORIES", ink=1, exert=True)},
    "13-107": {"REGENERATE": act(_regenerate, "REGENERATE", ink=1, exert=True, can=_vine_pod_can)},
    "13-109": {"FOLLOW ME!": on("quest", _follow_me, "FOLLOW ME!")},
    "13-113": {"MOVING PARTNER": on(("you_play", "location", None, True), _moving_partner, "MOVING PARTNER"),
               "ADVENTURE AWAITS": on("quest", lambda g, s, p, c: draw(g, p, g.lore_value(at(g, s)))
                                      if at(g, s) is not None else None, "ADVENTURE AWAITS")},
    "13-116": {"HUP, TWO, THREE, FOUR": on("quest", lambda g, s, p, c: _move_self(g, s, p), "HUP, TWO, THREE, FOUR")},
    "13-120": {"INTIMIDATING CHARGE": on("challenges", lambda g, s, p, c: (lore(g, p, 2), lose(g, g.opp(p), 2))
                                         if prev(c) is not None and g.cr(prev(c)).d.type == "character" else None,
                                         "INTIMIDATING CHARGE")},
    "13-125": {"KARAOKE QUEEN": on("ev:sing", lambda g, s, p, c: (g.c(s).used.add("once:karaoke"), lore(g, p, 3))
                                   if prev(c) == s and "once:karaoke" not in g.cr(s).used else None, "KARAOKE QUEEN")},
    "13-126": {"PROTECTIVE CHARGE": on("challenges", _protective_charge, "PROTECTIVE CHARGE")},
    "13-127": {"KID-TASTROPHE!": on("challenges", lambda g, s, p, c: banish(g, prev(c)) if prev(c) is not None and
                                    g.cr(prev(c)).d.type == "character" and g.strength(prev(c)) <= 3 else None,
                                    "KID-TASTROPHE!")},
    # exerting your inkwell turns on RILED UP (Rush while all cards in your inkwell are exerted): a real choice,
    # asked as one; the fixed rule (and the default answer) is to decline
    "13-128": {"FEARSOME GLARE": on("play", _fearsome_glare, "FEARSOME GLARE")},
    "13-132": {"INSPIRING DANCE": on("quest", lambda g, s, p, c: [setattr(g.c(u), "exerted", False)
                                                                  for u in g.players[p].inkwell], "INSPIRING DANCE")},
    "13-133": {"INCREDIBLE TACTICS": [on("quest", lambda g, s, p, c: draw(g, p, len(g.cr(s).under)), "INCREDIBLE TACTICS"),
                                      on("challenges", lambda g, s, p, c: draw(g, p, len(g.cr(s).under)), "INCREDIBLE TACTICS")]},
    "13-137": {"Shuffle your deck, then reveal": on("action", _prophetic_vision, "Prophetic Vision")},
    "13-139": {"ERRATIC SCREAMS": act(_erratic_screams, "ERRATIC SCREAMS", ink=2, exert=True)},
    "13-140": {"FLOAT AWAY": [on("play", _balloons, "FLOAT AWAY"),
                              stat("FLOAT AWAY", "kw:evasive", lambda g, s, u: 1 if _linked(g, s, u) else 0)]},
    "13-142": {"MOVING DAY": act(_moving_day, "MOVING DAY",
                                 can=lambda g, u: any(g.cr(x).at == u for x in g.chars(g.cr(u).owner))
                                 and len(locations(g, g.cr(u).owner)) >= 2)},
    # open information about the opponent's next card: the sim's AI does not use it
    "13-145": {"ALWAYS": A(("static",), [NOOP], "ALWAYS")},
    "13-146": {"MINOR TRICKERY": on("play", _draw_bottom, "MINOR TRICKERY"),
               "AGE OF INCONVENIENCE": on("banished", lambda g, s, p, c: to_bottom(g, s) if g.cr(s).zone == "discard"
                                          else None, "AGE OF INCONVENIENCE")},
    "13-147": {"EVIL DESIGN": on("play+quest", _evil_design, "EVIL DESIGN")},
    "13-148": {"DREAMING OF MORE": A(("static",), [("flag", "shift_discount", None)], "DREAMING OF MORE")},
    "13-157": {"HEALING HANDS": on("play", _healing_hands, "HEALING HANDS")},
    "13-158": {"INKFLOW": on("ev:banished", lambda g, s, p, c: ink_top(g, p) if _floodborn_banished(g, p, c) else None,
                             "INKFLOW")},
    "13-162": {"USEFUL GEAR": on(("you_play", "item", None, True), _scry1, "USEFUL GEAR"),
               "FIND THAT BIRD!": on("quest", _find_that_bird, "FIND THAT BIRD!")},
    "13-163": {"THE BOTTOM LINE": [
        stat("THE BOTTOM LINE", "lore", lambda g, s, u: 2 if u == s and len(g.players[g.cr(s).owner].inkwell) >
             len(g.players[1 - g.cr(s).owner].inkwell) else 0),
        stat("THE BOTTOM LINE", "kw:ward", lambda g, s, u: 1 if u == s and len(g.players[g.cr(s).owner].inkwell) >
             len(g.players[1 - g.cr(s).owner].inkwell) else 0)]},
    "13-166": {"Each player puts the top 2": on("action", lambda g, s, p, c: [ink_top(g, q) for q in (p, g.opp(p))
                                                                              for _ in range(2)], "Power Surge")},
    "13-170": {"WHO'S THERE?": act(_whos_there, "WHO'S THERE?", ink=2, exert=True)},
    "13-171": {"REJUVENATING FLOURISH": act(_rejuvenating, "REJUVENATING FLOURISH", exert=True,
                                            can=lambda g, u: any(g.cr(x).damage for x in g.chars(g.cr(u).owner)))},
    "13-172": {"COPYCAT": act(lambda g, s, p, c: (ink_top(g, p), ink_top(g, g.opp(p))), "COPYCAT", exert=True)},
    "13-174": {"INVOKE HUNNY": act(lambda g, s, p, c: _reveal_take(g, p, lambda d: d.has_class("Hunny") or "Hunny" in d.name),
                                   "INVOKE HUNNY", ink=2, exert=True)},
    "13-176": {"HEROIC SYNERGY": [on("play", _heroic_synergy, "HEROIC SYNERGY"),
                                  on(("you_play", "character", "Hero", True), _heroic_synergy, "HEROIC SYNERGY")]},
    "13-179": {"BOTANICAL EVIL": on("play", _botanical_evil, "BOTANICAL EVIL")},
    "13-189": {"WE CAN WORK THIS OUT": on("ev:chosen", _we_can_work_this_out, "WE CAN WORK THIS OUT")},
    "13-191": {"PICKUP!": act(_heroic_synergy, "PICKUP!", ink=1)},
    "13-192": {"DEMOLISH": [on("play", lambda g, s, p, c: [banish(g, t) for t in [choose(g, p, items(g, g.opp(p)),
                                                           "banish_target", may=True)] if t is not None], "DEMOLISH"),
                            on(("you_play", "character", "Floodborn", True), lambda g, s, p, c: [banish(g, t) for t in [
                                choose(g, p, items(g, g.opp(p)), "banish_target", may=True)] if t is not None], "DEMOLISH")]},
    "13-194": {"FILL THE RANKS": on("ev:banished", lambda g, s, p, c: draw(g, p) if g.active != p and
                                    _floodborn_banished(g, p, c) else None, "FILL THE RANKS")},
    "13-195": {"NO ESCAPE": [stat("NO ESCAPE", "kw:challenger", lambda g, s, u: 2 if u == s and
                                  g.players[g.cr(s).owner].hand_discarded_turn else 0),
                             A(("static",), [("flag", "challenge_ready", ("fn", lambda g, s, c:
                                                                         g.players[g.cr(s).owner].hand_discarded_turn > 0))],
                               "NO ESCAPE")]},
    "13-196": {"RETURN ON INVESTMENT": on("play", _return_on_investment, "RETURN ON INVESTMENT")},
    "13-197": {"HOSTILE SWARM": on("ev:banished", lambda g, s, p, c: [damage(g, u, 1, s) for u in g.chars(g.opp(p))]
                                   if g.active != p and _floodborn_banished(g, p, c) else None, "HOSTILE SWARM")},
    "13-199": {"Your characters and locations gain Resist": on("action", lambda g, s, p, c: [
        until(g, u, "kw:resist", 1, p) for u in g.players[p].play if g.cr(u).d.type in ("character", "location")],
        "We'll Save Our Village")},
    "13-200": {"Deal 2 damage to chosen character. During": [
        on("action", lambda g, s, p, c: [damage(g, t, 2, s) for t in [choose_char(g, p, "opp", kind="damage")]
                                         if t is not None], "Look What You've Done"),
        on("self_discarded", _mummys_back, "Look What You've Done")]},
    "13-202": {"Your Floodborn characters gain Resist +2": on("action", lambda g, s, p, c: [
        (tmp(g, u, "kw:resist", 2), g.c(u).tmp.__setitem__("challenge_ready", True)) for u in g.chars(p)
        if g.has_class(u, "Floodborn")], "Attack of the Vine!")},
    "13-203": {"Deal 1 damage to each opposing character and location": on("action", _windstorm, "Windstorm")},
    "13-204": {"FOUND EQUIPMENT": act(lambda g, s, p, c: [until(g, t, "kw:resist", 1, p) for t in [choose_char(g, p, "own")]
                                                          if t is not None], "FOUND EQUIPMENT", exert=True,
                                      can=lambda g, u: g.players[g.cr(u).owner].hand_discarded_turn > 0)},
    "13-206": {"METAMORPHOSIS": act(lambda g, s, p, c: draw(g, p), "METAMORPHOSIS", ink=1, exert=True,
                                    can=lambda g, u: _fx(g, 0, "ch_banished") or _fx(g, 1, "ch_banished"))},
    "13-207": {"ROOT OF POWER": on("ev:moved", _root_of_power, "ROOT OF POWER")},
    "14-3": {"Best Night Ever": stat("Best Night Ever", "lore", lambda g, s, u: 1 if u == s and any(
        x != s and g.cr(x).d.singer is not None for x in g.chars(g.cr(s).owner)) else 0)},
    "14-10": {"Crowd Pleaser": on("ev:sing", lambda g, s, p, c: lore(g, p, 1) if prev(c) == s else None, "Crowd Pleaser")},
    "14-11": {"RESTRICTED ROUTE": on("quest", lambda g, s, p, c: [until(g, t, "must_quest", 1, p) for t in
                                                                  [choose_char(g, p, "opp", may=True)] if t is not None],
                                     "RESTRICTED ROUTE")},
    "14-17": {"BACKUP SINGERS": on(("you_play", "song", None, True), lambda g, s, p, c: (
                  g.c(s).used.add("once:backup"), discard_to_hand(g, p, lambda d: d.type == "character" and d.singer is not None))
                  if "once:backup" not in g.cr(s).used else None, "BACKUP SINGERS"),
              "PERFECT HARMONY": stat("PERFECT HARMONY", "lore", lambda g, s, u: sum(
                  1 for x in g.chars(g.cr(s).owner) if x != s and g.cr(x).d.singer is not None) if u == s else 0)},
    "14-19": {"MELODIC REFRAIN": on("play", _melodic_refrain, "MELODIC REFRAIN")},
    "14-20": {"Hide and Seek": act(lambda g, s, p, c: [g.move(u, "hand") if g.cr(u).d.type == "character" else to_bottom(g, u)
                                                       for u in g.players[p].deck[:2]], "Hide and Seek", exert=True)},
    "14-21": {"Share the Music": [
        stat("Share the Music", "lore", lambda g, s, u: 1 if u == s and _song_in_discard(g, g.cr(s).owner) else 0),
        stat("Share the Music", "sing", lambda g, s, u: max(0, 3 - g.cr(s).d.cost) if u == s
             and _song_in_discard(g, g.cr(s).owner) else 0)]},
    "14-27": {"Chosen opponent reveals their hand and discards each": on("action", _shed_load, "Shed Your Weary Load")},
    "14-28": {"Look at the top 9 cards": on("action", lambda g, s, p, c: _look_take(
        g, p, 9, lambda d: d.type == "character" and d.singer is not None, take=3), "Never Too Far Apart")},
    "14-29": {"For the rest of this turn, you may play characters from your discard": on("action", _remember_me, "Remember Me")},
    "14-30": {"Return up to 2 character cards": on("action", lambda g, s, p, c: [
        discard_to_hand(g, p, lambda d: d.type == "character" and d.cost <= 2) for _ in range(2)], "Never Gonna Let You Cry")},
    "14-31": {"From the Heart": act(lambda g, s, p, c: [tmp(g, t, "sing", 2) for t in [choose_char(g, p, "own")]
                                                        if t is not None], "From the Heart", ink=1, exert=True)},
    "14-33": {"FAMILIAL DUTY": [act(lambda g, s, p, c: [(until(g, t, "str", -1, p), until(g, t, "cant_sing", 1, p))
                                                        for t in [choose_char(g, p, "opp")] if t is not None],
                                    "FAMILIAL DUTY", ink=1, exert=True),
                                A(("static",), [NOOP], "FAMILIAL DUTY")]},
    "14-34": {"WELCOME TO TOWN": on("ev:moved", lambda g, s, p, c: [(_drop(g, q), lore(g, q, 1)) for q in (p, g.opp(p))]
                                    if _moved_here(g, s, p, c, "once:welcome") else None, "WELCOME TO TOWN")},
    "14-44": {"DISTANT MEMORY": on("ev:mill", lambda g, s, p, c: (g.c(s).used.add("coco"), tmp(g, s, "lore", 1))
                                   if c.get("player") == p and "coco" not in g.cr(s).used else None, "DISTANT MEMORY")},
    "14-51": {"Let Me Through": on("play", _let_me_through, "Let Me Through")},
    "14-53": {"WHEN NIGHT FALLS": act(_when_night_falls, "WHEN NIGHT FALLS", discard=1,
                                      can=lambda g, u: g.cr(u).damage > 0 and bool(g.chars(1 - g.cr(u).owner)))},
    "14-55": {"Picture Perfect": on("quest", _picture_perfect, "Picture Perfect")},
    "14-59": {"UPPER HAND": on("play", lambda g, s, p, c: draw(g, p, 2) if g.drop_used else None, "UPPER HAND"),
              "BAUBLE GAME": on("ev:drop_removed", lambda g, s, p, c: (g.c(s).used.add("once:bauble"), draw(g, p))
                                if c.get("player") == p and my_turn(g, p) and "once:bauble" not in g.cr(s).used else None,
                                "BAUBLE GAME")},
    "14-63": {"Choose 2 characters of yours": on("action", _un_poco_loco, "Un Poco Loco")},
    "14-66": {"Magic Touch": act(lambda g, s, p, c: g.players[p].discounts.append(1), "Magic Touch", exert=True,
                                 can=lambda g, u: bool(_pairs(g, g.cr(u).owner)))},
    "14-67": {"THE LATEST TREND": act(lambda g, s, p, c: _drop(g, p), "THE LATEST TREND", exert=True,
                                      can=lambda g, u: g.players[0].quested_turn + g.players[1].quested_turn > 0)},
    "14-68": {"Open for Business": on("ev:moved", lambda g, s, p, c: (draw(g, p), lore(g, p, 1))
                                      if _moved_here(g, s, p, c, "once:shop") else None, "Open for Business")},
    "14-71": {"TURBO THRUSTERS": on("play", lambda g, s, p, c: [until(g, t, "kw:evasive", 1, p) for t in
                                                                [choose_char(g, p, "own")] if t is not None]
                                    if may_pay(g, p, s, 1) else None, "TURBO THRUSTERS")},
    "14-75": {"CITY ADVENTURES": on("play", lambda g, s, p, c: _reveal_take(g, p, lambda d: d.type == "action" or (
        d.type == "item" and named(d, "Belle's City Guide"))), "CITY ADVENTURES")},
    "14-81": {"ONE-SIDED DEAL": on("play", _one_sided_deal, "ONE-SIDED DEAL")},
    "14-84": {"Scrumptious!": act(lambda g, s, p, c: _drop(g, p), "Scrumptious!", ink=1,
                                  other_exert=lambda g, s, u: g.cr(u).d.type == "item" and named(g.cr(u).d, "Leaning Tower of Cheese-a"))},
    "14-86": {"RADICAL RESOURCES": [on("play", lambda g, s, p, c: _drop(g, p), "RADICAL RESOURCES"),
                                    on(("you_play", "character", "Super", True), lambda g, s, p, c: _drop(g, p),
                                       "RADICAL RESOURCES")]},
    "14-90": {"Hyperia City Tips": on("ev:exert", _city_tips, "Hyperia City Tips"),
              "Hyperia City Secrets": on(("you_play", "action", None, True), _city_secrets, "Hyperia City Secrets")},
    "14-92": {"Great Find": stat("Great Find", "kw:resist", lambda g, s, u: 2 if u == s and g.active != g.cr(s).owner else 0)},
    "14-93": {"ADVANCED CHEMISTRY": on("play+quest", _advanced_chemistry, "ADVANCED CHEMISTRY")},
    "14-94": {"Deal 3 damage to chosen character. If that character has damage": on("action", lambda g, s, p, c: [
        damage(g, t, 5 if g.cr(t).damage else 3, s) for t in [choose_char(g, p, "opp", kind="damage")] if t is not None],
        "Air Drop")},
    "14-97": {"Chosen opponent chooses one:": on("action", _this_is_business, "This Is Business"),
              "• They reveal their hand": NOTHING, "• You draw a card": NOTHING},
    "14-98": {"Until the start of your next turn, chosen opposing character gains Reckless": on("action", lambda g, s, p, c: [
        until(g, t, "kw:reckless", 1, p) for t in [choose_char(g, p, "opp")] if t is not None], "Flippant Taunt")},
    "14-100": {"Insider Info": act(lambda g, s, p, c: lore(g, p, 1), "Insider Info", exert=True,
                                   can=lambda g, u: g.players[g.cr(u).owner].played_types.get("action", 0) > 0)},
    "14-101": {"EXTRA CHEESY": stat("EXTRA CHEESY", "kw:ward", lambda g, s, u: 1 if g.cr(u).owner == g.cr(s).owner
                                    and g.cr(u).d.type == "item" and sum(1 for x in items(g, g.cr(s).owner)
                                                                          if named(g.cr(x).d, "Leaning Tower of Cheese-a")) >= 4 else 0)},
    "14-103": {"AIMLESS WANDERING": act(_aimless, "AIMLESS WANDERING",
                                        can=lambda g, u: at(g, u) is not None and len(locations(g, g.cr(u).owner)) >= 2)},
    "14-104": {"DREAM COME TRUE": on("play", lambda g, s, p, c: _reveal_take(g, p, lambda d: d.song or (
        d.type == "character" and d.singer is not None)), "DREAM COME TRUE")},
    "14-106": {"Big Hit": [on("quest", _big_hit, "Big Hit"), on("ev:sing", _big_hit_sing, "Big Hit")]},
    "14-107": {"Keep 'Em Coming": act(lambda g, s, p, c: setattr(g, "turn_fx", g.turn_fx + ((p, "ch_drop"),)),
                                      "Keep 'Em Coming", ink=6)},
    "14-118": {"Top the Charts": stat("Top the Charts", "lore", lambda g, s, u: 1 if u == s and
                                      _song_in_discard(g, 1 - g.cr(s).owner) else 0)},
    "14-121": {"Feel the Music": [
        stat("Feel the Music", "lore", lambda g, s, u: 1 if u == s and _song_in_discard(g, g.cr(s).owner) else 0),
        stat("Feel the Music", "kw:evasive", lambda g, s, u: 1 if u == s and _song_in_discard(g, g.cr(s).owner) else 0)]},
    "14-124": {"TODAY'S THE DAY": on("play", lambda g, s, p, c: _move_pair(g, s, p, ("lore", 1)), "TODAY'S THE DAY")},
    "14-125": {"TWIN BLADES": on("ev:damage", _twin_blades, "TWIN BLADES")},
    "14-126": {"HARSH CRITIQUE": on(("opp_play", "character"), _harsh_critique, "HARSH CRITIQUE")},
    "14-127": {"Way of the Hero": on("play", lambda g, s, p, c: [(tmp(g, t, "str", 2), tmp(g, t, "ch_draw", 1)) for t in
                                                                 [choose_char(g, p, "own")] if t is not None], "Way of the Hero")},
    "14-131": {"Put the top 3 cards of your deck into your discard. Chosen": on("action", _goodbye,
                                                                               "Though I Have to Say Goodbye")},
    "14-134": {"ON REPEAT": on(("you_play", "song", None, True), _on_repeat, "ON REPEAT")},
    "14-139": {"SAFETY FIRST": on("play", _safety_first, "SAFETY FIRST")},
    "14-152": {"LUCKY BREAK": on("quest", _lucky_break, "LUCKY BREAK")},
    "14-153": {"UPPER CRUST": stat("UPPER CRUST", "lore", _upper_crust),
               "PROPER ETIQUETTE": on("quest", _scry1, "PROPER ETIQUETTE")},
    "14-155": {"ALL BY DESIGN": on("end", _all_by_design, "ALL BY DESIGN")},
    "14-156": {"One of a Kind": on(("you_play", "item", None, True), _one_of_a_kind, "One of a Kind"),
               "Personal Collection": stat("Personal Collection", "lore", lambda g, s, u: len(
                   {g.cr(x).d.name for x in items(g, g.cr(s).owner)}) if u == s else 0)},
    "14-157": {"BESPOKE DESIGN": on("end", _bespoke_design, "BESPOKE DESIGN")},
    "14-158": {"Shift Remove 2 ink drops": [A(("static",), [("shift_fn", lambda g, u, base: 0 if
                                                             g.players[g.cr(u).owner].ink_drops >= 2 else base)], "Shift"),
                                            on("play", _baymax_pay, "Shift")],
               # Supercharge is in Game.get_drop
               "Supercharge": NOTHING},
    "14-160": {"Improve the View": on("play", _improve_the_view, "Improve the View")},
    "14-163": {"Look at the top 3 cards of your deck. Put one into your inkwell": on("action", _obsolete,
                                                                                    "Everything Else Is Obsolete")},
    "14-164": {"Look at the top 2 cards of your deck, then put one": on("action", _intense_research, "Intense Research")},
    "14-168": {"HAT COUTURE": [on("play", _hat_couture, "HAT COUTURE"),
                               on(("you_play", "item", None, True), _hat_couture, "HAT COUTURE")]},
    "14-169": {"IT'S GOT POCKETS!": act(lambda g, s, p, c: _look_take(g, p, 4, lambda d: d.type == "item"),
                                        "IT'S GOT POCKETS!", ink=1, exert=True, pay=_pockets_pay,
                                        can=lambda g, u: any(x != u for x in items(g, g.cr(u).owner)))},
    "14-170": {"Break Time": on("here_quests", lambda g, s, p, c: (g.c(s).used.add("once:break"), discard_to_hand(
        g, p, lambda d: d.type == "item")) if g.has_class(prev(c), "Super") and "once:break" not in g.cr(s).used else None,
        "Break Time")},
    "14-171": {"Take... Your... Time": aflag("Take... Your... Time", "no_kw:rush", lambda g, s, u, c: True)},
    "14-172": {"Magical Travel": on("play", lambda g, s, p, c: _move_self(g, s, p), "Magical Travel"),
               "Arcane Deliveries": on("ev:moved", _DROP_ONCE("once:arcane"), "Arcane Deliveries")},
    "14-183": {"I Know These Streets": on("quest", lambda g, s, p, c: _move_self(g, s, p, lambda x: _hyperia(g, x)),
                                          "I Know These Streets")},
    "14-187": {"A LITTLE TREAT": [on("quest", lambda g, s, p, c: _drop(g, p) if _fx(g, g.opp(p), "damaged") else None,
                                     "A LITTLE TREAT"), A(("static",), [NOOP], "A LITTLE TREAT")]},
    "14-188": {"Payment Up Front": [
        flag("Payment Up Front", "cant_quest", cond(lambda g, s, c: not _fx(g, g.cr(s).owner, "got_drop"))),
        flag("Payment Up Front", "cant_challenge", cond(lambda g, s, c: not _fx(g, g.cr(s).owner, "got_drop")))]},
    "14-193": {"VICTORY PURSE": on("banishes", lambda g, s, p, c: (draw(g, p), _drop(g, p)) if my_turn(g, p) else None,
                                   "VICTORY PURSE")},
    "14-195": {"NEW INCENTIVE": on("play", lambda g, s, p, c: [g.c(t).tmp.__setitem__("challenge_ready", True) for t in
                                                               [choose_char(g, p, "own")] if t is not None], "NEW INCENTIVE")},
    "14-196": {"IDEAL VENUE": on("play", _ideal_venue, "IDEAL VENUE")},
    "14-197": {"Deal 2 damage to chosen character. If you removed": on("action", lambda g, s, p, c: [
        damage(g, t, 5 if g.drop_used else 2, s) for t in [choose_char(g, p, "opp", kind="damage")] if t is not None],
        "Jousting Match")},
    "14-200": {"Play a location from your hand or discard": on("action", _people_gonna_come, "People Gonna Come Here")},
    "14-201": {"EASY COMMUTE": act(_easy_commute, "EASY COMMUTE", exert=True,
                                   can=lambda g, u: bool(locations(g, g.cr(u).owner)))},
    "14-203": {"Free Souvenir": on("ev:moved", lambda g, s, p, c: _drop(g, p) if _moved_here(g, s, p, c, "once:souvenir")
                                   else None, "Free Souvenir")},
    "14-204": {"High Security": aflag("High Security", "cant_be_challenged", lambda g, s, u, c: g.cr(u).at == s)},
}
CARDS5["14-201"]["STYLISH CONVENIENCE"] = stat("STYLISH CONVENIENCE", "wp", lambda g, s, u: 2 if g.cr(u).owner == g.cr(s).owner
                                               and g.cr(u).d.type == "location" and _hyperia(g, u) else 0)

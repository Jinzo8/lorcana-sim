"""Hand-written abilities, Core sets 9-10 (part 1). See custom_kit.py for the helpers."""
from collections import Counter

from .custom_kit import (A, decide, decide_yes, py, E, T, run_text, on, act, flag, aflag, stat, cond, NOTHING, chars, prev,
                         choose, choose_char, may, may_pay, tmp, until, draw, lore, lose, ink_top, to_ink,
                         reveal_top, to_hand, to_bottom, shuffle_into_deck, discard_pick, discard_to_hand,
                         discard_own, opp_reveals_discards, play_free, best_free, ready, exert, cant, damage,
                         banish, move_to, locations, items, best_location, at, here, named, is_type, my_turn,
                         char_val)


# 9-0 Bruno Madrigal - Undetected Uncle
def _bruno(g, s, p, ctx):
    deck = g.players[p].deck
    if not deck:
        return
    counts = Counter(g.cr(u).d.full_name for u in deck)
    # "name a card": any name is legal, but only names left in the deck can hit; default: the likeliest card
    name = decide(g, p, "name_card", sorted(counts), counts.most_common(1)[0][0], uid=s)
    top = deck[0]
    if g.cr(top).d.full_name == name:
        g.move(top, "hand")
        lore(g, p, 3)


# 9-1 The Queen - Conceited Ruler
def _royal_summons(g, s, p, ctx):
    fodder = [u for u in g.players[p].hand if g.cr(u).d.type == "character"
              and (g.cr(u).d.has_class("Princess") or g.cr(u).d.has_class("Queen"))]
    back = [u for u in g.players[p].discard if g.cr(u).d.type == "character"]
    if not fodder or not back:
        return
    x = min(fodder, key=lambda u: g.cr(u).d.cost)
    best = max(back, key=lambda u: g.cr(u).d.cost)
    # "you may discard a Princess or Queen character card": the fixed rule discards the cheapest one, and only
    # when the discard holds a costlier character to return
    x = decide(g, p, "discard_cost", fodder, x if g.cr(best).d.cost > g.cr(x).d.cost else None, may=True, uid=s)
    if x is None:
        return
    g.move(x, "discard")
    discard_to_hand(g, p, lambda dd: dd.type == "character")


# 9-2 Pongo - Determined Father
def _twilight_bark(g, s, p, ctx):
    top = reveal_top(g, p)
    if top is None:
        return
    if g.cr(top).d.type == "character":
        g.move(top, "hand")
    else:
        to_bottom(g, top)


# 9-3 Stitch - Rock Star
def _adoring_fans(g, s, p, ctx):
    u = ctx.get("played")
    if u is None or g.cr(u).zone != "play" or g.cr(u).d.cost > 2 or g.cr(u).exerted:
        return
    if may(g, p, s):
        exert(g, u)
        draw(g, p)


# 9-18 Julieta Madrigal - Excellent Cook
def _signature_recipe(g, s, p, ctx):
    t = choose(g, p, [u for u in g.chars(p) + g.chars(g.opp(p)) if g.cr(u).damage], "heal", may=True)
    if t is not None:
        before = g.cr(t).damage
        g.heal(t, 2)
        if g.cr(t).damage < before:
            draw(g, p)


# 9-36 Rafiki - Mystical Fighter
def _ancient_skills(g, s, p, ctx):
    t = prev(ctx)
    if t is not None and g.has_class(t, "Hyena"):
        tmp(g, s, "shield")


# 9-44 Ursula - Voice Stealer
def _sing_for_me(g, s, p, ctx):
    o = g.opp(p)
    t = choose_char(g, p, "opp", lambda u: not g.cr(u).exerted)
    if t is None:
        return
    exert(g, t)
    songs = [u for u in g.players[p].hand if g.cr(u).d.song and g.cr(u).d.cost <= g.cr(t).d.cost]
    x = best_free(g, p, songs)
    if x is not None:
        play_free(g, p, x)


# 9-45 Dumbo - Ninth Wonder of the Universe: other Evasive characters gain '{E}, 1 {I} - draw, gain 1 lore'
def _making_history(g, s, p, ctx):
    draw(g, p)
    lore(g, p, 1)


# 9-54 Genie - Supportive Friend
def _three_wishes(g, s, p, ctx):
    if len(g.players[p].hand) <= 3 and may(g, p, s):
        shuffle_into_deck(g, s)
        draw(g, p, 3)


# 9-64 The Magic Feather: the chosen character is remembered on the item
def _feather_play(g, s, p, ctx):
    t = choose_char(g, p, "own")
    if t is not None:
        g.c(s).mods.append(("link", t, -9))


def _linked(g, s, u):
    return any(m[0] == "link" and m[1] == u for m in g.cr(s).mods)


# 9-69 Kuzco - Temperamental Emperor
def _no_touchy(g, s, p, ctx):
    cc = g.challenge_ctx
    if cc and cc[1] == s and g.cr(cc[0]).zone == "play":
        banish(g, cc[0])


# 9-74 Goofy - Set for Adventure
def _family_vacation(g, s, p, ctx):
    if prev(ctx) != s:
        return
    key = "once:famvac"
    if key in g.cr(s).used:
        return
    loc = ctx.get("loc")
    others = [u for u in g.chars(p) if u != s and g.cr(u).at != loc]
    if not others:
        return
    g.c(s).used.add(key)
    u = decide(g, p, "move_to_location", others, max(others, key=lambda x: g.cr(x).d.lore), uid=s)
    move_to(g, u, loc)
    draw(g, p)


# 9-87 Shenzi - Hyena Pack Leader
def _whats_the_hurry(g, s, p, ctx):
    if at(g, s) is not None:
        draw(g, p)


# 9-100 Family Fishing Pole
def _perfect_cast(g, s, p, ctx):
    t = choose(g, p, [u for u in g.chars(p) if g.cr(u).exerted], "return_to_hand")
    if t is not None:
        to_hand(g, t)
        lore(g, p, 2)


# 9-110 Powerline - World's Greatest Rock Star
def _mash_up(g, s, p, ctx):
    if prev(ctx) != s or "once:mashup" in g.cr(s).used:
        return
    g.c(s).used.add("once:mashup")
    top = g.players[p].deck[:4]
    songs = [u for u in top if g.cr(u).d.song and g.cr(u).d.cost <= 9]
    x = best_free(g, p, songs)
    for u in top:
        if u != x:
            to_bottom(g, u)
    if x is not None:
        play_free(g, p, x)


# 9-126 Mulan - Elite Archer
def _triple_shot(g, s, p, ctx):
    cc = g.challenge_ctx
    if ctx.get("source") != s or not cc or s not in cc or not my_turn(g, p) or ctx.get("chain"):
        return
    hit = prev(ctx)
    if hit is None or g.cr(hit).d.type != "character":
        return      # "deals damage to another character in a challenge": not when challenging a location
    n = ctx.get("amount", 0)
    pool = [u for u in g.chars(g.opp(p)) if u != hit]
    for _ in range(2):
        t = choose(g, p, pool, "damage", may=True, amount=n)
        if t is None:
            break
        pool.remove(t)
        damage(g, t, n, None)


# 9-127 Raya - Headstrong
def _note_to_self(g, s, p, ctx):
    if my_turn(g, p) and g.cr(s).zone == "play":
        ready(g, s)
        cant(g, s, "quest")


# 9-129 Tuk Tuk - Lively Partner
def _on_a_roll(g, s, p, ctx):
    loc = best_location(g, p)
    if loc is None:
        return
    move_to(g, s, loc)
    others = [u for u in g.chars(p) if u != s]
    if others:
        u = decide(g, p, "move_to_location", others, max(others, key=lambda x: (not g.cr(x).exerted, g.strength(x))),
                   uid=s, effect=("mods", (("mod", "str", 2),), "turn"))
        move_to(g, u, loc)
        tmp(g, u, "str", 2)


# 9-130 I2I
def _i2i(g, s, p, ctx):
    for q in (p, g.opp(p)):
        draw(g, q, 2)
        lore(g, q, 2)
    if len(g.singers) >= 2:
        for u in g.singers:
            ready(g, u)
            cant(g, u, "quest")


# 9-134 Medallion Weights
def _medallion(g, s, p, ctx):
    t = choose_char(g, p, "own")
    if t is not None:
        tmp(g, t, "str", 2)
        tmp(g, t, "ch_draw", 1)


# 9-135 Dinner Bell
def _dinner_bell(g, s, p, ctx):
    t = choose(g, p, [u for u in g.chars(p) if g.cr(u).damage], "banish_own")
    if t is not None:
        draw(g, p, g.cr(t).damage)
        banish(g, t)


# 9-143 Cruella De Vil - Style Icon
def _out_of_season(g, s, p, ctx):
    u = prev(ctx)
    if u is None or g.cr(u).d.type != "character" or g.cr(u).d.cost > 2 or not my_turn(g, p):
        return
    if "once:oos" in g.cr(s).used:
        return
    g.c(s).used.add("once:oos")
    ink_top(g, p)


# 9-149 The Queen - Mirror Seeker
def _calculating(g, s, p, ctx):
    from .ai import card_value_in_hand
    deck = g.players[p].deck
    top = deck[:3]
    top.sort(key=lambda u: -card_value_in_hand(g, u))
    deck[:len(top)] = top


# 9-150 Grand Pabbie - Oldest and Wisest
def _ancient_insight(g, s, p, ctx):
    u = prev(ctx)
    if u is not None and g.cr(u).owner == p and g.cr(u).d.type == "character":
        lore(g, p, 2)


# 9-157 Judy Hopps - Optimistic Officer
def _dont_call_me_cute(g, s, p, ctx):
    t = choose(g, p, items(g, g.opp(p)), "banish_target", may=True)
    if t is not None:
        q = g.cr(t).owner
        banish(g, t)
        draw(g, q)


# 9-167 Aurelian Gyrosensor
def _scry1(g, s, p, ctx):
    top = reveal_top(g, p)
    if top is not None and g.cr(top).d.cost > len(g.players[p].inkwell) + 2:
        to_bottom(g, top)


# 9-170 Motunui - Island Paradise
def _reincarnation(g, s, p, ctx):
    u = prev(ctx)
    if ctx.get("at") == s and u is not None and g.cr(u).zone == "discard" and g.cr(u).owner == p:
        to_ink(g, u)


# 9-175 Scar - Finally King
def _stick_with_me(g, s, p, ctx):
    if not g.cr(s).exerted:
        return
    allies = [u for u in g.chars(p) if g.has_class(u, "Ally")]
    if not allies:
        return
    t = decide(g, p, "pick_own", allies, max(allies, key=lambda u: g.strength(u) - char_val(g, u)), uid=s)
    n = g.strength(t)
    if n < 3:
        return
    draw(g, p, n)
    discard_own(g, p, 2)
    banish(g, t)


# 9-197 One Last Hope
def _one_last_hope(g, s, p, ctx):
    t = choose_char(g, p, "own")
    if t is not None:
        until(g, t, "kw:resist", 2, p)
        if g.has_class(t, "Hero"):
            g.c(t).tmp["challenge_ready"] = True


# 10-3 Rapunzel - Ready for Adventure
def _act_of_kindness(g, s, p, ctx):
    u = prev(ctx)
    if u is not None and g.cr(u).owner == p:
        until(g, u, "shield", 1, p)


# 10-18 Scrooge McDuck - Cavern Prospector
def _speculation(g, s, p, ctx):
    u = ctx.get("played")
    if u is not None and g.cr(u).zone == "play" and g.cr(u).d.boost is not None:
        g.put_under(u)


# 10-20 Simba - King in the Making
def _timely_alliance(g, s, p, ctx):
    top = reveal_top(g, p)
    if top is None:
        return
    if g.cr(top).d.type == "character":
        play_free(g, p, top)
        if g.cr(top).zone == "play":
            g.c(top).exerted = True
    else:
        to_bottom(g, top)


# 10-22 Della Duck - Returning Mother
def _here_to_help(g, s, p, ctx):
    t = choose(g, p, [u for u in g.chars(p) if g.cr(u).exerted and g.cr(u).d.boost is not None], "ready_target",
               may=True)
    if t is not None:
        ready(g, t)
        cant(g, t, "quest")
        cant(g, t, "challenge")


# 10-25 Gazelle - Ballad Singer
def _crowd_favorite(g, s, p, ctx):
    x = discard_pick(g, p, lambda dd: dd.song, "return_song")
    if x is not None:
        g.move(x, "deck")
        deck = g.players[p].deck
        deck.remove(x)
        deck.insert(0, x)


# 10-32 The Black Cauldron
def _cauldron_calls(g, s, p, ctx):
    x = discard_pick(g, p, lambda dd: dd.type == "character", "play_from_discard", may=False)
    if x is not None:
        g.move(x, "deck")
        g.players[p].deck.remove(x)
        g.c(x).zone = "under"
        g.c(s).under.append(x)


def _rise_and_join(g, s, p, ctx):
    # simplification: play the best affordable character from under the Cauldron right away
    while True:
        ink = g.ink_available(p)
        opts = [u for u in g.cr(s).under if g.cr(u).d.type == "character" and g.char_cost(p, u, g.cr(u).d.cost) <= ink]
        if not opts:
            return
        u = decide(g, p, "play_from_under", opts, max(opts, key=lambda x: g.cr(x).d.cost), may=True, uid=s)
        if u is None:
            return
        g.pay_ink(p, g.char_cost(p, u, g.cr(u).d.cost))
        play_free(g, p, u)


def _cauldron_can(g, s):
    return any(g.cr(u).d.type == "character" for u in g.cr(s).under)


# 10-36 The Horned King - Wicked Ruler
def _arise(g, s, p, ctx):
    u = prev(ctx)
    if u is not None and u != s and g.cr(u).zone == "discard" and g.cr(u).d.cost >= 3:
        g.move(u, "hand")
        discard_own(g, p)


# 10-41 Magica De Spell - Shadowy and Sinister
def _dark_incantation(g, s, p, ctx):
    o = g.opp(p)
    x = discard_pick(g, p, lambda dd: dd.type in ("character", "action"), "keep_card", may=True, who=o)
    if x is not None:
        shuffle_into_deck(g, x)


# 10-49 The Horned King - Triumphant Ghoul
def _left_discard(g, s, p, ctx):
    tmp(g, s, "left_discard")


# 10-55 Demona - Scourge of the Wyvern Clan
def _ad_saxum(g, s, p, ctx):
    for u in g.chars(g.opp(p)):
        exert(g, u)
    for q in (p, g.opp(p)):
        n = 3 - len(g.players[q].hand)
        if n > 0:
            draw(g, q, n)


# 10-62 Can't Hold It Back Anymore
def _cant_hold_it_back(g, s, p, ctx):
    t = choose_char(g, p, "opp")
    if t is None:
        return
    exert(g, t)
    total = 0
    for u in g.all_chars():
        if u != t and g.cr(u).damage:
            total += g.cr(u).damage
            g.c(u).damage = 0
    g.put_damage(t, total)


# 10-64 Performance Review
def _performance_review(g, s, p, ctx):
    opts = [u for u in g.chars(p) if not g.cr(u).exerted]
    if not opts:
        return
    t = decide(g, p, "ready_exert_own", opts, max(opts, key=lambda u: g.lore_value(u)), uid=s)
    n = g.lore_value(t)
    exert(g, t)
    draw(g, p, n)


# 10-67 Grimorum Arcanorum
def _doctrina(g, s, p, ctx):
    u = prev(ctx)
    if my_turn(g, p) and u is not None and g.cr(u).owner != p and g.cr(u).d.type == "character":
        lore(g, p, 1)


# 10-86 Megara - Secret Keeper
def _megara_challenged(g, s, p, ctx):
    if g.cr(s).under:
        discard_own(g, g.opp(p))


# 10-87 Goldie O'Gilt - Cunning Prospector
def _strike_gold(g, s, p, ctx):
    for q in (g.opp(p), p):
        x = discard_pick(g, p, lambda dd: dd.type == "location", "keep_card", may=True, who=q)
        if x is not None:
            to_bottom(g, x)
            lore(g, p, 1)
            return


# 10-91 Goofy - Emerald Champion
def _even_the_score(g, s, p, ctx):
    u = prev(ctx)
    cc = g.challenge_ctx
    if u is None or u == s or not cc or cc[1] != u or "emerald" not in g.cr(u).d.colors:
        return
    if g.cr(cc[0]).zone == "play":
        banish(g, cc[0])


# 10-100 Enigmatic Inkcaster
def _played_cards(g, p):
    pt = g.players[p].played_types
    return sum(pt.get(t, 0) for t in ("character", "action", "item", "location"))


# 10-101 Blessed Bagpipes
def _battle_anthem(g, s, p, ctx):
    t = ctx.get("target")
    if t is not None and g.cr(t).owner == p and g.cr(t).under:
        lore(g, p, 1)


# 10-104 Ares - God of War
def _call_to_battle(g, s, p, ctx):
    t = choose(g, p, [u for u in g.chars(p) if g.cr(u).exerted], "ready_target", may=True)
    if t is not None:
        ready(g, t)
        cant(g, t, "quest")


# 10-107 Raksha - Fearless Mother
def _on_patrol_cost(g, s, u, loc):
    return -1 if u == s and "once:patrol" not in g.cr(s).used else 0


def _on_patrol_used(g, s, p, ctx):
    if prev(ctx) == s:
        g.c(s).used.add("once:patrol")


# 10-109 Rama - Vigilant Father
def _protection_of_pack(g, s, p, ctx):
    u = ctx.get("played")
    if u is not None and g.cr(u).zone == "play" and g.cr(u).d.type == "character" and g.strength(u) >= 5 \
            and g.cr(s).exerted:
        ready(g, s)
        cant(g, s, "quest")


# 10-118 Hercules - Mighty Leader
def _not_challenged(g, u):
    cc = g.challenge_ctx
    return not (cc and u in cc)


# 10-124 Lady Tremaine - Sinister Socialite
def _expedient_schemes(g, s, p, ctx):
    if not g.cr(s).tmp.get("got_under"):
        return
    opts = [u for u in g.players[p].discard if g.cr(u).d.type == "action" and g.cr(u).d.cost <= 5]
    x = best_free(g, p, opts)
    if x is not None:
        play_free(g, p, x)
        if g.cr(x).zone == "discard":
            to_bottom(g, x)


def _mark_under(g, s, p, ctx):
    tmp(g, s, "got_under")


def _mark_any_under(g, s, p, ctx):
    tmp(g, s, "any_under")


# 10-127 Brom Bones - Burly Bully
def _rough_and_tumble(g, s, p, ctx):
    t = prev(ctx)
    if t is not None and g.strength(t) <= 2:
        lose(g, g.opp(p), 1)


# 10-128 Shere Khan - Fierce and Furious
def _wild_rage(g, s, p, ctx):
    ready(g, s)
    cant(g, s, "quest")


# 10-129 Next Stop, Olympus
def _next_stop(g, s, p, ctx):
    t = choose(g, p, [u for u in g.chars(p) if g.cr(u).exerted], "ready_target")
    if t is not None:
        ready(g, t)
        cant(g, t, "quest")
        tmp(g, t, "ch_lore", 1)


# 10-130 Get to Safety!
def _get_to_safety(g, s, p, ctx):
    opts = [u for u in g.players[p].discard if g.cr(u).d.type == "location" and g.cr(u).d.cost <= 3]
    x = best_free(g, p, opts, may=False)
    if x is not None:
        play_free(g, p, x)
    if any(named(g.cr(u).d, "Sleepy Hollow") for u in locations(g, p)):
        draw(g, p)


# 10-131 Time to Go!
def _time_to_go(g, s, p, ctx):
    t = choose(g, p, g.chars(p), "banish_own")
    if t is None:
        return
    n = 3 if g.cr(t).under else 2
    banish(g, t)
    draw(g, p, n)


# 10-135 The Bitterwood - Underground Forest
def _gather_resources(g, s, p, ctx):
    u = prev(ctx)
    if ctx.get("loc") == s and u is not None and g.strength(u) >= 5 and "once:bitter" not in g.cr(s).used:
        g.c(s).used.add("once:bitter")
        draw(g, p)


def _own_turn_flag(g, s):
    return my_turn(g, g.cr(s).owner)


CARDS1 = {
    "9-0": {"YOU JUST HAVE TO SEE IT": act(_bruno, "YOU JUST HAVE TO SEE IT", exert=True)},
    "9-1": {"ROYAL SUMMONS": on("start", _royal_summons, "ROYAL SUMMONS")},
    "9-2": {"TWILIGHT BARK": act(_twilight_bark, "TWILIGHT BARK", ink=2)},
    "9-3": {"ADORING FANS": on(("you_play", "character", None, True), _adoring_fans, "ADORING FANS")},
    "9-18": {"SIGNATURE RECIPE": on("play", _signature_recipe, "SIGNATURE RECIPE")},
    "9-34": {"UNDERWATER ACOUSTICS": stat("UNDERWATER ACOUSTICS", "sing", lambda g, s, u: 2 if g.cr(u).at == s else 0)},
    "9-36": {"ANCIENT SKILLS": on("challenges", _ancient_skills, "ANCIENT SKILLS")},
    "9-44": {"SING FOR ME": on("play", _sing_for_me, "SING FOR ME")},
    "9-45": {"MAKING HISTORY": act(_making_history, "MAKING HISTORY", ink=1,
                                   other_exert=lambda g, s, u: u != s and g.has_evasive(u))},
    "9-54": {"THREE WISHES": on("quest", _three_wishes, "THREE WISHES")},
    "9-64": {"NOW YOU CAN FLY!": [on("play", _feather_play, "NOW YOU CAN FLY!"),
                                  stat("NOW YOU CAN FLY!", "kw:evasive", lambda g, s, u: 1 if _linked(g, s, u) else 0)]},
    "9-69": {"NO TOUCHY!": on("banished_challenge", _no_touchy, "NO TOUCHY!")},
    "9-74": {"FAMILY VACATION": on("ev:moved", _family_vacation, "FAMILY VACATION")},
    "9-87": {"WHAT'S THE HURRY?": on("challenges", _whats_the_hurry, "WHAT'S THE HURRY?")},
    "9-90": {"YOU'LL NEVER EVEN MISS IT": on("play", lambda g, s, p, c: opp_reveals_discards(g, p, lambda d: d.song),
                                             "YOU'LL NEVER EVEN MISS IT")},
    "9-100": {"THE PERFECT CAST": act(_perfect_cast, "THE PERFECT CAST", ink=1, exert=True, banish_self=True,
                                      can=lambda g, u: any(g.cr(x).exerted for x in g.chars(g.cr(u).owner)))},
    "9-110": {"MASH-UP": on("ev:sing", _mash_up, "MASH-UP")},
    "9-117": {"ELECTRIC MOVE": stat("ELECTRIC MOVE", "kw:rush", lambda g, s, u: 1 if u == s and my_turn(g, g.cr(s).owner)
                                    and g.players[g.cr(s).owner].played_types.get("song", 0) else 0)},
    "9-126": {"STRAIGHT SHOOTER": on("play", lambda g, s, p, c: tmp(g, s, "str", 3) if c.get("shifted") else None,
                                     "STRAIGHT SHOOTER"),
              "TRIPLE SHOT": on("ev:damage", _triple_shot, "TRIPLE SHOT")},
    "9-127": {"NOTE TO SELF, DON'T DIE": on("banishes", _note_to_self, "NOTE TO SELF, DON'T DIE")},
    "9-129": {"ON A ROLL": on("play", _on_a_roll, "ON A ROLL")},
    "9-130": {"Each player draws 2": on("action", _i2i, "I2I")},
    "9-134": {"DISCIPLINE AND STRENGTH": act(_medallion, "DISCIPLINE AND STRENGTH", ink=2, exert=True)},
    "9-135": {"YOU KNOW WHAT HAPPENS": act(_dinner_bell, "YOU KNOW WHAT HAPPENS", ink=2, exert=True,
                                           can=lambda g, u: any(g.cr(x).damage for x in g.chars(g.cr(u).owner)))},
    "9-143": {"OUT OF SEASON": on("ev:banished", _out_of_season, "OUT OF SEASON")},
    "9-149": {"CALCULATING AND VAIN": on("quest", _calculating, "CALCULATING AND VAIN")},
    "9-150": {"ANCIENT INSIGHT": on("ev:heal", _ancient_insight, "ANCIENT INSIGHT")},
    "9-157": {"DON'T CALL ME CUTE": on("play", _dont_call_me_cute, "DON'T CALL ME CUTE")},
    "9-167": {"SEEKING KNOWLEDGE": on(("your_quests", None, False), _scry1, "SEEKING KNOWLEDGE")},
    "9-170": {"REINCARNATION": on("ev:banished", _reincarnation, "REINCARNATION")},
    "9-175": {"STICK WITH ME": on("end", _stick_with_me, "STICK WITH ME")},
    "9-192": {"CHART YOUR OWN COURSE": [
        stat("CHART YOUR OWN COURSE", "kw:resist", lambda g, s, u: len(locations(g, g.cr(s).owner)) if u == s else 0),
        stat("CHART YOUR OWN COURSE", "lore", lambda g, s, u: len(locations(g, g.cr(s).owner)) if u == s else 0)]},
    "9-197": {"Chosen character gains Resist +2": on("action", _one_last_hope, "One Last Hope")},
    "10-3": {"ACT OF KINDNESS": on("ev:support", _act_of_kindness, "ACT OF KINDNESS")},
    "10-14": {"HOLD...": NOTHING},
    "10-18": {"SPECULATION": on(("you_play", "character", None, True), _speculation, "SPECULATION")},
    "10-20": {"TIMELY ALLIANCE": on("boosted", _timely_alliance, "TIMELY ALLIANCE")},
    "10-22": {"HERE TO HELP": on("play", _here_to_help, "HERE TO HELP")},
    "10-25": {"CROWD FAVORITE": on("play", _crowd_favorite, "CROWD FAVORITE")},
    "10-32": {"THE CAULDRON CALLS": act(_cauldron_calls, "THE CAULDRON CALLS", ink=1, exert=True,
                                        can=lambda g, u: any(g.cr(x).d.type == "character"
                                                             for x in g.players[g.cr(u).owner].discard)),
              "RISE AND JOIN ME!": act(_rise_and_join, "RISE AND JOIN ME!", ink=1, exert=True, can=_cauldron_can)},
    "10-33": {"COME ON OUT": A(("static",), [("cost_fn", lambda g, s, u, p: -1 if p == g.cr(s).owner
                                              and g.cr(u).d.type == "character" and named(g.cr(u).d, "Gurgi") else 0)],
                               "COME ON OUT")},
    "10-36": {"ARISE!": on(("your_banished_ch", None), _arise, "ARISE!")},
    "10-41": {"DARK INCANTATION": on("play", _dark_incantation, "DARK INCANTATION")},
    "10-49": {"GRAND MACHINATIONS": [on("ev:leave_discard", _left_discard, "GRAND MACHINATIONS"),
                                     stat("GRAND MACHINATIONS", "lore", lambda g, s, u: 2 if u == s and
                                          my_turn(g, g.cr(s).owner) and g.cr(s).tmp.get("left_discard") else 0)]},
    "10-55": {"AD SAXUM COMMUTATE": on("play", _ad_saxum, "AD SAXUM COMMUTATE")},
    "10-62": {"Exert chosen opposing character. Move all": on("action", _cant_hold_it_back, "Can't Hold It Back Anymore")},
    "10-64": {"{E} chosen ready character": on("action", _performance_review, "Performance Review")},
    "10-67": {"DOCTRINA ADDUCERE": on("ev:exert", _doctrina, "DOCTRINA ADDUCERE")},
    "10-68": {"STARTLING DISCOVERY": act(lambda g, s, p, c: draw(g, p), "STARTLING DISCOVERY",
                                         other_exert=lambda g, s, u: g.cr(u).at == s)},
    "10-86": {"I'LL BE FINE": [stat("I'LL BE FINE", "lore", lambda g, s, u: 1 if u == s and g.cr(s).under else 0),
                               on("challenged", _megara_challenged, "I'LL BE FINE")]},
    "10-87": {"CLAIM JUMPER": on("play", lambda g, s, p, c: opp_reveals_discards(g, p, lambda d: d.type == "location"),
                                 "CLAIM JUMPER"),
              "STRIKE GOLD": on("quest", _strike_gold, "STRIKE GOLD")},
    "10-91": {"EVEN THE SCORE": on(("your_banished_ch", None), _even_the_score, "EVEN THE SCORE")},
    "10-100": {"ITS OWN REWARD": act(lambda g, s, p, c: lore(g, p, 1) if _played_cards(g, p) >= 2 else None,
                                     "ITS OWN REWARD", exert=True, can=lambda g, u: _played_cards(g, g.cr(u).owner) >= 2)},
    "10-101": {"BATTLE ANTHEM": on("ev:challenge", _battle_anthem, "BATTLE ANTHEM")},
    "10-102": {"PURE LIQUID GOLD": stat("PURE LIQUID GOLD", "lore", lambda g, s, u: len(here(g, s)) if u == s else 0)},
    "10-104": {"CALL TO BATTLE": on(("you_boost",), _call_to_battle, "CALL TO BATTLE", once=True)},
    "10-107": {"ON PATROL": [A(("static",), [("move_fn", _on_patrol_cost)], "ON PATROL"),
                             on("ev:moved", _on_patrol_used, "ON PATROL")]},
    "10-109": {"PROTECTION OF THE PACK": on(("you_play", "character", None, True), _protection_of_pack,
                                            "PROTECTION OF THE PACK")},
    "10-117": {"JOSTLING FOR POWER": aflag("JOSTLING FOR POWER", "cant_quest",
                                           lambda g, s, u, c: g.has_class(u, "King") or g.has_class(u, "Queen"))},
    "10-118": {"EVER VIGILANT": aflag("EVER VIGILANT", "no_damage", lambda g, s, u, c: u == s and _not_challenged(g, u)),
               "EVER VALIANT": aflag("EVER VALIANT", "no_damage", lambda g, s, u, c: u != s and g.cr(s).exerted and
                                     g.cr(u).owner == g.cr(s).owner and g.has_class(u, "Hero") and _not_challenged(g, u))},
    "10-122": {"SPECIAL DETAIL": stat("SPECIAL DETAIL", "lore", lambda g, s, u: 2 if u == s and sum(
        1 for x in g.chars(g.cr(s).owner) if x != s and g.strength(x) >= 5) >= 2 else 0)},
    "10-123": {"ONLY THE BOLD": act(lambda g, s, p, c: lore(g, p, 1), "ONLY THE BOLD",
                                    other_exert=lambda g, s, u: bool(g.cr(s).under) and g.has_reckless(u))},
    "10-124": {"EXPEDIENT SCHEMES": [on("quest", _expedient_schemes, "EXPEDIENT SCHEMES"),
                                     on("boosted", _mark_under, "EXPEDIENT SCHEMES")]},
    "10-126": {"FLOWING BLADE": [on(("you_boost",), _mark_any_under, "FLOWING BLADE"),
                                 aflag("FLOWING BLADE", "no_damage", lambda g, s, u, c: u == s and
                                       g.cr(s).tmp.get("any_under") and not _not_challenged(g, u))]},
    "10-127": {"ROUGH AND TUMBLE": on("challenges", _rough_and_tumble, "ROUGH AND TUMBLE")},
    "10-128": {"WILD RAGE": act(_wild_rage, "WILD RAGE", ink=1, can=lambda g, u: g.cr(u).exerted,
                                pay=lambda g, u: g.put_damage(u, 1))},
    "10-129": {"ACTION If you have": A(("static",), [("cost", 2, ("fn", lambda g, s, c: any(
                   g.strength(x) >= 5 for x in g.chars(g.cr(s).owner))))], "Next Stop, Olympus"),
               "Ready chosen character. They can't quest": on("action", _next_stop, "Next Stop, Olympus")},
    "10-130": {"Play a location with cost 3": on("action", _get_to_safety, "Get to Safety!")},
    "10-131": {"Banish chosen character of yours to draw 2": on("action", _time_to_go, "Time to Go!")},
    "10-135": {"GATHER RESOURCES": on("ev:moved", _gather_resources, "GATHER RESOURCES")},
}

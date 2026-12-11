"""Hand-written abilities, Core sets 12-13. See custom_kit.py for the helpers."""
from .custom_kit import (A, decide, decide_yes, on, act, flag, aflag, stat, cond, NOTHING, prev, choose, choose_char, may,
                         may_pay, tmp, until, draw, lore, lose, ink_top, to_ink, reveal_top, to_hand, to_bottom,
                         shuffle_into_deck, discard_pick, discard_to_hand, discard_own, play_free, best_free, ready,
                         exert, cant, damage, banish, move_to, locations, items, best_location, at, here, named,
                         my_turn, char_val)


def _fx(g, p, name):
    return (p, name) in g.turn_fx


def _own_healed(g, p, ctx):
    u = prev(ctx)
    return u is not None and g.cr(u).owner == p and g.cr(u).d.type == "character"


def _look2_one_hand(g, p, other="bottom"):
    top = g.players[p].deck[:2]
    if not top:
        return
    x = g.ask(p, "look_take", top, allow_none=False) or top[0]
    g.move(x, "hand")
    for u in top:
        if u != x:
            to_ink(g, u) if other == "ink" else to_bottom(g, u)


def _free_from_hand(g, p, pred, may_=True):
    opts = [u for u in g.players[p].hand if pred(g.cr(u).d)]
    x = best_free(g, p, opts, may=may_)
    if x is not None:
        play_free(g, p, x)
    return x


def _enter_exerted_for(g, s, p, worth):
    """'This character may enter play exerted to ...': do it when worth() says so."""
    if g.cr(s).exerted or not worth():
        return False
    g.c(s).exerted = True
    return True


# 12-123 Hercules - Young Rescuer
def _heroic_sacrifice(g, s, p, ctx):
    pl = g.players[p]
    if not pl.discard:
        return
    # "you may discard your hand": the fixed rule (default) only does it with at most 1 card in hand
    if not decide_yes(g, p, "may_hoisted", len(pl.hand) <= 1, uid=s, effect="discard_hand"):
        return
    for u in list(pl.hand):
        g.move(u, "discard")
    discard_to_hand(g, p)


# 12-126 Sid Phillips - Toy Surgeon
def _double_prizes(g, s, p, ctx):
    u = prev(ctx)
    if u is not None and my_turn(g, p) and g.cr(u).d.type == "character" and g.cr(u).d.has_class("Toy"):
        lore(g, p, 2)


# 12-130 Firefly Swarm
def _firefly_swarm(g, s, p, ctx):
    if g.players[p].discarded_turn >= 2:
        t = choose_char(g, p, "opp", kind="banish")
    else:
        t = choose_char(g, p, "opp", lambda u: g.strength(u) <= 2, kind="banish")
    if t is not None:
        banish(g, t)


# 12-132 Hero Work
def _hero_work(g, s, p, ctx):
    for u in g.chars(p):
        tmp(g, u, "str", 1)
        if g.has_class(u, "Hero"):
            g.c(u).tmp["ch_drain"] = 1


# 12-150 Zipper - Big Helper
def _buzzing(g, s, p, ctx):
    opts = [u for u in g.chars(p) if u != s and not g.cr(u).exerted]
    if opts:
        t = decide(g, p, "buff", opts, max(opts, key=lambda u: g.strength(u)), uid=s,
                   effect=("mods", (("mod", "str", g.willpower(s)),), "turn"))
        tmp(g, t, "str", g.willpower(s))


# 12-153 Isabela Madrigal - Perfectly in Control
def _feel_better(g, s, p, ctx):
    room = g.willpower(s) - g.cr(s).damage - 1
    opts = [u for u in g.chars(p) if u != s and 0 < g.cr(u).damage <= room]
    if opts:
        t = decide(g, p, "heal", opts, max(opts, key=lambda u: g.cr(u).damage), uid=s, effect="move_damage_from")
        n = g.cr(t).damage
        g.c(t).damage = 0
        g.put_damage(s, n)


# 12-154 Bruno Madrigal - Oasis Oracle
def _find_that_vision(g, s, p, ctx):
    if _own_healed(g, p, ctx) and my_turn(g, p) and "once:vision" not in g.cr(s).used:
        g.c(s).used.add("once:vision")
        _look2_one_hand(g, p)


# 12-156 Bruno Madrigal - Seeing the Future
def _change_outcome(g, s, p, ctx):
    o = g.opp(p)
    top = reveal_top(g, o)
    if top is not None and g.cr(top).d.cost <= len(g.players[o].inkwell) + 1:
        to_bottom(g, top)      # a card they could play soon goes to the bottom


# 12-160 Kida - Crystal Scion
def _flood_of_power(g, s, p, ctx):
    for q in (p, g.opp(p)):
        pool = sorted(g.players[q].discard, key=lambda u: g.cr(u).d.cost)[:5]
        for u in pool:
            to_ink(g, u)


# 12-163 What Else Can I Do?
def _what_else(g, s, p, ctx):
    _look2_one_hand(g, p, other="ink")
    if g.singers:
        for u in g.chars(p):
            until(g, u, "kw:ward", 1, p)


# 12-164 Escape Plan
def _escape_plan(g, s, p, ctx):
    for q in (p, g.opp(p)):
        for u in sorted(g.chars(q), key=lambda x: char_val(g, x))[:2]:
            from .generic import _leave_play
            _leave_play(g, u, "inkwell")
            to_ink(g, u)


# 12-169 Shepherd's Journal
def _margin_notes(g, s, p, ctx):
    top = reveal_top(g, p)
    if top is not None and g.cr(top).d.cost > len(g.players[p].inkwell) + 3:
        g.move(top, "discard")


# 12-172 Syndrome - Out for Revenge
def _monologuing(g, s, p, ctx):
    discard_to_hand(g, p, lambda dd: dd.type == "character" and dd.has_class("Robot"))
    opts = [u for u in g.players[p].hand if g.cr(u).d.type == "character" and g.cr(u).d.has_class("Robot")
            and g.cr(u).d.cost <= 8]
    x = best_free(g, p, opts)
    if x is not None:
        play_free(g, p, x)


# 12-181 Lord Macintosh - Wiry and High-Strung
def _tough_it_out(g, s, p, ctx):
    others = [u for u in g.chars(p) if u != s]
    if others and _enter_exerted_for(g, s, p, lambda: any(g.cr(u).exerted for u in others)):
        t = decide(g, p, "buff", others, max(others, key=lambda u: char_val(g, u)), uid=s,
                   effect=("mods", (("grant", "resist", 2),), "until"))
        until(g, t, "kw:resist", 2, p)


# 12-186 Lord Dingwall - Bullheaded
def _fightin_talk(g, s, p, ctx):
    ready_ = [u for u in g.chars(p) if u != s and not g.cr(u).exerted and g.can_challenge_now(u)]
    if ready_ and g.chars(g.opp(p)) and _enter_exerted_for(g, s, p, lambda: True):
        t = decide(g, p, "buff", ready_, max(ready_, key=lambda u: g.strength(u)), uid=s,
                   effect=("mods", (("grant", "challenger", 3),), "turn"))
        tmp(g, t, "kw:challenger", 3)


# 12-191 Merida - Formidable Archer
def _steady_aim(g, s, p, ctx):
    src = ctx.get("source")
    u = prev(ctx)
    if src is None or u is None or g.cr(src).owner != p or g.cr(src).d.type != "action" or g.cr(u).owner == p:
        return
    damage(g, u, 2, s)


# 12-194 Fergus - Outpost Builder
def _just_the_spot(g, s, p, ctx):
    if prev(ctx) != s or not my_turn(g, p):
        return
    pl = g.players[p]
    opts = [u for u in pl.hand + pl.discard if g.cr(u).d.type == "location" and g.cr(u).d.cost <= 4]
    x = best_free(g, p, opts)
    if x is not None:
        play_free(g, p, x)


def _hold_fast(g, s, p, ctx):
    u = prev(ctx)
    if u is None or at(g, s) is None or not ctx.get("in_challenge") or g.cr(u).d.type != "location":
        return
    t = choose_char(g, p, "opp", may=True)
    if t is not None:
        damage(g, t, 4, s)


# 12-195 Mrs. Incredible - Determined Rescuer
def _regroup(g, s, p, ctx):
    u = prev(ctx)
    if u is None or u == s or not my_turn(g, p) or not ctx.get("in_challenge") or g.cr(u).d.type != "character":
        return
    t = choose(g, p, [x for x in g.chars(p) if g.cr(x).exerted and g.has_class(x, "Super")], "ready_target", may=True)
    if t is not None:
        ready(g, t)
        cant(g, t, "quest")


# 12-199 Touch the Sky
def _touch_the_sky(g, s, p, ctx):
    loc = best_location(g, p)
    mine = g.chars(p)
    if loc is None or not mine:
        return
    u = decide(g, p, "move_to_location", mine, max(mine, key=lambda x: (g.cr(x).at != loc, g.cr(x).d.lore)), uid=s)
    move_to(g, u, loc)
    draw(g, p, g.lore_value(loc))


# 12-201 Syndrome's Remote
def _learn_from_losses(g, s, p, ctx):
    u = prev(ctx)
    if u is None or g.cr(u).d.type != "character" or not g.has_class(u, "Robot") or g.cr(s).zone != "play":
        return
    if len(g.players[p].hand) <= 1:
        banish(g, s)
        for x in list(g.players[p].hand):
            g.move(x, "discard")
        draw(g, p, 2)


# 12-204 The Island of Nomanisan
def _cheap_shot(g, s, p, ctx):
    by = ctx.get("by")
    if not ctx.get("in_challenge") or by is None or g.cr(by).zone != "play" or g.cr(by).at != s:
        return
    if g.cr(by).owner != p or not my_turn(g, p) or "once:cheap" in g.cr(s).used:
        return
    g.c(s).used.add("once:cheap")
    t = choose_char(g, p, "opp", may=True)
    if t is not None:
        damage(g, t, 2, s)


# 13-1 Woody - Helping a Friend / 13-77 Buzz Lightyear - Providing Cover
def _hang_on(g, s, p, ctx, typ):
    both = any(u != s and g.has_class(u, "Toy") for u in g.chars(p))
    back = lambda: discard_to_hand(g, p, lambda dd: dd.type == typ and dd.cost <= 2)
    free = lambda: _free_from_hand(g, p, lambda dd: dd.type == typ and dd.cost <= 2)
    if both:
        back()
        free()
    elif any(g.cr(u).d.type == typ and g.cr(u).d.cost <= 2 for u in g.players[p].hand):
        free()
    else:
        back()


# 13-13 Woody - Town Sheriff
def _move_along(g, s, p, ctx):
    t = choose_char(g, p, "opp")
    if t is not None:
        until(g, t, "cant_challenge", 1, p)
        until(g, t, "must_quest", 1, p)


# 13-14 Abby Park - Over the Top
def _rock_the_mic(g, s, p, ctx):
    if g.cr(s).exerted and "once:mic" not in g.cr(s).used:
        g.c(s).used.add("once:mic")
        ready(g, s)
        cant(g, s, "quest")
        cant(g, s, "challenge")


# 13-25 Mirabel Madrigal - Family Guardian
def _miraculous_protection(g, s, p, ctx):
    u = prev(ctx)
    if _own_healed(g, p, ctx) and g.cr(u).zone == "play" and g.cr(u).exerted and not my_turn(g, p):
        ready(g, u)
        cant(g, u, "quest")
        cant(g, u, "challenge")


# 13-27 Pocahontas & Meeko - Adventurous Friends
def _welcome_return(g, s, p, ctx):
    opts = [u for u in g.chars(p) if u != s and g.cr(u).d.cost == 1 and g.cr(u).exerted]
    if opts:
        to_hand(g, opts[0])
        _free_from_hand(g, p, lambda dd: dd.type == "character" and dd.cost == 1)


# 13-28 Woody & Buzz Lightyear - Best Buddies
def _to_infinity(g, s, p, ctx):
    n = len(g.players[g.opp(p)].hand) - len(g.players[p].hand)
    if n > 0:
        draw(g, p, n)


# 13-29 Sulley & Boo - Scare Buddies
def _power_of_friendship(g, s, p, ctx):
    bi = g.banish_info
    if not bi or bi[0] != s:
        return
    for u in bi[1]:
        if g.cr(u).zone == "discard" and g.cr(u).d.type == "character":
            play_free(g, p, u)


# 13-33 I'm Never Not by Your Side
def _never_not(g, s, p, ctx):
    left = 4
    for u in sorted(g.chars(p), key=lambda x: -g.cr(x).damage):
        if left <= 0:
            break
        n = min(left, g.cr(u).damage)
        if n:
            g.heal(u, n)
            left -= n
            lore(g, p, n)


# 13-36 Powhatan's Staff
def _staff_arm(g, s, p, ctx):
    g.c(s).tmp["staff"] = 1


def _staff_apply(g, s, p, ctx):
    u = ctx.get("played")
    if g.cr(s).tmp.get("staff") and u is not None and g.cr(u).zone == "play" and g.cr(u).d.type == "character":
        g.c(s).tmp["staff"] = 0
        g.c(u).exerted = True
        until(g, u, "kw:bodyguard", 1, p)


# 13-44 / 13-49 / 13-53: 'When you shift a character on top of this character' (fired on the card underneath)
def _newfound_confidence(g, s, p, ctx):
    u = prev(ctx)
    if u is not None:
        until(g, u, "kw:evasive", 1, p)


def _youre_grounded(g, s, p, ctx):
    t = choose_char(g, p, "opp", lambda u: g.cr(u).exerted)
    if t is not None:
        until(g, t, "cant_ready", 1, g.cr(t).owner)


# 13-50 Merida - Wisp Conjurer
def _focused_energy(g, s, p, ctx):
    if len(g.players[p].hand) <= 3:
        _enter_exerted_for(g, s, p, lambda: True) and draw(g, p)


def _beckon(g, s, p, ctx):
    u = ctx.get("played")
    if u is not None and my_turn(g, p) and g.cr(u).zone == "play" and g.cr(u).d.type == "character" \
            and g.cr(u).exerted:
        draw(g, p)


# 13-51 Mrs. Incredible - Created by the Vine
def _torrent(g, s, p, ctx):
    if any(g.cr(u).d.shift is not None for u in g.players[p].hand):
        g.players[p].discounts.append(1)


# 13-61 Christopher Robin - Hunny Sage
def _magical_summons(g, s, p, ctx):
    deck = g.players[p].deck
    opts = [u for u in deck if g.cr(u).d.has_class("Hunny") or "Hunny" in g.cr(u).d.name]
    if opts:
        x = decide(g, p, "look_take", opts, max(opts, key=lambda u: g.cr(u).d.cost), uid=s)
        g.move(x, "hand")
        g.rng.shuffle(deck)


# 13-62 Winnie the Pooh & Piglet - Hunny Mages
def _ink_types(g, p):
    return len({c for u in g.chars(p) for c in g.cr(u).d.colors})


# 13-63 Maleficent & Diablo - Evil Incarnate
def _fools_pay(g, s, p, ctx):
    if not ctx.get("shifted"):
        return
    chars_ = [u for u in g.players[p].discard if g.cr(u).d.type == "character"]
    if len(chars_) >= 5:     # shifted for free through FOOLS! (shift_fn): pay with 5 discarded characters
        for u in chars_[:5]:
            to_bottom(g, u)


def _ravens_call(g, s, p, ctx):
    if prev(ctx) == s and my_turn(g, p):
        draw(g, p)


# 13-67 One and Only
def _one_and_only(g, s, p, ctx):
    names = {}
    for u in g.all_chars():
        names.setdefault(g.cr(u).d.name, []).append(u)
    best, best_v = None, 0.0
    for nm, us in names.items():
        v = sum(char_val(g, u) * (1 if g.cr(u).owner != p else -1) for u in us)
        keep = max(us, key=lambda u: char_val(g, u) * (1 if g.cr(u).owner == p else -1))
        v -= char_val(g, keep) * (1 if g.cr(keep).owner != p else -1)
        if len(us) > 1 and v > best_v:
            best, best_v = keep, v
    if best is None:
        return
    for u in names[g.cr(best).d.name]:
        if u != best:
            banish(g, u)


# 13-69 Narrow Escape
def _narrow_escape(g, s, p, ctx):
    o = g.opp(p)
    opts = [u for u in g.players[o].play if g.cr(u).d.cost <= 2]
    from .abilities import choosable
    opts = sorted(choosable(g, p, opts), key=lambda u: -g.cr(u).d.cost)[:2]
    for u in opts:
        to_hand(g, u)


# 13-70 Broken Pod
def _renewal(g, s, p, ctx):
    o = g.opp(p)
    x = discard_pick(g, p, lambda dd: dd.type in ("character", "action"), "keep_card", may=True, who=o)
    if x is not None:
        to_bottom(g, x)


# 13-72 Source of the Vine
def _siphon(g, s, p, ctx):
    q = ctx.get("player")
    if q is None or q == p:
        return
    if g.ink_available(q) >= 1 and g.players[p].lore < 18:
        g.pay_ink(q, 1)
    else:
        lore(g, p, 1)


# 13-74 Carl Fredricksen - Loving Husband
def _ellie_used(g, s, p, ctx):
    u = ctx.get("played")
    if u is not None and named(g.cr(u).d, "Ellie Fredricksen"):
        g.c(s).tmp["ellie"] = 0


CARDS4 = {
    "12-123": {"HEROIC SACRIFICE": on("play", _heroic_sacrifice, "HEROIC SACRIFICE")},
    "12-126": {"DOUBLE PRIZES!": on("ev:banished", _double_prizes, "DOUBLE PRIZES!")},
    "12-130": {"Choose one:": on("action", _firefly_swarm, "Firefly Swarm"),
               "• Banish chosen character with 2": NOTHING, "• If 2 or more other cards": NOTHING},
    "12-132": {"Your characters get +1 {S} this turn. Your Hero": on("action", _hero_work, "Hero Work")},
    "12-150": {"BUZZING ENTHUSIASM": on("quest", _buzzing, "BUZZING ENTHUSIASM")},
    "12-153": {"FEEL BETTER": on("play+quest", _feel_better, "FEEL BETTER")},
    "12-154": {"FIND THAT VISION": on("ev:heal", _find_that_vision, "FIND THAT VISION")},
    "12-156": {"CHANGE THE OUTCOME": on("play", _change_outcome, "CHANGE THE OUTCOME")},
    "12-160": {"FLOOD OF POWER": on("play", _flood_of_power, "FLOOD OF POWER")},
    "12-163": {"Look at the top 2 cards of your deck. Put one into your hand and the other into your inkwell":
               on("action", _what_else, "What Else Can I Do?")},
    "12-164": {"You can't play this action unless": A(("static",), [("play_if", lambda g, u, p:
                                                                      g.players[p].discarded_turn >= 2)], "Escape Plan"),
               "Each player chooses 2 of their": on("action", _escape_plan, "Escape Plan")},
    "12-166": {"THAT DID THE TRICK": act(lambda g, s, p, c: lore(g, p, 1), "THAT DID THE TRICK", exert=True,
                                         can=lambda g, u: _fx(g, 0, "healed") or _fx(g, 1, "healed"))},
    "12-169": {"MARGIN NOTES": on("play", _margin_notes, "MARGIN NOTES"),
               "KEY TO THE PUZZLE": act(lambda g, s, p, c: discard_to_hand(g, p, lambda dd: dd.type == "item"),
                                        "KEY TO THE PUZZLE", ink=1, banish_self=True,
                                        can=lambda g, u: any(g.cr(x).d.type == "item" for x in g.players[g.cr(u).owner].discard))},
    "12-172": {"GOT ME MONOLOGUING!": on("quest", _monologuing, "GOT ME MONOLOGUING!")},
    "12-177": {"SPOILER ALERT": A(("static",), [("flag", "also_named", "Syndrome")], "SPOILER ALERT")},
    "12-181": {"TOUGH IT OUT": on("play", _tough_it_out, "TOUGH IT OUT")},
    "12-186": {"FIGHTIN' TALK": on("play", _fightin_talk, "FIGHTIN' TALK")},
    "12-191": {"STEADY AIM": on("ev:damage", _steady_aim, "STEADY AIM")},
    "12-193": {"FAIL-SAFE": aflag("FAIL-SAFE", "cant_play", lambda g, s, u, p: p != g.cr(s).owner and not g.players[
        g.cr(s).owner].hand and g.cr(u).d.type == "action" and g.cr(u).d.cost >= 4)},
    "12-194": {"JUST THE SPOT": on("ev:exert", _just_the_spot, "JUST THE SPOT"),
               "HOLD FAST": on("ev:banished", _hold_fast, "HOLD FAST")},
    "12-195": {"REGROUP": on("ev:banished", _regroup, "REGROUP")},
    "12-196": {"VILLAINOUS BOND": aflag("VILLAINOUS BOND", "cant_be_challenged", lambda g, s, u, c: g.cr(s).exerted
                                        and g.cr(u).owner == g.cr(s).owner and g.has_class(u, "Villain"))},
    "12-198": {"If an opposing character was banished": on("action", lambda g, s, p, c: draw(g, p, 2)
                                                           if _fx(g, g.opp(p), "ch_banished") else None, "Card Advantage")},
    "12-199": {"Move a character of yours to a location for free. Then": on("action", _touch_the_sky, "Touch the Sky")},
    "12-201": {"LEARN FROM THEIR LOSSES": on("ev:banished", _learn_from_losses, "LEARN FROM THEIR LOSSES")},
    "12-202": {"WELCOME BACK, SIR": A(("static",), [("cost_self", lambda g, u, p: -g.cr(u).d.cost if any(
                   named(g.cr(x).d, "Fat Cat") for x in g.chars(p)) else 0)], "WELCOME BACK, SIR"),
               "COOL CATS ONLY": aflag("COOL CATS ONLY", "cant_be_challenged_by", lambda g, s, u, att: att is not None
                                       and g.cr(u).owner == g.cr(s).owner and g.cr(u).d.type == "location"
                                       and g.cr(att).d.cost <= 2)},
    "12-204": {"RESEARCH & DEVELOPMENT": [
        stat("RESEARCH & DEVELOPMENT", "str", lambda g, s, u: 1 if g.cr(u).at == s and g.has_class(u, "Robot") else 0),
        stat("RESEARCH & DEVELOPMENT", "wp", lambda g, s, u: 1 if g.cr(u).at == s and g.has_class(u, "Robot") else 0)],
               "CHEAP SHOT": on("ev:banished", _cheap_shot, "CHEAP SHOT")},
    "13-1": {"HANG ON!": on("play", lambda g, s, p, c: _hang_on(g, s, p, c, "character"), "HANG ON!"),
             "• You may return a character card": NOTHING, "• You may play a character": NOTHING},
    "13-7": {"BAND LOYALTY": A(("static",), [("flag", "only_sing_together", None), ("noop",)], "BAND LOYALTY")},
    "13-12": {"STAY CLOSE": on("play", lambda g, s, p, c: _free_from_hand(g, p, lambda d: d.type == "character"
                                                                          and d.cost == 1), "STAY CLOSE")},
    "13-13": {"MOVE ALONG": on("play", _move_along, "MOVE ALONG")},
    "13-14": {"ROCK THE MIC": on(("you_play", "song", None, True), _rock_the_mic, "ROCK THE MIC")},
    "13-17": {"STAR PERFORMANCE": on("ev:sing", lambda g, s, p, c: draw(g, p) if prev(c) == s and c.get("together")
                                     else None, "STAR PERFORMANCE")},
    "13-19": {"YOU'RE SAFE NOW": flag("YOU'RE SAFE NOW", "cant_be_challenged", cond(lambda g, s, c: any(
        named(g.cr(u).d, "Sulley") and g.cr(u).exerted for u in g.chars(g.cr(s).owner))))},
    "13-22": {"CAULDRON'S POWER": A(("static",), [("flag", "play_from_discard", cond(lambda g, s, c: g.cr(s).exerted)),
                                                  ("noop",)], "CAULDRON'S POWER")},
    "13-25": {"MIRACULOUS PROTECTION": on("ev:heal", _miraculous_protection, "MIRACULOUS PROTECTION")},
    "13-27": {"WELCOME RETURN": on("quest", _welcome_return, "WELCOME RETURN")},
    "13-28": {"TO INFINITY...": on("play", _to_infinity, "TO INFINITY...")},
    "13-29": {"THE POWER OF FRIENDSHIP": on("banished", _power_of_friendship, "THE POWER OF FRIENDSHIP")},
    "13-30": {"FAMILY BLESSINGS": on("ev:heal", lambda g, s, p, c: (g.c(s).used.add("once:fb"), ink_top(g, p))
                                     if _own_healed(g, p, c) and my_turn(g, p) and "once:fb" not in g.cr(s).used
                                     else None, "FAMILY BLESSINGS")},
    "13-32": {"You and another chosen player each draw": on("action", lambda g, s, p, c: (draw(g, p, 2), draw(g, g.opp(p), 2)),
                                                            "If I Didn't Have You")},
    "13-33": {"Remove up to 4 damage total": on("action", _never_not, "I'm Never Not by Your Side")},
    "13-36": {"STEP FORWARD": [act(_staff_arm, "STEP FORWARD", ink=1, exert=True),
                               on(("you_play", "character", None, True), _staff_apply, "STEP FORWARD")]},
    "13-43": {"RULER FOR A DAY": on("quest", lambda g, s, p, c: banish(g, s), "RULER FOR A DAY")},
    "13-44": {"NEWFOUND CONFIDENCE": on("ev:shifted_on", _newfound_confidence, "NEWFOUND CONFIDENCE")},
    "13-49": {"YOU'RE GROUNDED": on("ev:shifted_on", _youre_grounded, "YOU'RE GROUNDED")},
    "13-50": {"FOCUSED ENERGY": on("play", _focused_energy, "FOCUSED ENERGY"),
              "BECKON": on(("you_play", "character", None, True), _beckon, "BECKON")},
    "13-51": {"TORRENT": on(("your_quests", "Floodborn", False), _torrent, "TORRENT")},
    "13-53": {"ANCESTRAL UNDERSTANDING": on("ev:shifted_on", lambda g, s, p, c: lore(g, p, 1), "ANCESTRAL UNDERSTANDING")},
    "13-55": {"MYSTICAL BOON": [on("play", lambda g, s, p, c: lore(g, p, 1), "MYSTICAL BOON"),
                                on(("you_play", "character", "Floodborn", True), lambda g, s, p, c: lore(g, p, 1),
                                   "MYSTICAL BOON")]},
    "13-61": {"GATHER THE PARTY": NOTHING, "MAGICAL SUMMONS": on("play", _magical_summons, "MAGICAL SUMMONS")},
    "13-62": {"MAGICAL MIX": stat("MAGICAL MIX", "lore", lambda g, s, u: _ink_types(g, g.cr(s).owner) if u == s else 0)},
    "13-63": {"FOOLS!": [A(("static",), [("shift_fn", lambda g, u, base: 0 if sum(
                  1 for x in g.players[g.cr(u).owner].discard if g.cr(x).d.type == "character") >= 5 else base)], "FOOLS!"),
                         on("play", _fools_pay, "FOOLS!")],
              "RAVEN'S CALL": on("ev:exert", _ravens_call, "RAVEN'S CALL")},
    "13-65": {"Chosen player draws a card for each": on("action", lambda g, s, p, c: draw(g, p, _ink_types(g, p)),
                                                        "With a Few Good Friends")},
    "13-67": {"Choose a character. Banish all other": on("action", _one_and_only, "One and Only")},
    "13-69": {"Return up to 2 chosen characters, items": on("action", _narrow_escape, "Narrow Escape")},
    "13-70": {"RENEWAL PROCESS": act(_renewal, "RENEWAL PROCESS", ink=1, exert=True)},
    "13-71": {"GIFT OF THE HIVE": act(lambda g, s, p, c: [until(g, t, "cls:Hunny", 1, p) for t in
                                                         [choose_char(g, p, "own")] if t is not None],
                                      "GIFT OF THE HIVE", ink=1)},
    "13-72": {"SIPHON": on("ev:quest", _siphon, "SIPHON")},
    "13-74": {"TAKE MY HAND": [on("play", lambda g, s, p, c: g.c(s).tmp.__setitem__("ellie", 1), "TAKE MY HAND"),
                               on(("you_play", "character", None, True), _ellie_used, "TAKE MY HAND"),
                               A(("static",), [("cost_fn", lambda g, s, u, p: -2 if g.cr(s).tmp.get("ellie") and p == g.cr(s).owner
                                                and named(g.cr(u).d, "Ellie Fredricksen") else 0)], "TAKE MY HAND")]},
    "13-76": {"NOT A FLYING TOY": aflag("NOT A FLYING TOY", "no_kw:evasive", lambda g, s, u, c: u == s)},
    "13-77": {"ACTION FIGURE": on("play", lambda g, s, p, c: _hang_on(g, s, p, c, "action"), "ACTION FIGURE"),
              "• You may return an action card": NOTHING, "• You may play an action": NOTHING},
}

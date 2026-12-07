"""Hand-written card abilities and keyword logic.

Every function takes the Game as first argument. Card ids match cards.py.
"""

LEAD_DETECTIVE = "10-235"


# ------------------------------------------------------------- static values
def has_class(g, uid, cls):
    return g.c(uid).d.has_class(cls)


def _others_with_class(g, p, cls, exclude=None):
    return [u for u in g.chars(p) if u != exclude and g.c(u).d.has_class(cls)]


def _lead_detective_active(g, uid):
    c = g.c(uid)
    return (c.zone == "play" and g.active == c.owner and c.d.has_class("Detective")
            and any(g.c(u).def_id == LEAD_DETECTIVE for u in g.chars(c.owner)))


def challenger_bonus(g, uid):
    c = g.c(uid)
    return c.d.challenger + c.tmp.get("challenger", 0)


def strength(g, uid, challenging=False):
    c = g.c(uid)
    s = c.d.strength + c.tmp.get("str", 0) + sum(m[1] for m in c.mods if m[0] == "str")
    if challenging:
        s += challenger_bonus(g, uid)
    return max(0, s)


def willpower(g, uid):
    c = g.c(uid)
    w = c.d.willpower
    if c.zone == "play" and "amber" in c.d.colors:
        w += 2 * sum(1 for u in g.chars(c.owner) if u != uid and g.c(u).def_id == "10-DIS-6")
    return w


def challenge_damage(g, uid, challenging=False):
    """Damage this character deals in a challenge (Dale - Ready for His Shot: use willpower)."""
    c = g.c(uid)
    if any(g.c(u).def_id == "12-22" for u in g.chars(c.owner)):
        return max(0, willpower(g, uid) + (challenger_bonus(g, uid) if challenging else 0))
    return strength(g, uid, challenging=challenging)


def singer_value(g, uid):
    c = g.c(uid)
    v = c.d.singer if c.d.singer is not None else c.d.cost
    if c.def_id == "10-DIS-6":
        others = sum(1 for u in g.chars(c.owner) if u != uid and "amber" in g.c(u).d.colors)
        if others >= 2:
            v = max(v, 8)
    return v


def _has_named(g, p, name, exclude=None):
    return any(u != exclude and (g.c(u).d.name == name or name in g.c(u).d.name.split(" & "))
               for u in g.chars(p))


def can_play_char(g, p, uid):
    c = g.c(uid)
    if c.def_id == "14-15":   # Clawhauser: only if you played another character this turn
        return g.players[p].chars_played >= 1
    return True


def lore_value(g, uid):
    c = g.c(uid)
    n = c.d.lore
    if c.def_id == "11-2" and any(g.c(u).d.name == "Stitch" or "Stitch" in g.c(u).d.name.split(" & ")
                                   for u in g.chars(c.owner) if u != uid):
        n += 1
    return max(0, n)


def resist(g, uid):
    c = g.c(uid)
    r = c.d.resist
    if _lead_detective_active(g, uid):
        r += 2
    if c.def_id == "11-191" and not g.players[c.owner].hand:
        r += 2
    return r


def has_support(g, uid):
    c = g.c(uid)
    if c.d.support:
        return True
    if c.def_id == "14-RPH-5" and _others_with_class(g, c.owner, "Detective", exclude=uid):
        return True
    return False


def has_alert(g, uid):
    return g.c(uid).d.alert or _lead_detective_active(g, uid)


def has_evasive(g, uid):
    return g.c(uid).d.evasive


def has_rush(g, uid):
    return g.c(uid).d.rush


def has_ward(g, uid):
    return g.c(uid).d.ward


def has_bodyguard(g, uid):
    return g.c(uid).d.bodyguard


def has_reckless(g, uid):
    return g.c(uid).d.reckless


def can_challenge_ready(g, uid):
    return g.c(uid).tmp.get("challenge_ready", False)


def can_ready(g, uid):
    c = g.c(uid)
    if c.def_id == "10-173" and len(g.players[c.owner].hand) >= 3:   # Goliath: STONE BY DAY
        return False
    return True


def cost_modifier(g, p, uid):
    c = g.c(uid)
    if c.def_id == "11-25" and p != g.first and g.players[p].turns_taken == 1:  # Angel: UNDERDOG
        return -1
    if c.def_id == "11-3" and _has_named(g, p, "Lilo"):   # Pudge: GOOD FRIEND
        return -c.d.cost
    return 0


def prevent_damage(g, uid):
    c = g.c(uid)
    if c.def_id == "11-195" and g.active != c.owner and "extra_layers" not in c.used:  # Lilo - Bundled Up
        c.used.add("extra_layers")
        return True
    return False


# ------------------------------------------------------------ choice helpers
def choosable(g, chooser, uids):
    """Filter out opposing characters with Ward."""
    return [u for u in uids if not (g.c(u).owner != chooser and has_ward(g, u))]


def look_and_take(g, p, n, pred, max_take=1, kind="look_take"):
    pl = g.players[p]
    top = pl.deck[:n]
    taken = []
    for _ in range(max_take):
        opts = [u for u in top if pred(g.c(u)) and u not in taken]
        if not opts:
            break
        pick = g.ask(p, kind, opts, allow_none=True)
        if pick is None:
            break
        taken.append(pick)
    for u in taken:
        g.move(u, "hand")
    rest = [u for u in top if u not in taken]
    g.put_bottom(p, rest)


def banish_chosen(g, p, pred, may=True):
    opts = choosable(g, p, [u for u in g.all_chars() if pred(u)])
    if not opts:
        return
    pick = g.ask(p, "banish", opts, may=may)
    if pick is None and not may:
        pick = opts[0]
    if pick is not None:
        g.banish(pick)


def damage_chosen(g, p, amount):
    opts = choosable(g, p, g.all_chars())
    if not opts:
        return
    pick = g.ask(p, "damage", opts, amount=amount, may=False)
    if pick is None:
        pick = opts[0]
    g.deal_damage(pick, amount)


# -------------------------------------------------------------- on play
def on_play(g, uid, shifted=False):
    c = g.c(uid)
    p = c.owner
    o = g.opp(p)
    pl = g.players[p]
    did = c.def_id

    if did == "14-16":      # Elisa Maza: FOLLOW THE TRAIL
        if _others_with_class(g, p, "Detective", exclude=uid):
            opts = [u for u in g.players[o].hand if g.c(u).d.type != "character"]
            if opts:
                pick = g.ask(p, "discard_from_opponent", opts, may=False) or opts[0]
                g.move(pick, "discard")
                g.log(f"  P{o} discards {g.name(pick)}")
    elif did == "10-19":    # Mowgli: opponent discards a non-character card of their choice
        opts = [u for u in g.players[o].hand if g.c(u).d.type != "character"]
        if opts:
            pick = g.ask(o, "discard_own", opts, may=False) or opts[0]
            g.move(pick, "discard")
            g.log(f"  P{o} discards {g.name(pick)}")
    elif did == "11-10":    # Fangmeyer: may return a Detective character card from discard
        opts = [u for u in pl.discard if g.c(u).d.type == "character" and g.c(u).d.has_class("Detective")]
        if opts:
            pick = g.ask(p, "return_to_hand", opts, may=True)
            if pick is not None:
                g.move(pick, "hand")
                g.log(f"  returns {g.name(pick)} to hand")
    elif did == "13-15":    # Gaston: may banish chosen character with 5+ strength
        banish_chosen(g, p, lambda u: strength(g, u) >= 5, may=True)
    elif did == "14-206":   # Judy Always Vigilant: GOT YOU NOW
        if pl.chars_played >= 2:
            banish_chosen(g, p, lambda u: strength(g, u) >= 5, may=True)
    elif did == "14-PD1-13":  # Judy Day Camp Instructor: LEND A PAW
        if pl.chars_played >= 2 and pl.deck and g.ask(p, "may_ink_top", [True, False]) is not False:
            g.ink_top_of_deck(p, exerted=True)
    elif did == "14-9":     # Judy Helpful Officer: remove up to 2 damage from chosen character
        opts = [u for u in g.all_chars() if g.c(u).damage > 0]
        if opts:
            pick = g.ask(p, "heal", opts, amount=2, may=False)
            if pick is not None:
                g.heal(pick, 2)
    elif did == "10-D23-14":  # Judy Uncovering Clues
        _thorough_investigation(g, p)
    elif did == "13-34":    # Besties, Assemble!
        look_and_take(g, p, 4, lambda cc: cc.d.type == "character")
    elif did == "10-207":   # The Horseman Strikes!
        g.draw(p)
        banish_chosen(g, p, lambda u: has_evasive(g, u), may=True)
    elif did == "10-137":   # Judy On the Case: HIDDEN CLUES (items) - no items in supported decks
        pass
    elif did == "9-174":    # Lilo Best Explorer Ever: other characters gain Challenger +2 this turn
        for u in g.chars(p):
            if u != uid:
                g.c(u).tmp["challenger"] = g.c(u).tmp.get("challenger", 0) + 2
    elif did == "13-16":    # Meilin Lee: Red Panda character or song
        look_and_take(g, p, 4, lambda cc: (cc.d.type == "character" and cc.d.has_class("Red Panda")) or cc.d.song)
    elif did == "11-18":    # Pleakley: draw if another Alien
        if _others_with_class(g, p, "Alien", exclude=uid):
            g.draw(p)
    elif did == "11-13":    # Grandmother Willow: once during your turn, next character costs 1 less
        if "smooth" not in c.used:
            c.used.add("smooth")
            pl.discounts.append(1)
    elif did == "11-29":    # Akood et Emuti
        pl.discounts.append(2)
        g.draw(p)
    elif did == "14-182":   # Toulouse: UNBECOMING BEHAVIOR
        g.players[o].no_actions_until = p
    elif did == "13-18":    # Mike Wazowski: FIND A FRIEND
        _find_a_friend(g, p)
    elif did == "11-20":    # Nani: THAT'S YOUR CUE
        look_and_take(g, p, 4, lambda cc: cc.d.type == "character" and cc.d.cost <= 2)
    elif did in ("2-201", "9-P3-8"):    # Strength of a Raging Fire
        damage_chosen(g, p, len(g.chars(p)))
    elif did == "2-31":     # World's Greatest Criminal Mind
        banish_chosen(g, p, lambda u: strength(g, u) >= 5, may=False)
    elif did == "10-197":   # He Hurled His Thunderbolt
        damage_chosen(g, p, 4)
    elif did == "4-28":     # Look at This Family
        look_and_take(g, p, 5, lambda cc: cc.d.type == "character", max_take=2)


def _find_a_friend(g, p):
    for q in (p, g.opp(p)):
        pl = g.players[q]
        if not pl.deck:
            continue
        top = pl.deck[0]
        if g.c(top).d.type == "character" and g.ask(q, "may_take_revealed", [True, False], uid=top) is not False:
            g.move(top, "hand")
            g.log(f"  P{q} takes revealed {g.name(top)}")
        else:
            g.put_bottom(q, [top])


def on_other_quest(g, uid):
    """Triggers on other characters when uid quests."""
    p = g.c(uid).owner
    o = g.opp(p)
    for u in g.chars(p):
        c = g.c(u)
        if u != uid and c.def_id == "12-26" and c.exerted:   # Mickey Expedition Leader: SECRET PATH
            opts = choosable(g, p, g.chars(o))
            if opts:
                pick = g.ask(p, "debuff_strength", opts, amount=2, may=False) or opts[0]
                g.c(pick).mods.append(("str", -2, p))
                g.log(f"  {g.name(pick)} gets -2 strength")


def _thorough_investigation(g, p):
    look_and_take(g, p, 3, lambda cc: cc.d.type == "character" and cc.d.has_class("Detective"))


def start_of_turn(g, p):
    for u in g.chars(p):
        c = g.c(u)
        if c.def_id == "11-13":  # Grandmother Willow
            c.used.add("smooth")
            g.players[p].discounts.append(1)


# -------------------------------------------------------------- on quest
def on_quest(g, uid):
    c = g.c(uid)
    p = c.owner
    if c.def_id == "10-D23-14":
        _thorough_investigation(g, p)
    elif c.def_id == "13-18":
        _find_a_friend(g, p)
    elif c.def_id == "9-174":   # Lilo Best Explorer: GO GET 'EM
        opts = [u for u in g.chars(p) if g.c(u).d.has_class("Alien")]
        if opts:
            pick = g.ask(p, "pump_alien", opts, may=True)
            if pick is not None:
                t = g.c(pick)
                t.tmp["challenger"] = t.tmp.get("challenger", 0) + 2
                t.tmp["challenge_ready"] = True
    elif c.def_id == "11-7":    # Stitch Carefree Snowboarder: BRING YOUR FRIENDS
        if len([u for u in g.chars(p) if u != uid]) >= 2 and g.ask(p, "may_draw", [True, False]) is not False:
            g.draw(p)


def support(g, uid):
    p = g.c(uid).owner
    opts = [u for u in g.chars(p) if u != uid]
    if not opts:
        return
    pick = g.ask(p, "support", opts, amount=strength(g, uid), may=True)
    if pick is not None:
        t = g.c(pick)
        t.tmp["str"] = t.tmp.get("str", 0) + strength(g, uid)


def after_song(g, uid):
    c = g.c(uid)
    if not c.d.song:
        return
    p = c.owner
    for u in g.chars(p):
        a = g.c(u)
        if a.def_id == "10-17" and a.under and "command" not in a.used:   # Ariel: COMMAND PERFORMANCE
            a.used.add("command")
            g.draw(p)


# -------------------------------------------------------------- end of turn
def end_of_turn(g, p):
    pl = g.players[p]
    for u in g.chars(p):
        if g.c(u).def_id == "14-23" and g.c(u).exerted:   # Mickey Best in Town: HOT DOG
            for q in g.players:
                q.ink_drops += 1
    for u in g.chars(p):
        if g.c(u).def_id == "14-14" and pl.chars_played >= 2:   # Nick Toy Drive: COMMUNITY OUTREACH
            g.draw(p)
    for u in g.all_chars():
        if g.c(u).def_id == "10-173":   # Goliath: DUSK TO DAWN (affects the player whose turn ends)
            if len(pl.hand) > 2:
                keep = []
                for _ in range(2):
                    opts = [h for h in pl.hand if h not in keep]
                    pick = g.ask(p, "keep_card", opts, may=False) or opts[0]
                    keep.append(pick)
                for h in list(pl.hand):
                    if h not in keep:
                        g.move(h, "discard")
            elif len(pl.hand) < 2:
                g.draw(p, 2 - len(pl.hand))


# -------------------------------------------------------------- activated
def activated_abilities(g, p):
    acts = []
    pl = g.players[p]
    for u in g.chars(p):
        c = g.c(u)
        if c.def_id in ("12-11", "9-21") and not c.exerted and g.is_dry(u):  # Hamm / Pluto: next char -1
            acts.append(("ability", u, "loose_change"))
        if c.def_id == "11-191" and "good_aim" not in c.used and pl.hand:  # Angel 624: GOOD AIM
            acts.append(("ability", u, "good_aim"))
    return acts


def use_ability(g, act):
    _, uid, name = act
    c = g.c(uid)
    p = c.owner
    pl = g.players[p]
    if name == "loose_change":
        c.exerted = True
        pl.discounts.append(1)
        g.log(f"{g.name(uid)}: LOOSE CHANGE")
    elif name == "good_aim":
        c.used.add("good_aim")
        pick = g.ask(p, "discard_own", list(pl.hand), may=False) or pl.hand[0]
        g.move(pick, "discard")
        g.log(f"{g.name(uid)}: GOOD AIM, discards {g.name(pick)}")
        damage_chosen(g, p, 2)

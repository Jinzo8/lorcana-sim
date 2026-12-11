"""Hand-written card abilities and keyword logic.

Every function takes the Game as first argument. Card ids match cards.py.
"""

from . import generic as G

LEAD_DETECTIVE = "10-235"


# ------------------------------------------------------------- static values
def has_class(g, uid, cls):
    c = g.cards[uid]
    if c.d.has_class(cls):
        return True
    if c.tmp and c.tmp.get("cls:" + cls):
        return True
    if c.mods and any(m[0] == "cls:" + cls for m in c.mods):
        return True
    return bool(g.aura_ids) and G.aura_flag(g, uid, "cls:" + cls)


def _others_with_class(g, p, cls, exclude=None):
    return [u for u in g.chars(p) if u != exclude and g.cr(u).d.has_class(cls)]


def _lead_detective_active(g, uid):
    c = g.cr(uid)
    return (c.zone == "play" and g.active == c.owner and c.d.has_class("Detective")
            and any(g.cr(u).def_id == LEAD_DETECTIVE for u in g.chars(c.owner)))


def challenger_bonus(g, uid):
    c = g.cr(uid)
    n = c.d.challenger + c.tmp.get("challenger", 0)
    if c.mods or len(c.tmp) > 1:
        n += G.temp_total(c, "kw:challenger")
    if g.aura_ids:
        n += G.static_total(g, uid, "kw:challenger")
    return n


def strength(g, uid, challenging=False):
    c = g.cards[uid]
    s = c.d.strength + c.tmp.get("str", 0)
    if c.mods:
        s += sum(m[1] for m in c.mods if m[0] == "str")
    if g.aura_ids:
        s += G.static_total(g, uid, "str")
    if g.aura_ids and s < c.d.strength and G.aura_flag(g, uid, "str_floor"):
        s = c.d.strength
    if challenging:
        s += challenger_bonus(g, uid)
    return max(0, s)


def willpower(g, uid):
    cards = g.cards
    c = cards[uid]
    d = c.d
    w = d.willpower
    if c.tmp or c.mods:
        w += G.temp_total(c, "wp")
    if g.aura_ids:
        w += G.static_total(g, uid, "wp")
    if c.zone == "play" and "amber" in d.colors:
        for u in g.players[c.owner].play:
            o = cards[u]
            if o.def_id == "10-DIS-6" and u != uid and o.d.type == "character":
                w += 2
    return w


def challenge_damage(g, uid, challenging=False):
    """Damage this character deals in a challenge (Dale - Ready for His Shot: use willpower)."""
    cards = g.cards
    c = cards[uid]
    if any(cards[u].def_id == "12-22" for u in g.chars(c.owner)):
        # Spike Suit swaps the stat the damage is read from, so strength modifiers (Challenger +N is one) don't
        # count; willpower modifiers do (Wilds Unknown release notes)
        return max(0, willpower(g, uid))
    return strength(g, uid, challenging=challenging)


def singer_value(g, uid):
    c = g.cr(uid)
    v = c.d.singer if c.d.singer is not None else c.d.cost
    if g.aura_ids:
        v += G.static_total(g, uid, "sing")
    if c.tmp or c.mods:
        v += G.temp_total(c, "sing")
    if c.def_id == "10-DIS-6":
        others = sum(1 for u in g.chars(c.owner) if u != uid and "amber" in g.cr(u).d.colors)
        if others >= 2:
            v = max(v, 8)
    return v


def _has_named(g, p, name, exclude=None):
    return any(u != exclude and (g.cr(u).d.name == name or name in g.cr(u).d.name.split(" & "))
               for u in g.chars(p))


def can_play_char(g, p, uid):
    c = g.cr(uid)
    if g.turn_fx and (p + 2, c.d.name) in g.turn_fx:   # Remember Me: name played from the discard this turn
        return False
    if c.def_id == "14-15":   # Clawhauser: only if you played another character this turn
        return g.players[p].chars_played >= 1
    return True


def lore_value(g, uid):
    c = g.cards[uid]
    n = c.d.lore
    if c.tmp or c.mods:
        n += G.temp_total(c, "lore")
    if g.aura_ids:
        n += G.static_total(g, uid, "lore")
    if c.damage == 0 and c.def_id not in ("11-2", "14-89"):
        return max(0, n)   # fast path: none of the modifiers below can apply
    if c.def_id == "11-2" and any(g.cr(u).d.name == "Stitch" or "Stitch" in g.cr(u).d.name.split(" & ")
                                   for u in g.chars(c.owner) if u != uid):
        n += 1
    if c.def_id == "14-89" and sum(1 for u in g.players[c.owner].discard if g.cr(u).d.song) >= 5:
        n += 3   # Max Goof Karaoke Star: BRAND-NEW PLAYLIST
    if c.damage > 0 and any(g.cr(u).def_id == "14-88" and g.cr(u).exerted for u in g.chars(g.opp(c.owner))):
        n -= 1   # Don Karnage Debonair Pirate: SO SUAVE
    return max(0, n)


def resist(g, uid):
    c = g.cr(uid)
    r = c.d.resist
    if c.tmp or c.mods:
        r += G.temp_total(c, "kw:resist")
    if g.aura_ids:
        r += G.static_total(g, uid, "kw:resist")
    if _lead_detective_active(g, uid):
        r += 2
    if c.def_id == "11-191" and not g.players[c.owner].hand:
        r += 2
    return r


def _kw(g, uid, kw):
    c = g.cards[uid]
    if g.aura_ids and G.aura_flag(g, uid, "no_kw:" + kw):
        return False
    if getattr(c.d, kw):
        return True
    if not c.tmp and not c.mods and not g.aura_ids:
        return False
    return G.granted(g, uid, kw)


def has_support(g, uid):
    c = g.cr(uid)
    if _kw(g, uid, "support"):
        return True
    if c.def_id == "14-RPH-5" and _others_with_class(g, c.owner, "Detective", exclude=uid):
        return True
    return False


def has_alert(g, uid):
    return _kw(g, uid, "alert") or _lead_detective_active(g, uid)


def has_evasive(g, uid):
    return _kw(g, uid, "evasive")


def has_rush(g, uid):
    return _kw(g, uid, "rush")


def has_ward(g, uid):
    return _kw(g, uid, "ward")


def has_bodyguard(g, uid):
    return _kw(g, uid, "bodyguard")


def has_reckless(g, uid):
    return _kw(g, uid, "reckless")


def can_challenge_ready(g, uid):
    c = g.cr(uid)
    if c.tmp.get("challenge_ready", False):
        return True
    return not c.d.handwritten and G.flag(g, uid, "challenge_ready")


def _gen_flag(g, uid, name):
    c = g.cards[uid]
    if g.aura_ids and G.aura_flag(g, uid, name):
        return True
    if c.d.handwritten and not c.tmp and not c.mods:
        return False
    return G.flag(g, uid, name)


def can_quest(g, uid):
    return not _gen_flag(g, uid, "cant_quest")


def can_challenge(g, uid):
    if g.players[0].no_challenges_until != -1 or g.players[1].no_challenges_until != -1:
        return False      # Pocahontas - Peacekeeper: "characters can't challenge" (all, including new ones)
    return not _gen_flag(g, uid, "cant_challenge")


def can_be_challenged(g, uid, attacker=None):
    if g.aura_ids and attacker is not None and G.aura_flag(g, uid, "cant_be_challenged_by", attacker):
        return False
    return not _gen_flag(g, uid, "cant_be_challenged")


def can_ready(g, uid):
    c = g.cr(uid)
    if c.d.type == "item" and g.aura_ids is not None:
        for u in g.players[1 - c.owner].play:
            if g.cards[u].def_id == "12-124" and g.cards[u].d.type == "character":   # Vincenzo: NEUTRALIZE
                return False
    if (c.mods or not c.d.handwritten) and _gen_flag(g, uid, "cant_ready"):
        return False
    if c.def_id == "10-173" and len(g.players[c.owner].hand) >= 3 and not (
            g.aura_ids and G.aura_flag(g, uid, "no_stone")):   # Goliath: STONE BY DAY
        return False
    return True


def cost_modifier(g, p, uid):
    c = g.cr(uid)
    if not c.d.handwritten:
        return G.cost_mod(g, p, uid)
    if c.def_id == "11-25" and p != g.first and g.players[p].turns_taken == 1:  # Angel: UNDERDOG
        return -1
    if c.def_id == "11-3" and _has_named(g, p, "Lilo"):   # Pudge: GOOD FRIEND
        return -c.d.cost
    return 0


def prevent_take(g, uid):
    """'Would take damage' replacements, which also cover damage put on or moved to a character
    (CR 1.9.1.5: a character takes damage whenever damage is dealt to, put on, or moved to it)."""
    c = g.c(uid)
    if c.def_id == "11-195" and g.active != c.owner and "extra_layers" not in c.used:  # Lilo - Bundled Up
        c.used.add("extra_layers")
        return True
    return False


def shielded(g, uid):
    """The next damage dealt to this character is prevented (what prevent_damage would answer, without using it up)."""
    c = g.c(uid)
    return bool((c.def_id == "11-195" and g.active != c.owner and "extra_layers" not in c.used)
                or c.tmp.get("shield") or (c.mods and any(m[0] == "shield" for m in c.mods))
                or (g.aura_ids and G.aura_flag(g, uid, "no_damage")))


def prevent_damage(g, uid):
    c = g.c(uid)
    if prevent_take(g, uid):
        return True
    if c.tmp.get("shield"):          # 'the next time they would be dealt damage, they take no damage'
        c.tmp["shield"] = 0
        return True
    if c.mods and any(m[0] == "shield" for m in c.mods):
        c.mods = [m for m in c.mods if m[0] != "shield"]
        return True
    if g.aura_ids and G.aura_flag(g, uid, "no_damage"):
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
    if not c.d.handwritten:
        G.on_play(g, uid, shifted)
        return

    if did == "14-16":      # Elisa Maza: FOLLOW THE TRAIL
        if _others_with_class(g, p, "Detective", exclude=uid):
            opts = [u for u in g.players[o].hand if g.c(u).d.type != "character"]
            g.players[o].known_hand.update(g.players[o].hand)   # hand revealed
            if opts:
                pick = g.ask(p, "discard_from_opponent", opts, may=False) or opts[0]
                g.move(pick, "discard")
                g.log(f"  P{o} discards {g.name(pick)}")
    elif did == "10-19":    # Mowgli: opponent discards a non-character card of their choice
        opts = [u for u in g.players[o].hand if g.c(u).d.type != "character"]
        g.players[o].known_hand.update(g.players[o].hand)   # hand revealed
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
        opts = choosable(g, p, [u for u in g.all_chars() if g.c(u).damage > 0])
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
    elif did == "10-137":   # Judy On the Case: HIDDEN CLUES - another Detective: chosen item into its player's inkwell
        if _others_with_class(g, p, "Detective", exclude=uid):
            items = [u for q in (p, o) for u in g.players[q].play if g.c(u).d.type == "item"]
            if items:
                pick = g.ask(p, "debuff", items, may=True)
                if pick is not None:
                    G._leave_play(g, pick, "inkwell")
                    g.move(pick, "inkwell")
                    g.c(pick).exerted = True
                    g.log(f"  puts {g.name(pick)} into P{g.c(pick).owner}'s inkwell")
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
    elif did == "10-197":   # He Hurled His Thunderbolt: 4 damage, your Deity characters gain Challenger +2
        damage_chosen(g, p, 4)
        for u in g.chars(p):
            if g.c(u).d.has_class("Deity"):
                g.c(u).tmp["challenger"] = g.c(u).tmp.get("challenger", 0) + 2
    elif did == "4-28":     # Look at This Family
        look_and_take(g, p, 5, lambda cc: cc.d.type == "character", max_take=2)

    # ---- Emerald/Amber "Circle of Life" (Worlds 2026 #1)
    elif did == "13-85":    # Aladdin Doing His Part: CLEAR IT OUT - may pay 1 to banish chosen item
        items = [u for q in (p, o) for u in g.players[q].play if g.c(u).d.type == "item"]
        if items and g.ink_available(p) >= 1:
            pick = g.ask(p, "debuff", items, may=True)
            if pick is not None:
                g.pay_ink(p, 1)
                g.log(f"  pays 1 to banish {g.name(pick)}")
                g.banish(pick)
    elif did == "12-79":    # Lenny: TAKE A GOOD LOOK - opponent reveals hand, discard an action of your choice
        opts = [u for u in g.players[o].hand if g.c(u).d.type == "action"]
        g.players[o].known_hand.update(g.players[o].hand)   # hand revealed
        if opts:
            pick = g.ask(p, "discard_from_opponent", opts, may=False) or opts[0]
            g.move(pick, "discard")
            g.log(f"  P{o} discards {g.name(pick)}")
    elif did in ("13-81", "11-94"):   # Tod: PROBLEM SOLVING / Strike a Good Match: draw 2, discard 1
        g.draw(p, 2)
        if pl.hand:
            pick = g.ask(p, "discard_own", list(pl.hand), may=False) or pl.hand[0]
            g.move(pick, "discard")
            g.log(f"  discards {g.name(pick)}")
    elif did == "14-89":    # Max Goof Karaoke Star: SWEET REMIX
        opts = [u for u in pl.hand if g.c(u).d.song]
        if opts:
            pick = g.ask(p, "discard_song_draw2", opts, may=True)
            if pick is not None:
                g.move(pick, "discard")
                g.draw(p, 2)
                g.log(f"  discards {g.name(pick)}, draws 2")
    elif did == "9-75":     # Max Goof Rebellious Teen: PERSONAL SOUNDTRACK
        opts = [u for u in pl.discard if g.c(u).d.song and g.c(u).d.cost <= 3]
        if opts and g.ink_available(p) >= 1:
            pick = g.ask(p, "return_song", opts, may=True)
            if pick is not None:
                g.pay_ink(p, 1)
                g.move(pick, "hand")
                g.log(f"  pays 1 to return {g.name(pick)}")
    elif did == "11-77":    # Chernabog: DARK DANCE
        opts = choosable(g, p, g.chars(o))
        if opts:
            pick = g.ask(p, "shuffle_away", opts, may=True)
            if pick is not None:
                pc = g.c(pick)
                g.log(f"  shuffles {g.name(pick)} into P{o}'s deck")
                G._leave_play(g, pick, "deck")     # the whole stack goes into the deck (CR 5.1.1.7)
                g.move(pick, "deck")
                g.rng.shuffle(g.players[o].deck)
                _play_from_discard(g, o)
    elif did == "14-88":    # Don Karnage: LASTING IMPRESSION
        for u in list(g.chars(o)):
            g.deal_damage(u, 1, ignore_resist=True)
    elif did == "12-82":    # Milo Thatch: SCHOLAR'S GAMBIT
        targets = choosable(g, p, [u for u in g.all_chars() if u != uid])
        if targets and pl.hand:
            pick = g.ask(p, "bounce", targets, may=True)
            if pick is not None:
                disc = g.ask(p, "discard_own", list(pl.hand), may=False) or pl.hand[0]
                g.move(disc, "discard")
                G._leave_play(g, pick, "hand")     # the whole stack returns to hand (CR 5.1.1.7)
                g.move(pick, "hand")
                g.log(f"  discards {g.name(disc)}, returns {g.name(pick)} to hand")
    elif did == "9-73":     # Prince Phillip: SWIFT AND SURE
        for u in list(g.chars(o)):
            if g.c(u).damage > 0:
                g.banish(u)
    elif did == "10-97":    # Malicious, Mean, and Scary: 1 damage counter on each opposing character
        for u in list(g.chars(o)):
            g.put_damage(u, 1)
    elif did == "13-101":   # To Wither a Flower: 2 damage to each damaged opposing character
        for u in list(g.chars(o)):
            if g.c(u).damage > 0:
                g.deal_damage(u, 2)
    elif did == "9-26":     # Circle of Life: play a character from your discard for free
        _play_from_discard(g, p)


def _play_from_discard(g, p):
    """Player p may play a character card from their discard for free."""
    opts = [u for u in g.players[p].discard if g.c(u).d.type == "character" and can_play_char(g, p, u)]
    if not opts:
        return
    pick = g.ask(p, "play_from_discard", opts, may=True)
    if pick is not None:
        g.log(f"  P{p} plays {g.name(pick)} from discard for free")
        g.enter_play(pick)


def replay_song_from_discard(g, p, u):
    """Max Goof Chart Topper: play song u from discard for free, then put it on the bottom of the deck."""
    pl = g.players[p]
    pl.discard.remove(u)
    g.c(u).zone = "resolving"
    g.log(f"  plays {g.name(u)} from discard for free")
    g._count_play(p, g.c(u).d)    # it is played: "whenever you play an action/song" triggers see it
    on_play(g, u)
    g.put_bottom(p, [u])
    after_song(g, u)
    on_action_played(g, p)
    G.after_play_any(g, u)


def on_action_played(g, p):
    for u in g.chars(p):
        c = g.c(u)
        if c.def_id == "12-79" and g.active == p and "comin_up" not in c.used and c.exerted:  # Lenny
            c.used.add("comin_up")
            c.exerted = False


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
    elif c.def_id == "9-77":    # Max Goof Chart Topper: NUMBER ONE HIT
        opts = [u for u in g.players[p].discard if g.c(u).d.song and g.c(u).d.cost <= 4]
        if opts:
            pick = g.ask(p, "song_from_discard", opts, may=True)
            if pick is not None:
                replay_song_from_discard(g, p, pick)
    elif c.def_id == "11-7":    # Stitch Carefree Snowboarder: BRING YOUR FRIENDS
        if len([u for u in g.chars(p) if u != uid]) >= 2 and g.ask(p, "may_draw", [True, False]) is not False:
            g.draw(p)


def support(g, uid):
    # "another chosen character": any character in play, an opposing one too (not one with Ward).
    # Buffing an opponent's character can set up removal that cares about strength (Judy Hopps -
    # Always Vigilant, Gaston, ...: banish a character with 5+ strength).
    p = g.c(uid).owner
    opts = choosable(g, p, [u for u in g.all_chars() if u != uid])
    if not opts:
        return
    pick = g.ask(p, "support", opts, amount=strength(g, uid), may=True)
    if pick is not None:
        t = g.c(pick)
        t.tmp["str"] = t.tmp.get("str", 0) + strength(g, uid)
        if g.ev_ids:
            G.emit(g, "support", {"prev": [pick], "player": p})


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
            for q in (0, 1):
                g.get_drop(q)
    for u in g.chars(p):
        if g.c(u).def_id == "14-14" and pl.chars_played >= 2:   # Nick Toy Drive: COMMUNITY OUTREACH
            g.draw(p)
    if pl.discarded_turn >= 2:
        for u in g.chars(p):
            if g.c(u).def_id == "12-82":   # Milo Thatch: PRACTICAL KNOWLEDGE
                g.draw(p)
    goliath_end(g, p, p)


def goliath_end(g, p, controller):
    """Goliath - Clan Leader: DUSK TO DAWN, for each Goliath `controller` has in play (affects p, whose turn ends).
    The active player's end-of-turn triggers resolve before the other player's, so the engine runs the opponent's
    Goliaths last."""
    pl = g.players[p]
    for u in g.chars(controller):
        if g.c(u).def_id == "10-173":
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
        c = g.cards[u]
        if c.def_id in ("12-11", "9-21") and not c.exerted and g.is_dry(u):  # Hamm / Pluto: next char -1
            acts.append(("ability", u, "loose_change"))
        if c.def_id == "11-191" and "good_aim" not in c.used and pl.hand:  # Angel 624: GOOD AIM
            acts.append(("ability", u, "good_aim"))
    ink = g.ink_available(p)
    for u in pl.play:
        c = g.cards[u]
        if c.def_id == "9-134" and not c.exerted and ink >= 2:   # Medallion Weights (items need no drying)
            # only worth it on a character that can still challenge this turn
            for t in g.chars(p):
                tc = g.cards[t]
                if not tc.exerted and g.can_challenge_now(t) and not tc.d.cant_challenge and g.challenge_targets(t):
                    acts.append(("ability", u, "discipline_and_strength", t))
    return acts


def on_challenge(g, att):
    """After a challenge resolves (attacker may have been banished)."""
    c = g.c(att)
    if c.tmp.get("medallion_draw") and g.players[c.owner].deck:
        if g.ask(c.owner, "may_draw", [True, False]) is True:
            g.draw(c.owner)
            g.log(f"{g.name(att)}: Medallion Weights, draws a card")


def use_ability(g, act):
    _, uid, name = act[:3]
    c = g.c(uid)
    p = c.owner
    pl = g.players[p]
    if name == "loose_change":
        c.exerted = True
        pl.discounts.append(1)
        g.log(f"{g.name(uid)}: {'GOOD DOG' if c.def_id == '9-21' else 'LOOSE CHANGE'}")
    elif name == "discipline_and_strength":
        t = act[3]
        c.exerted = True
        g.pay_ink(p, 2)
        tc = g.c(t)
        tc.tmp["str"] = tc.tmp.get("str", 0) + 2
        tc.tmp["medallion_draw"] = tc.tmp.get("medallion_draw", 0) + 1
        g.log(f"{g.name(uid)}: DISCIPLINE AND STRENGTH on {g.name(t)} (+2 strength)")
    elif name == "good_aim":
        c.used.add("good_aim")
        pick = g.ask(p, "discard_own", list(pl.hand), may=False) or pl.hand[0]
        g.move(pick, "discard")
        g.log(f"{g.name(uid)}: GOOD AIM, discards {g.name(pick)}")
        damage_chosen(g, p, 2)

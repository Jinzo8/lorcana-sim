"""Hand-written abilities for Core cards whose text the parser can't handle (mostly cards from top decks).

CUSTOM[def_id] maps the start of an ability's text to replacement Ability object(s). Effects are the same
tuples generic.py runs; ("py", fn) calls fn(g, src, p, ctx) for anything bespoke.
"""
from .textparse import Ability


def A(trigger, effects, name="", text="", **kw):
    return Ability(name=name, trigger=trigger, effects=effects, text=text or name, **kw)


def py(fn):
    return ("py", fn)


# ---------------------------------------------------------------- Aladdin & Genie - Mischievous Pals
def _sleight_of_hand(g, src, p, ctx):
    """Put any number of cards from hand on the bottom, draw that many plus 1. AI: bottom uninkable cards
    it can't cast soon and extra copies of expensive cards."""
    pl = g.players[p]
    ink = len(pl.inkwell)
    bottom = [u for u in pl.hand if g.cr(u).d.cost > ink + 3]
    for u in bottom:
        pl.hand.remove(u)
        g.c(u).zone = "deck"
        pl.deck.append(u)
    g.draw(p, len(bottom) + 1)


# ---------------------------------------------------------------- Belle - Snowfield Strategist
def _winter_stockpile(g, src, p, ctx):
    for u in ctx.get("prev", []):
        if g.cr(u).zone == "discard" and g.cr(u).owner == p:
            g.move(u, "inkwell")
            g.c(u).exerted = True


# ---------------------------------------------------------------- Hades - Looking for a Deal
def hades_draw_reliant(g, p):
    """Has player p shown a deck that runs on drawing (2+ public cards that draw, e.g. Emerald/Amethyst
    Retro: Juanita, Creative Inspiration, Aladdin & Genie, Tod, Junior Woodchuck)?"""
    pl = g.players[p]
    return sum(1 for u in set(pl.discard + pl.play) if "draw" in g.cr(u).d.text.lower()) >= 2


def _tuck(g, t):
    o = g.cr(t).owner
    for x in g.cr(t).under:
        g.move(x, "discard")
    g.c(t).under = []
    g.move(t, "deck")
    g.put_bottom(o, [t])


def _clock(g, q, minus=0):
    """Turns for q to reach 20 questing with the current board (less `minus` lore a turn)."""
    need = max(0, 20 - g.players[q].lore)
    if need == 0:
        return 0.0
    rate = sum(g.lore_value(u) for u in g.chars(q)) - minus + 0.6     # + expected lore from future plays
    return need / max(rate, 0.6)


def hades_owner_tucks(g, p, t):
    """The opponent's choice for WHAT D'YA SAY?: put t on the bottom, or let p draw 2. How strong players
    decide (Hayden): can I still win without this character, and how likely is it to be removed some other
    way, against how long I need to win. Both sides are counted in cards.
    - Race: if the owner wins the lore race with t but not without it, t is worth keeping (+3 cards); if
      the owner wins soon even without t (2 turns or less, still ahead), the 2 cards come too late to
      matter, so t goes.
    - The character: its board value (about 2 char_value points a card: Tod/Elsa with their ETB used about
      1.7 cards, Mickey Best in Town 2.3, Aladdin & Genie 3.2, Prince Phillip 5.5), halved if it is exerted
      and can be banished on p's turn anyway, else 8% less per turn the owner still needs (more turns, more
      chances it gets removed some other way).
    - The 2 cards: 1.5x to a deck that has shown it draws a lot (players often deny Emerald/Amethyst
      Retro the draw), and more when p's hand is nearly empty.
    (The old rule was inverted: opponents bottomed their best characters, 416 of 453 Hades plays.)"""
    from .ai import char_value, threatened
    o = g.cr(t).owner
    lv = g.lore_value(t)
    t_with, t_without, t_p = _clock(g, o), _clock(g, o, lv), _clock(g, p)
    if t_without <= min(2.0, t_p):
        return True                        # wins soon without it: deny the cards
    worth = char_value(g, t) / 2.0
    if g.cr(t).exerted and threatened(g, t):
        worth *= 0.5                       # likely banished on their turn anyway
    else:
        worth *= 1 - 0.08 * min(t_with, 6.0)   # the longer we need, the likelier it's removed some other way
    if t_with <= t_p < t_without:
        worth += 3.0                       # the race is won with it and lost without it
    cards = 2.0
    if hades_draw_reliant(g, p):
        cards *= 1.5
    if len(g.players[p].hand) <= 2:
        cards += 0.6
    return worth < cards


def _hades_deal(g, src, p, ctx):
    o = g.opp(p)
    from .abilities import choosable
    opts = choosable(g, p, g.chars(o))
    if not opts:
        return
    t = g.ask(p, "debuff", opts, may=True)
    if t is None:
        return
    # (this used to be inverted: opponents bottomed their best characters, 416 of 453 Hades plays)
    if hades_owner_tucks(g, p, t):
        _tuck(g, t)
        g.log(f"  P{o} puts {g.name(t)} on the bottom of their deck")
    else:
        g.draw(p, 2)


# ---------------------------------------------------------------- Priscilla - Efficient Clerk
def _filing_system(g, src, p, ctx):
    pl = g.players[p]
    top = pl.deck[:2]
    if not top:
        return
    keep = g.ask(p, "look_take", top, allow_none=False) or top[0]
    g.move(keep, "hand")
    for u in top:
        if u != keep:
            g.move(u, "inkwell")
            g.c(u).exerted = True


# ---------------------------------------------------------------- Retro Evolution Device
def _dino_options(g, p):
    """(banished, upgrade) pairs: a character of ours and a character in hand costing up to 2 more."""
    pl = g.players[p]
    hand = [h for h in pl.hand if g.cr(h).d.type == "character"]
    return [(u, h) for u in g.chars(p) for h in hand if g.cr(h).d.cost <= g.cr(u).d.cost + 2]


def _dino_can(g, src):
    # Legal with no upgrade in hand too (it banishes and plays nothing), but that only throws a character
    # away, so neither AI is offered it (logs: both AIs banished Tod / Roller Bob / Phillip for nothing).
    return bool(_dino_options(g, g.cr(src).owner))


def _turn_into_dinosaur(g, src, p, ctx):
    opts = _dino_options(g, p)
    if not opts:
        return
    from .ai import char_value, char_value_static
    # the biggest upgrade we can get (Olaf -> Leviathan, Milo -> Phillip), giving up the least for it
    u, up = max(opts, key=lambda x: (char_value_static(g.cr(x[1]).d) - char_value(g, x[0]),
                                     g.cr(x[1]).d.cost))
    g.banish(u)
    if g.cr(up).zone == "hand":
        g.play_for_free(p, up)


# ---------------------------------------------------------------- Taran - Magically Armed
def _weaken_cauldron(g, src, p, ctx):
    o = g.opp(p)
    pool = g.players[o].discard
    for _ in range(2):
        chars = [u for u in pool if g.cr(u).d.type == "character"]
        pick = max(chars or pool, key=lambda u: g.cr(u).d.cost, default=None)
        if pick is None:
            return
        g.move(pick, "deck")
        g.put_bottom(o, [pick])


# ---------------------------------------------------------------- The Leviathan - Guardian of Atlantis
def _its_a_machine(g, src, p, ctx):
    if g.players[p].discarded_turn < 2:
        return
    from .abilities import choosable
    from .ai import char_value
    o = g.opp(p)
    opts = sorted(choosable(g, p, g.chars(o)), key=lambda u: -char_value(g, u))
    budget = 10
    for u in opts:
        s = g.strength(u)
        if s <= budget:
            budget -= s
            g.banish(u)


# ---------------------------------------------------------------- The Torn Corner
def _mend_the_photo(g, src, p, ctx):
    if g.cr(src).zone == "discard" and any(g.cr(u).d.name == "Rivera Family Photo" for u in g.players[p].play):
        g.play_for_free(p, src)


# ---------------------------------------------------------------- Pocahontas - Peacekeeper
def _calming_words(g, src, p, ctx):
    # "if you used Shift to play her and none of your characters challenged this turn, characters can't
    # challenge until the start of your next turn": every character, also ones played or shifted later
    if ctx.get("shifted") and not g.players[p].challenged_turn:
        g.players[p].no_challenges_until = p


CUSTOM = {
    "11-22": {"CALMING WORDS": A(("play",), [py(_calming_words)], "CALMING WORDS")},
    "13-59": {"SLEIGHT OF HAND": A(("play",), [py(_sleight_of_hand)], "SLEIGHT OF HAND")},
    "11-158": {"WINTER STOCKPILE": A(("your_banished",), [py(_winter_stockpile)], "WINTER STOCKPILE")},
    "10-56": {"WHAT D'YA SAY?": A(("play",), [py(_hades_deal)], "WHAT D'YA SAY?")},
    "14-148": {"Filing System": A(("quest",), [py(_filing_system)], "Filing System")},
    "11-100": {"TURN INTO DINOSAUR": A(("activated",), [py(_turn_into_dinosaur)], "TURN INTO DINOSAUR",
                                       cost={"exert": True, "ink": 1, "needs_char": True, "can": _dino_can})},
    "11-44": {"WEAKEN THE CAULDRON": A(("play",), [py(_weaken_cauldron)], "WEAKEN THE CAULDRON")},
    "12-125": {"IT'S A MACHINE!": A(("play",), [py(_its_a_machine)], "IT'S A MACHINE!")},
    # Morph - Little Imitator (any character can shift onto it) and Vincenzo Santorini (opposing items
    # don't ready) are handled in engine.legal_actions / abilities.can_ready.
    "13-57": {"ADVANCED MIMICRY": A(("static",), [("flag", "shift_onto_any", None)], "ADVANCED MIMICRY")},
    "12-124": {"NEUTRALIZE": A(("static",), [("flag", "opp_items_no_ready", None)], "NEUTRALIZE")},
    "14-133": {"Mend the Photo": A(("self_milled",), [py(_mend_the_photo)], "Mend the Photo")},
}


def _merge(more):
    for k, v in more.items():
        CUSTOM.setdefault(k, {}).update(v)


from .custom_cards1 import CARDS1  # noqa: E402
_merge(CARDS1)
from .custom_cards2 import CARDS2  # noqa: E402
_merge(CARDS2)
from .custom_cards3 import CARDS3  # noqa: E402
_merge(CARDS3)
from .custom_cards4 import CARDS4  # noqa: E402
_merge(CARDS4)
from .custom_cards5 import CARDS5  # noqa: E402
_merge(CARDS5)

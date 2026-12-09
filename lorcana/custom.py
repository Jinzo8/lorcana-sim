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
def _sleight_bottom(g, p, ink_slack):
    """Cards to bottom for one SLEIGHT OF HAND answer: those costing more than ink + ink_slack."""
    ink = len(g.players[p].inkwell)
    return tuple(u for u in g.players[p].hand if g.cr(u).d.cost > ink + ink_slack)


def _sleight_do(g, p, bottom):
    pl = g.players[p]
    bottom = [u for u in bottom if u in pl.hand]
    if not bottom:
        return      # "If you do": putting no cards on the bottom draws nothing (CR 6.1.5.1)
    for u in bottom:
        pl.hand.remove(u)
        g.c(u).zone = "deck"
        pl.deck.append(u)
    g.draw(p, len(bottom) + 1)


def _sleight_of_hand(g, src, p, ctx):
    """May put any number of cards from hand on the bottom, draw that many plus 1. The player picks among
    a few candidate sets (nothing, cards it can't cast for 1, 2, 3 or 4+ turns, every uninkable card);
    the old fixed rule (cost > ink + 3) is the default."""
    cands = [()]
    for k in (4, 3, 2, 1):
        b = _sleight_bottom(g, p, k)
        if b not in cands:
            cands.append(b)
    unink = tuple(u for u in g.players[p].hand if not g.cr(u).d.inkable)
    if unink not in cands:
        cands.append(unink)
    default = _sleight_bottom(g, p, 3)
    pick = g.decide(p, "sleight_of_hand", default, options=cands,
                    apply=lambda h, b: _sleight_do(h, p, b))
    _sleight_do(g, p, pick)


# ---------------------------------------------------------------- Belle - Snowfield Strategist
def _stockpile_do(g, u, yes):
    if yes and g.cr(u).zone == "discard":
        g.move(u, "inkwell")
        g.c(u).exerted = True


def _winter_stockpile(g, src, p, ctx):
    # "you may": a card in the discard can be worth more there (Circle of Life / Leviathan fuel)
    for u in ctx.get("prev", []):
        if g.cr(u).zone == "discard" and g.cr(u).owner == p:
            if g.decide(p, "winter_stockpile", True, uid=u, apply=lambda h, yes, u=u: _stockpile_do(h, u, yes)):
                _stockpile_do(g, u, True)


# ---------------------------------------------------------------- Hades - Looking for a Deal
def _hades_deal(g, src, p, ctx):
    o = g.opp(p)
    from .abilities import choosable
    opts = choosable(g, p, g.chars(o))
    if not opts:
        return
    t = g.ask(p, "debuff", opts, may=True)
    if t is None:
        return
    from .ai import char_value
    # the opponent picks: tuck their character, or let us draw 2. Default rule: tuck it if it's worth
    # more than 2 of our cards; an AI with decide() compares both on copies of the game
    if g.decide(o, "hades_tuck", char_value(g, t) > 2 * 1.2, uid=t, apply=lambda h, yes: _hades_do(h, p, t, yes)):
        _hades_do(g, p, t, True)
    else:
        _hades_do(g, p, t, False)


def _hades_do(g, p, t, tuck):
    o = g.opp(p)
    if tuck:
        from .generic import _leave_play
        _leave_play(g, t, "deck")     # the whole stack goes to the bottom (CR 5.1.1.7)
        g.move(t, "deck")
        g.put_bottom(o, [t])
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
    chosen = []
    for u in opts:
        s = g.strength(u)
        if s <= budget:
            budget -= s
            chosen.append(u)
    g.banish_together(chosen)        # one event: each of their "when banished" abilities sees all of them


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

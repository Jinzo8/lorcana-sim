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
    from .custom_kit import decide
    pl = g.players[p]
    ink = len(pl.inkwell)
    rule = [u for u in pl.hand if g.cr(u).d.cost > ink + 3]
    # "any number of cards": one card at a time, until the player stops (the fixed rule's picks are the defaults)
    bottom = []
    while True:
        opts = [u for u in pl.hand if u not in bottom]
        nxt = next((u for u in rule if u not in bottom), None)
        x = decide(g, p, "bottom_from_hand", opts, nxt, may=True, uid=src)
        if x is None:
            break
        bottom.append(x)
    if not bottom:
        return      # "If you do": putting no cards on the bottom draws nothing (CR 6.1.5.1)
    for u in bottom:
        pl.hand.remove(u)
        g.c(u).zone = "deck"
        pl.deck.append(u)
    g.draw(p, len(bottom) + 1)


# ---------------------------------------------------------------- Belle - Snowfield Strategist
def _winter_stockpile(g, src, p, ctx):
    from .custom_kit import decide_yes
    for u in ctx.get("prev", []):
        if g.cr(u).zone == "discard" and g.cr(u).owner == p:
            # "you may put that card into your inkwell": the fixed rule always does
            if not decide_yes(g, p, "may_ink_card", True, uid=src, card=u):
                continue
            g.move(u, "inkwell")
            g.c(u).exerted = True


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
    # opponent tucks it if it's worth more than 2 of our cards
    # the opponent's answer, now asked of the opponent's policy; the fixed rule (default): tuck it if it's worth
    # more than 2 of our cards
    from .custom_kit import decide_yes
    if decide_yes(g, o, "hades_tuck", char_value(g, t) > 2 * 1.2, uid=t):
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
    """(banished, played) pairs: a character of ours and a character in hand costing up to 2 more. Same-cost or
    cheaper characters count too (the card says "up to 2 more"): e.g. an exerted Taran into a fresh Hades for
    its WHAT D'YA SAY?, or Hades into a Rush Taran."""
    pl = g.players[p]
    hand = [h for h in pl.hand if g.cr(h).d.type == "character"]
    return [(u, h) for u in g.chars(p) for h in hand if g.cr(h).d.cost <= g.cr(u).d.cost + 2]


def _dino_can(g, src):
    # Legal with no character in hand too (it banishes and plays nothing), but that only throws a character
    # away, so neither AI is offered it (logs: both AIs banished Tod / Roller Bob / Phillip for nothing).
    return bool(_dino_options(g, g.cr(src).owner))


def _turn_into_dinosaur(g, src, p, ctx):
    """The player chooses which character to banish ("dino_banish": only ones with something to play) and which
    character to play ("dino_play"). Both used to be fixed inside the effect, so neither AI could pick a line."""
    opts = _dino_options(g, p)
    if not opts:
        return
    banishable = list(dict.fromkeys(u for u, _ in opts))
    u = g.ask(p, "dino_banish", banishable, allow_none=False, pairs=opts)
    if u not in banishable:
        u = banishable[0]
    cost = g.cr(u).d.cost
    g.banish(u)
    hand = [h for h in g.players[p].hand if g.cr(h).d.type == "character" and g.cr(h).d.cost <= cost + 2]
    if not hand:
        return
    up = g.ask(p, "dino_play", hand, allow_none=False, banished=u)
    if up not in hand:
        up = hand[0]
    g.play_for_free(p, up)


# ---------------------------------------------------------------- Taran - Magically Armed
def _weaken_cauldron(g, src, p, ctx):
    """Put up to 2 cards from chosen player's discard on the bottom of their deck: the first pick ("cauldron",
    any card in either discard, or none) chooses the player; the second comes from the same discard."""
    pool = g.players[0].discard + g.players[1].discard
    owner = None
    for _ in range(2):
        opts = [u for u in pool if g.cr(u).zone == "discard" and (owner is None or g.cr(u).owner == owner)]
        if not opts:
            return
        pick = g.ask(p, "cauldron", opts, may=True)
        if pick is None or pick not in opts:
            return
        owner = g.cr(pick).owner
        g.move(pick, "deck")
        g.put_bottom(owner, [pick])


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

# Overrides retired once the text parser read their line (roadmap step 5): the parsed, structured ability runs
# instead of the Python handler, so bots can inspect it. Each was checked against the replay check
# (tools/human_games.py) and the card tests before it was retired.
RETIRED = {
    "9-126": "STRAIGHT SHOOTER", "9-150": "ANCIENT INSIGHT", "10-67": "DOCTRINA ADDUCERE",
    "10-168": "ONLY TILL MIDNIGHT", "10-203": "NEW INFORMATION", "11-51": "STROKE OF LUCK", "11-85": "FOUND YA",
    "11-160": "BAH, HUMBUG", "11-187": "SHADOW POWER", "12-56": "SILVER LINING", "12-58": "THAT'S ENOUGH",
    "12-68": "PART THE VEIL", "13-25": "MIRACULOUS PROTECTION", "13-30": "FAMILY BLESSINGS",
    "13-63": "RAVEN'S CALL", "13-125": "KARAOKE QUEEN", "14-10": "Crowd Pleaser", "14-59": "BAUBLE GAME",
    "14-68": "Open for Business", "14-71": "TURBO THRUSTERS", "14-90": "Hyperia City Tips",
    "14-100": "Insider Info", "14-172": "Arcane Deliveries", "14-203": "Free Souvenir",
}
for _id, _key in RETIRED.items():
    CUSTOM.get(_id, {}).pop(_key, None)
    if _id in CUSTOM and not CUSTOM[_id]:
        del CUSTOM[_id]

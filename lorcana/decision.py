"""Typed decisions: what the engine asks a player in the middle of resolving an effect.

Every `Game.ask(p, kind, options, **info)` builds a `Decision` and hands it to the policy as `info["decision"]`.
The old string `kind` is kept as `Decision.legacy_kind`, and the policy interface is unchanged
(`choose(g, p, kind, options, info)`), so every existing bot keeps working while new code reads the typed fields.

The typed fields follow the "pending decision" protocol of mature TCG engines (XMage's Outcome hint, TheCardGoat's
ResolutionSelectionContext):

    kind       what sort of choice it is: target | optional | mode | order | name_card | scry | discard | distribute
    polarity   what the effect does to the card chosen: +1 helps the chosen card's controller (heal, buff, ready),
               -1 hurts it (damage, banish, exert, debuff, a card you give up as a cost), 0 neutral or unknown
    effect     the effect being resolved, finer than legacy_kind: "tuck" vs "banish", "exert" vs "cant",
               "move_damage_from" vs "heal", the stat changes of a "mods" effect ...
    source / source_ability_text   the card and ability asking
    min / max  how many of options must / may be taken (one ask() call still returns one answer: see generic.pick)
    chooser    the player answering

A kind the table below doesn't know is an error under strict mode (`LORCANA_STRICT_DECISIONS=1` or
`Game.strict_decisions = True`), so a new card can't silently ask a choice no bot understands.
"""
import os
from dataclasses import dataclass, field

KINDS = ("target", "optional", "mode", "order", "name_card", "scry", "discard", "distribute")

HELP, HURT, NEUTRAL = 1, -1, 0

# legacy kind -> (typed kind, polarity, default effect)
LEGACY = {
    # optional yes/no
    "may_effect": ("optional", NEUTRAL, None),
    "may_pay": ("optional", NEUTRAL, "pay_ink"),
    "may_discard_for": ("optional", NEUTRAL, "discard_cost"),
    "may_draw": ("optional", HELP, "draw"),
    "may_ink_top": ("optional", HELP, "ink_top"),
    "may_take_revealed": ("optional", HELP, "take_revealed"),
    "bodyguard_exert": ("optional", NEUTRAL, "enter_exerted"),
    "enter_exerted": ("optional", NEUTRAL, "enter_exerted"),
    # modes
    "choose_mode": ("mode", NEUTRAL, None),
    # look at cards and keep / order them
    "scry_top": ("scry", NEUTRAL, "scry"),
    "keep_card": ("scry", HELP, "keep"),
    "look_take": ("scry", HELP, "look_take"),
    "may_take": ("scry", HELP, "look_take"),
    # discards
    "discard_own": ("discard", HURT, "discard"),
    "discard_from_opponent": ("discard", HURT, "discard"),
    "discard_song_draw2": ("discard", HURT, "discard_cost"),
    # targets that hurt the chosen card's controller
    "damage": ("target", HURT, "damage"),
    "banish": ("target", HURT, "banish"),
    "banish_target": ("target", HURT, "banish"),
    "bounce": ("target", HURT, "bounce"),
    "debuff": ("target", HURT, "debuff"),
    "debuff_strength": ("target", HURT, "strength_down"),
    "shuffle_away": ("target", HURT, "shuffle_away"),
    "cauldron": ("target", HURT, "exile_discard"),
    "dino_banish": ("target", HURT, "banish_cost"),
    "banish_own": ("target", HURT, "banish_cost"),
    "exert_own": ("target", HURT, "exert_cost"),
    "ink_own": ("target", HURT, "ink_target"),
    # targets that help the chosen card's controller
    "heal": ("target", HELP, "heal"),
    "buff": ("target", HELP, "buff"),
    "ready_target": ("target", HELP, "ready"),
    "support": ("target", HELP, "support"),
    "pump_alien": ("target", HELP, "buff"),
    "bounce_own": ("target", HELP, "bounce_save"),
    "return_to_hand": ("target", HELP, "return_to_hand"),
    "play_free": ("target", HELP, "play_free"),
    "play_from_discard": ("target", HELP, "play_free"),
    "song_from_discard": ("target", HELP, "play_free"),
    "return_song": ("target", HELP, "return_to_hand"),
    "ink_from_hand": ("target", NEUTRAL, "ink_from_hand"),
    "dino_play": ("target", HELP, "play_free"),
    # choices hoisted out of hand-written cards (roadmap step 2); each call passes default= (the old fixed rule)
    "discard_cost": ("discard", HURT, "discard_cost"),
    "bottom_from_hand": ("discard", NEUTRAL, "bottom_from_hand"),
    "move_to_location": ("target", HELP, "move_to_location"),
    "which_location": ("target", HELP, "move_to_location"),
    "boost_target": ("target", HELP, "boost"),
    "ready_exert_own": ("target", HURT, "exert_cost"),
    "item_cost": ("target", HURT, "banish_cost"),
    "lore_from": ("target", NEUTRAL, "lore_from"),
    "bottom_from_discard": ("target", NEUTRAL, "bottom_from_discard"),
    "hades_tuck": ("optional", HURT, "tuck"),
    "may_ink_card": ("optional", HELP, "ink"),
    "may_hoisted": ("optional", NEUTRAL, None),
    "play_from_under": ("target", HELP, "play_free"),
    "pick_own": ("target", HELP, None),
    "pick_opp": ("target", HURT, None),
    # typed decisions with no legacy kind of their own
    "name_card": ("name_card", NEUTRAL, "name_card"),
    "order": ("order", NEUTRAL, "order"),     # options: generic.BagEntry; which waiting trigger resolves next
    "distribute": ("distribute", NEUTRAL, "distribute"),
}


class UnknownDecision(Exception):
    """A choice was asked that no policy table knows (strict mode only)."""


def strict_default():
    return os.environ.get("LORCANA_STRICT_DECISIONS", "") not in ("", "0")


@dataclass
class Decision:
    kind: str
    legacy_kind: str
    options: list
    chooser: int
    polarity: int = NEUTRAL
    effect: object = None
    min: int = 1
    max: int = 1
    source: object = None
    source_ability_text: str = ""
    default: object = None     # the fixed rule's answer, for choices hoisted out of hand-written cards
    has_default: bool = False
    raw_effect: object = None  # the engine effect tuple resolving when the choice was asked, if any
    info: dict = field(default_factory=dict, repr=False)

    @property
    def helps(self):
        return self.polarity > 0

    @property
    def hurts(self):
        return self.polarity < 0

    @property
    def optional(self):
        return self.min == 0

    @property
    def ir(self):
        """The resolving effect as a typed IR node (lorcana/ir.py), or None."""
        if self.raw_effect is None:
            return None
        from . import ir
        return ir.effect(self.raw_effect, self.source_ability_text)


def make(g, p, kind, options, info, strict=False):
    """The Decision for g.ask(p, kind, options, **info). info may override the table with polarity=, effect=,
    tkind= (the typed kind), min= / max=."""
    row = LEGACY.get(kind)
    if row is None:
        if strict:
            raise UnknownDecision(f"no typed decision for kind {kind!r}")
        row = ("target", NEUTRAL, None)
    tkind, pol, eff = row
    tkind = info.get("tkind", tkind)
    pol = info.get("polarity", pol)
    eff = info.get("effect", eff) or eff
    may = info.get("may", tkind == "optional")
    src = info.get("src", info.get("uid"))
    text = info.get("ability_text") or ""
    if not text:
        stack = getattr(g, "resolving", None)
        if stack:
            src2, text = stack[-1]
            if src is None:
                src = src2
    return Decision(kind=tkind, legacy_kind=kind, options=options, chooser=p, polarity=pol, effect=eff,
                    min=info.get("min", 0 if may else 1), max=info.get("max", 1), source=src,
                    source_ability_text=text, default=info.get("default"), has_default="default" in info,
                    raw_effect=getattr(g, "cur_effect", None), info=info)


def changes_polarity(changes):
    """+1 if a "mods" effect's stat/keyword changes all help the character, -1 if all hurt, 0 if mixed."""
    good = bad = 0
    for ch in changes:
        if ch[0] == "grant":
            if ch[1] in ("reckless",):
                bad += 1
            else:
                good += 1
        elif ch[0] == "mod":
            if ch[2] > 0:
                good += 1
            elif ch[2] < 0:
                bad += 1
    if good and not bad:
        return HELP
    if bad and not good:
        return HURT
    return NEUTRAL

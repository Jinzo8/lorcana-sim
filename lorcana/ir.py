"""Typed effect IR (roadmap step 5): every card's abilities as a closed, typed structure a bot can query.

The engine still runs the effect tuples that textparse.py and custom*.py produce; this module is the typed view of
them, the shape mature engines use (TheCardGoat's ability union, Forge's ApiType). Each node keeps the card text it
came from and a polarity, and anything the engine runs as opaque Python, or doesn't run at all, is an explicit node
instead of disappearing:

    CardIR          def_id, abilities, unsupported (lines no ability covers), keywords
    AbilityIR       kind (triggered | activated | action | static), name, trigger, condition, cost, effects, text,
                    once, optional
    Trigger         event ("play", "quest", "you_play", "ev:banished" ...) and its parameters
    Condition       kind ("cls", "my_turn", "and" ...), parameters, children; Opaque when it is Python
    Cost            ink, exert, banish_self, discard ...
    Effect          kind ("damage", "draw", "mods" ...), target (TargetQuery), amount, params, children, polarity
    TargetQuery     scope (chosen | all | self | prev ...), side (own | opp | any), types, filters, up_to
    Opaque          a ("py", fn) handler or Python condition: runs, but can't be inspected (named after the function)
    Unsupported     text the engine skips (a dropped rider, an unparsed line), with the reason

polarity: +1 the effect helps whoever it lands on (the target's controller, or "you" for player effects),
-1 it hurts them, 0 neutral or mixed. For a player effect aimed at the opponent ("each opponent loses 1 lore") the
polarity is about the opponent, so `for_you()` flips it.

`tags(card_ir)` derives the feature tags bots use (roadmap step 7): removal, draw, lore_gain, ramp, buff, ...
"""
from dataclasses import dataclass, field

from .decision import HELP, HURT, NEUTRAL, changes_polarity


@dataclass
class TargetQuery:
    scope: str = "chosen"          # chosen | all | self | prev | each ...
    side: str = "any"              # own | opp | any
    types: tuple = ("character",)
    filters: dict = field(default_factory=dict)   # cost_max, str_max, cls, damaged, exerted, kw, other ...
    up_to: int = 1


@dataclass
class Opaque:
    name: str                      # "<module>.<function>" or "<lambda>"
    text: str = ""
    polarity: int = NEUTRAL


@dataclass
class Unsupported:
    text: str
    reason: str = "unparsed"
    polarity: int = NEUTRAL


@dataclass
class Effect:
    kind: str
    target: object = None          # TargetQuery, or None for player effects
    amount: object = None
    who: str = None                # player effects: you | opp | each
    params: dict = field(default_factory=dict)
    children: list = field(default_factory=list)   # may / if / ifdo / ifelse / choose
    condition: object = None
    polarity: int = NEUTRAL
    text: str = ""

    def for_you(self):
        """Polarity from the point of view of the ability's controller."""
        if self.target is None and self.who == "opp":
            return -self.polarity
        if self.target is not None and self.target.side == "opp":
            return -self.polarity
        return self.polarity


@dataclass
class Condition:
    kind: str
    params: tuple = ()
    children: list = field(default_factory=list)


@dataclass
class Trigger:
    event: str
    params: tuple = ()


@dataclass
class Cost:
    ink: int = 0
    exert: bool = False
    other: dict = field(default_factory=dict)


@dataclass
class AbilityIR:
    kind: str                      # triggered | activated | action | static
    name: str = ""
    text: str = ""
    trigger: Trigger = None
    condition: object = None
    cost: Cost = None
    effects: list = field(default_factory=list)
    once: bool = False
    optional: bool = False


@dataclass
class CardIR:
    def_id: str
    name: str
    abilities: list = field(default_factory=list)
    unsupported: list = field(default_factory=list)
    keywords: dict = field(default_factory=dict)

    def nodes(self):
        """Every effect-level node, depth first."""
        for a in self.abilities:
            yield from walk(a.effects)


# effect kind -> (names of the tuple's fields after the kind, polarity on whoever it lands on)
SCHEMA = {
    "damage": (("target", "amount", "ignore_resist"), HURT),
    "put_damage": (("target", "amount"), HURT),
    "heal": (("target", "amount"), HELP),
    "move_damage": (("target", "to", "amount"), HELP),
    "banish": (("target",), HURT),
    "bounce": (("target",), HURT),
    "tuck": (("target",), HURT),
    "exert": (("target",), HURT),
    "ready": (("target",), HELP),
    "ink_target": (("target", "exerted"), HURT),
    "cant": (("target", "what", "duration"), HURT),
    "must_quest": (("target",), HURT),
    "mods": (("target", "changes", "duration"), None),   # polarity from the changes
    "draw": (("who", "amount"), HELP),
    "lore": (("who", "amount"), None),                    # gain (+) or lose (-)
    "discard": (("who", "amount"), HURT),
    "discard_random": (("amount",), HURT),
    "discard_hand": ((), HURT),
    "mill": (("amount",), NEUTRAL),
    "ink_drop": (("who", "amount"), HELP),
    "ink_top": (("exerted",), HELP),
    "ink_self": ((), HELP),
    "ink_from_hand": (("card_type", "exerted"), HELP),
    "look": (("amount", "filter", "take"), HELP),
    "look_ink": (("amount", "exerted"), HELP),
    "loot_per": (("per",), HELP),
    "scry": (("amount",), HELP),
    "from_discard": (("filter", "amount"), HELP),
    "play_free": (("zone", "filter"), HELP),
    "discount": (("amount", "classes"), HELP),
    "discount_type": (("amount", "card_type"), HELP),
    "boost_free": ((), HELP),
    "opp_banishes": ((), HURT),
    "opp_exerts": ((), HURT),
    "reveal_hand": ((), NEUTRAL),
    "self_to_hand": ((), HELP),
    "unsupported": (("text", "reason"), NEUTRAL),
}
# opp_banishes / opp_exerts land on the opponent
_OPP_EFFECTS = {"opp_banishes", "opp_exerts", "discard_random"}


def _fn_name(f):
    mod = getattr(f, "__module__", "") or ""
    return f"{mod.split('.')[-1]}.{getattr(f, '__qualname__', repr(f))}"


def target_query(spec):
    if not isinstance(spec, dict):
        return TargetQuery(scope=str(spec))
    filters = {k: v for k, v in spec.items() if k not in ("scope", "side", "types", "upto")}
    return TargetQuery(scope=spec.get("scope", "chosen"), side=spec.get("side", "any"),
                       types=tuple(spec.get("types") or ()), filters=filters, up_to=spec.get("upto", 1))


def condition(c):
    if c is None:
        return None
    if not isinstance(c, tuple) or not c:
        return Condition(kind=str(c))
    if c[0] == "fn":
        return Opaque(name=_fn_name(c[1]))
    kids = [condition(x) for x in c[1:] if isinstance(x, tuple)]
    params = tuple(x for x in c[1:] if not isinstance(x, tuple))
    return Condition(kind=c[0], params=params, children=kids)


def effect(e, text=""):
    """One engine effect tuple -> IR node."""
    k = e[0]
    if k == "py":
        return Opaque(name=_fn_name(e[1]), text=text)
    if k == "unsupported":
        return Unsupported(text=e[1], reason=e[2] if len(e) > 2 else "unparsed")
    if k == "may":
        return Effect(kind="may", children=effects(e[1], text), text=text,
                      polarity=_combined([effect(x, text) for x in e[1]]))
    if k == "if":
        return Effect(kind="if", condition=condition(e[1]), children=effects(e[2], text), text=text)
    if k == "ifdo":
        return Effect(kind="ifdo", children=effects(e[1], text), text=text)
    if k == "ifelse":
        return Effect(kind="ifelse", condition=condition(e[1]), children=[effects(e[2], text), effects(e[3], text)],
                      text=text)
    if k == "choose":
        return Effect(kind="choose", children=[effects(m, text) for m in e[1]], text=text)
    names, pol = SCHEMA.get(k, ((), NEUTRAL))
    vals = dict(zip(names, e[1:]))
    tgt = vals.pop("target", None)
    node = Effect(kind=k, text=text)
    if isinstance(tgt, dict):
        node.target = target_query(tgt)
    if "to" in vals and isinstance(vals["to"], dict):
        vals["to"] = target_query(vals["to"])
    node.amount = vals.pop("amount", None)
    node.who = vals.pop("who", None)
    if k in _OPP_EFFECTS:
        node.who = "opp"
    if k == "mods":
        node.params = {"changes": tuple(vals.get("changes") or ()), "duration": vals.get("duration")}
        node.polarity = changes_polarity(vals.get("changes") or ())
    elif k == "lore":
        node.polarity = HELP if (node.amount or 0) > 0 else HURT
    else:
        node.params = {kk: v for kk, v in vals.items()}
        node.polarity = pol if pol is not None else NEUTRAL
    if len(e) > len(names) + 1:
        node.params["extra"] = e[len(names) + 1:]
    return node


def _combined(nodes):
    ps = {getattr(n, "polarity", NEUTRAL) for n in nodes}
    return ps.pop() if len(ps) == 1 else NEUTRAL


def effects(es, text=""):
    return [effect(e, text) for e in es or () if isinstance(e, tuple) and e]


def walk(nodes):
    for n in nodes:
        if isinstance(n, list):
            yield from walk(n)
            continue
        yield n
        for c in getattr(n, "children", ()) or ():
            yield from walk(c if isinstance(c, list) else [c])


def ability(ab, kind):
    cost = None
    if ab.cost:
        c = dict(ab.cost)
        cost = Cost(ink=c.pop("ink", 0) or 0, exert=bool(c.pop("exert", False)), other=c)
    trig = Trigger(event=ab.trigger[0], params=tuple(ab.trigger[1:])) if ab.trigger else None
    return AbilityIR(kind=kind, name=ab.name, text=ab.text, trigger=trig, condition=condition(ab.cond), cost=cost,
                     effects=effects(ab.effects, ab.text), once=ab.once, optional=ab.may)


def static(st):
    """A static effect tuple (auras, cost changes, flags) -> AbilityIR(kind="static")."""
    k = st[0]
    if k == "aura":
        spec, changes = st[1], st[2]
        cond = condition(st[3]) if len(st) > 3 and isinstance(st[3], tuple) else None
        e = Effect(kind="aura", target=target_query(spec) if isinstance(spec, dict) else None,
                   params={"changes": tuple(changes or ())}, polarity=changes_polarity(changes or ()))
        return AbilityIR(kind="static", effects=[e], condition=cond)
    if any(callable(x) for x in st[1:]):
        f = next(x for x in st[1:] if callable(x))
        label = next((x for x in st[1:] if isinstance(x, str)), "")
        return AbilityIR(kind="static", effects=[Opaque(name=_fn_name(f), text=f"{k} {label}".strip())])
    return AbilityIR(kind="static", effects=[Effect(kind=str(k), params={"args": st[1:]})])


_KEYWORDS = ("evasive", "ward", "bodyguard", "rush", "reckless", "alert", "support", "vanish")


def card_ir(def_id):
    from .cards import CARDS
    from .generic import abil
    d = CARDS[def_id]
    out = CardIR(def_id=d.id, name=d.full_name)
    for kw in _KEYWORDS:
        if getattr(d, kw, False):
            out.keywords[kw] = True
    for kw in ("resist", "challenger"):
        if getattr(d, kw, 0):
            out.keywords[kw] = getattr(d, kw)
    if d.shift is not None:
        out.keywords["shift"] = d.shift
    if d.singer:
        out.keywords["singer"] = d.singer
    if d.boost is not None:
        out.keywords["boost"] = d.boost
    if d.handwritten:
        if d.abilities:
            out.abilities.append(AbilityIR(kind="static", text=" / ".join(d.abilities),
                                           effects=[Opaque(name="abilities.py", text=" / ".join(d.abilities))]))
        return out
    a = abil(def_id)
    if a is None:
        out.unsupported = [Unsupported(text=x, reason="unparsed") for x in d.abilities]
        return out
    for trig, abs_ in a.by_trigger.items():
        for ab in abs_:
            out.abilities.append(ability(ab, "action" if trig == "action" else "triggered"))
    for ab in a.activated:
        out.abilities.append(ability(ab, "activated"))
    for st in a.statics:
        out.abilities.append(static(st))
    out.unsupported = [Unsupported(text=x, reason="unparsed") for x in a.unparsed]
    return out


# ------------------------------------------------------------------ tags (bots, roadmap step 7)
TAGS = ("removal", "damage", "bounce", "exert", "draw", "card_advantage", "lore_gain", "lore_drain", "ramp", "buff",
        "debuff", "heal", "ready", "recursion", "cheat", "aura", "engine", "evasive", "ward", "bodyguard", "support",
        "rush", "resist", "challenger", "singer", "opaque", "unsupported")


def tags(ir):
    """{tag: weight} for one card: what its abilities do, from the IR. Weights are rough magnitudes (amounts)."""
    t = {}

    def add(k, v=1.0):
        t[k] = t.get(k, 0.0) + float(v)

    if ir.unsupported:
        add("unsupported", len(ir.unsupported))
    for kw, v in ir.keywords.items():
        if kw in TAGS:
            add(kw, v if isinstance(v, (int, float)) and not isinstance(v, bool) else 1)
    for a in ir.abilities:
        repeat = a.kind in ("activated", "static") or (a.trigger is not None and a.trigger.event not in ("play",))
        for n in walk(a.effects):
            if isinstance(n, Opaque):
                add("opaque")
                continue
            if isinstance(n, Unsupported):
                add("unsupported")
                continue
            k = n.kind
            amt = n.amount if isinstance(n.amount, (int, float)) and not isinstance(n.amount, bool) else 1
            hostile = n.target is not None and n.target.side == "opp"
            if k in ("banish", "tuck", "opp_banishes"):
                add("removal", 3)
            elif k in ("damage", "put_damage"):
                add("damage", amt)
                if n.target is not None and n.target.scope == "all":
                    add("removal", amt)
            elif k == "bounce" and n.target is not None and n.target.side != "own":
                add("bounce", 2)
            elif k in ("exert", "cant", "opp_exerts", "must_quest"):
                add("exert", 1)
            elif k == "draw" and n.who != "opp":
                add("draw", amt)
                if repeat:
                    add("engine", amt)
            elif k == "loot_per":
                add("draw", 2)
            elif k in ("look", "look_ink", "scry", "from_discard"):
                add("card_advantage", 1)
                if k == "look_ink":
                    add("ramp", 1)
                if k == "from_discard":
                    add("recursion", 1)
            elif k == "lore":
                if n.who == "opp" and n.polarity < 0:
                    add("lore_drain", -amt if amt < 0 else amt)
                elif n.polarity > 0:
                    add("lore_gain", amt)
                    if repeat:
                        add("engine", amt)
            elif k in ("ink_drop", "ink_top", "ink_from_hand", "ink_self", "discount", "discount_type"):
                add("ramp", 1)
            elif k == "mods":
                if n.polarity > 0:
                    add("buff", 1)
                elif n.polarity < 0 or hostile:
                    add("debuff", 1)
            elif k == "aura":
                add("aura", 1)
                if n.polarity > 0:
                    add("buff", 1)
            elif k in ("heal", "move_damage"):
                add("heal", amt)
            elif k == "ready":
                add("ready", 1)
            elif k == "play_free":
                add("cheat", 1)
            elif k == "discard" and n.who == "opp":
                add("card_advantage", amt)
    return t

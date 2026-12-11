"""Turn card ability text into data the generic ability engine (generic.py) can run.

Each ability line (keywords already stripped by cards.split_keywords) becomes an Ability:
    trigger  - what makes it happen ("play", "quest", "banished", "activated", "static", ...)
    cond     - optional condition checked when it would happen
    effects  - list of effect tuples, run in order
Anything the patterns don't understand is reported as unparsed; coverage.py lists those cards.

The grammar is deliberately small: it covers the templated wording Ravensburger uses for the common
effects (draw, deal damage, banish, return to hand, stat changes, keywords, lore, ink, discard, look at
the top N, play for free...). Unusual cards are left as stubs or written by hand in abilities.py.
"""
import re
from dataclasses import dataclass, field

STATS = {"S": "str", "W": "wp", "L": "lore"}
KW_NAMES = ("Evasive", "Bodyguard", "Ward", "Rush", "Reckless", "Alert", "Support", "Resist", "Challenger",
            "Vanish", "Singer")
NUM = {"a": 1, "an": 1, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7}


def num(s):
    s = s.strip().lower()
    return NUM[s] if s in NUM else int(s)


@dataclass
class Ability:
    name: str
    trigger: tuple
    effects: list = field(default_factory=list)
    cond: tuple = None
    once: bool = False          # once per turn
    may: bool = False
    cost: dict = None           # activated: {"exert": bool, "ink": n, "banish_self": bool, "discard": n}
    text: str = ""
    partial: bool = False       # some sentences were not understood (their effects are skipped)


# "for each ..." counts generic._count_for_each knows
FOR_EACH = ("card under", "other character you have in play", "character you have in play", "damage on",
            "card in your hand", "item you have in play", "location you have in play", "opposing character",
            "card in opponents' hands", "card in your discard", "exerted character you have in play")


class Unparsed(Exception):
    pass


# --------------------------------------------------------------------------- targets
_ADJ = r"(?:(?:opposing|exerted|ready|damaged|undamaged|other|another|your|of your) )*"
_TYPES = r"(?:characters?(?:, items?,? (?:and|or) locations?| or items?| or locations?| and/or locations?)?|items?(?: or locations?)?|locations?|cards?)"
_TARGET_RE = re.compile(
    r"(?P<q>up to (?P<upto>\w+) chosen |another chosen |chosen |each of your |each |all |your |one of your |this |that |a |an )?"
    r"(?P<adj>(?:(?:opposing|exerted|ready|damaged|undamaged|other) )*)"
    r"(?P<cls>(?:[A-Z][\w'.-]*(?: or [A-Z][\w'.-]*)? )?)"
    r"(?P<type>" + _TYPES + r")"
    r"(?P<yours> of yours)?"
    r"(?P<named> named (?P<name>[A-Z][^.,]*?(?= with|$|,| to | gets| gains| can't| and|\.)))?"
    r"(?P<with> with (?:(?P<sn>\d+) \{S\} or (?P<sdir>more|less)|cost (?P<cn>\d+) or (?P<cdir>more|less)|(?P<kw>"
    + "|".join(KW_NAMES) + r")|no damage|damage|a card under (?:them|him|her|it)))?"
    r"(?P<here> here)?")


def parse_target(s):
    """Parse a noun phrase like 'chosen opposing character with 2 {S} or less'. Returns (spec, rest)."""
    s = s.strip()
    if s[:1].isupper() and not re.match(r"[A-Z][\w'.-]* (?:character|item|location)", s):
        s = s[0].lower() + s[1:]
    elif re.match(r"(Chosen|Each|All|Your|Another|Up to|One of|This|That|A|An) ", s):
        s = s[0].lower() + s[1:]
    low = s
    if re.match(r"(?:he|she) (?:gets|gains|can't|can|loses)\b", low):
        # "If you used Shift to play her, she gets +3 {S}": a subject pronoun names the card itself
        return {"scope": "self"}, low[len(re.match(r"\w+", low).group()):]
    if re.match(r"(this character|this item|this location|him|her|them|they|it|itself|herself|himself)\b", low, re.I):
        w = re.match(r"\w+(?: \w+)?", low).group()
        if w.lower().startswith("this"):
            return {"scope": "self"}, low[len(w):]
        w = re.match(r"\w+", low).group()
        return {"scope": "prev"}, low[len(w):]
    m = _TARGET_RE.match(low)
    if not m or not m.group("type"):
        raise Unparsed("target: " + s)
    q = (m.group("q") or "").strip().lower()
    spec = {}
    if q in ("chosen", "another chosen") or q.startswith("up to"):
        spec["scope"] = "chosen"
        if q == "another chosen":
            spec["other"] = True
        if m.group("upto"):
            spec["upto"] = num(m.group("upto"))
    elif q in ("each", "all", "each of your", "your"):
        spec["scope"] = "each"
        if q in ("each of your", "your"):
            spec["side"] = "own"
    elif q == "one of your":
        spec["scope"] = "chosen"
        spec["side"] = "own"
    elif q == "" and re.match(r"(?:characters|items|locations)\b", m.group("type")):
        spec["scope"] = "each"       # bare plural: "characters can't challenge" means all of them
    elif q in ("a", "an", ""):
        spec["scope"] = "chosen"     # "Banish a character" - the controller picks
    else:
        raise Unparsed("target q: " + s)
    adj = (m.group("adj") or "").split()
    if "opposing" in adj:
        spec["side"] = "opp"
    for a in ("exerted", "ready", "damaged", "undamaged"):
        if a in adj:
            spec[a] = True
    if "other" in adj:
        spec["other"] = True
    if m.group("yours"):
        spec["side"] = "own"
    cls = (m.group("cls") or "").strip()
    if cls:
        spec["cls"] = tuple(cls.split(" or "))
    t = m.group("type")
    types = []
    for k in ("character", "item", "location", "card"):
        if k in t:
            types.append(k)
    spec["types"] = tuple(types)
    if m.group("name"):
        spec["name"] = m.group("name").strip()
    if m.group("sn"):
        spec["str_" + ("max" if m.group("sdir") == "less" else "min")] = int(m.group("sn"))
    if m.group("cn"):
        spec["cost_" + ("max" if m.group("cdir") == "less" else "min")] = int(m.group("cn"))
    if m.group("kw"):
        spec["kw"] = m.group("kw").lower()
    w = m.group("with") or ""
    if "no damage" in w:
        spec["undamaged"] = True
    elif w.strip() == "with damage":
        spec["damaged"] = True
    elif "card under" in w:
        spec["has_under"] = True
    if m.group("here"):
        spec["here"] = True
    return spec, low[m.end():]


# --------------------------------------------------------------------------- durations
_DUR = [
    (r" this turn", "turn"), (r" for the rest of this turn", "turn"),
    (r" until the start of your next turn", "next"), (r" during their next turn", "next"),
    (r" until the end of (?:your|their) next turn", "next2"),
]


def take_duration(s):
    for pat, d in _DUR:
        m = re.search(pat + r"\s*$", s)
        if m:
            return d, s[:m.start()]
    return None, s


# --------------------------------------------------------------------------- effects
def _stat_changes(s):
    """'+2 {S} and -1 {W}' / 'gains Evasive and Challenger +2' -> list of (kind, key, value)."""
    out = []
    for part in re.split(r",? and (?=gets?|gains?|[+-]\d|[A-Z])|, ", s):
        part = part.strip()
        if not part:
            continue
        m = re.match(r"(?:gets? )?([+-]\d+) \{(S|W|L)\}$", part)
        if m:
            out.append(("mod", STATS[m.group(2)], int(m.group(1))))
            continue
        m = re.match(r"(?:gains? )?(" + "|".join(KW_NAMES) + r")(?: \+?(\d+))?$", part)
        if m:
            out.append(("grant", m.group(1).lower(), int(m.group(2) or 1)))
            continue
        raise Unparsed("stat change: " + part)
    return out


def parse_effect(s):
    """One sentence (no trailing period) -> list of effect tuples."""
    s = s.strip().rstrip(".").strip()
    if not s:
        return []
    m = re.match(r"(?:then,? )?(.*)$", s, re.I)
    s = m.group(1)
    s = s[0].upper() + s[1:]
    may = False
    m = re.match(r"You may (.*)$", s)
    if m:
        may = True
        s = m.group(1)
        s = s[0].upper() + s[1:]
    effs = _parse_effect(s)
    if may:
        effs = [("may", effs)]
    return effs


def _parse_effect(s):
    # Tramp - Street-Smart Dog: one effect, the discard count is the draw count
    m = re.match(r"[Dd]raw a card for each (.+?), then choose and discard that many cards$", s)
    if m and m.group(1).startswith(FOR_EACH):
        return [("loot_per", m.group(1))]
    # ---- split compound sentences
    m = re.match(r"(.*?),? then,? (.*)$", s)
    if m and not s.startswith("Look"):
        return parse_effect(m.group(1)) + parse_effect(m.group(2))

    # "give chosen character Challenger +2 and Resist +2 ..." is "chosen character gains ..."
    m = re.match(r"(?:You may )?[Gg]ive (chosen (?:[\w']+ )*?characters?(?: of yours)?) ((?:Challenger|Resist|Evasive|Rush|Ward|"
                 r"Bodyguard|Support|Alert|Reckless)\b.*)$", s)
    if m:
        return parse_effect(f"{m.group(1)} gains {m.group(2)}")
    # ---- cards / lore / ink
    m = re.match(r"(?:You )?[Dd]raw (a|an|\d+|two|three) cards?$", s)
    if m:
        return [("draw", "you", num(m.group(1)))]
    m = re.match(r"Draw (a|\d+) cards? and gain (\d+) lore$", s)
    if m:
        return [("draw", "you", num(m.group(1))), ("lore", "you", int(m.group(2)))]
    m = re.match(r"Each player draws (a|\d+) cards? and gains (\d+) lore$", s)
    if m:
        return [("draw", "each", num(m.group(1))), ("lore", "each", int(m.group(2)))]
    m = re.match(r"Each player loses (\d+) lore$", s)
    if m:
        return [("lore", "each", -int(m.group(1)))]
    m = re.match(r"Each opponent loses (\d+) lore and you gain (\d+) lore$", s)
    if m:
        return [("lore", "opp", -int(m.group(1))), ("lore", "you", int(m.group(2)))]
    m = re.match(r"Discard your hand$", s)
    if m:
        return [("discard_hand",)]
    m = re.match(r"(?:Choose and )?[Dd]iscard (a|\d+) cards? at random$", s)
    if m:
        return [("discard_random", num(m.group(1)))]
    m = re.match(r"Each player may draw a card$", s)
    if m:
        return [("draw", "each", 1)]
    m = re.match(r"Put the top (a|\d+|card) cards? of your deck into your discard$|Put the top card of your deck into your discard$", s)
    if m:
        return [("mill", num(m.group(1)) if m.group(1) and m.group(1) != "card" else 1)]
    m = re.match(r"Each player draws (a|\d+) cards?$", s)
    if m:
        return [("draw", "each", num(m.group(1)))]
    m = re.match(r"Chosen player draws (a|\d+) cards?$", s)
    if m:
        return [("draw", "you", num(m.group(1)))]
    m = re.match(r"(?:You )?[Gg]ain (\d+) lore$", s)
    if m:
        return [("lore", "you", int(m.group(1)))]
    m = re.match(r"Each opponent loses (\d+) lore$", s)
    if m:
        return [("lore", "opp", -int(m.group(1)))]
    m = re.match(r"Chosen opponent loses (\d+) lore$", s)
    if m:
        return [("lore", "opp", -int(m.group(1)))]
    m = re.match(r"(?:You )?[Gg]et (\d+) ink drops?$", s)
    if m:
        return [("ink_drop", "you", int(m.group(1)))]
    m = re.match(r"You and another chosen player each get (\d+) ink drops?$", s)
    if m:
        return [("ink_drop", "each", int(m.group(1)))]
    m = re.match(r"(?:You may )?[Pp]ut this card into your inkwell facedown and exerted$", s)
    if m:
        return [("ink_self",)]
    m = re.match(r"Put chosen character of yours into your inkwell facedown and exerted$", s)
    if m:
        return [("ink_target", {"scope": "chosen", "side": "own", "types": ("character",)}, True)]
    m = re.match(r"(?:You may )?[Ll]ook at the top card of your deck\. Put it on either the top or the bottom of your deck$", s)
    if m:
        return [("scry", 1)]
    m = re.match(r"Look at the top (\d+) cards of your deck\. Put (?:one|1) on the top of your deck and the (?:other|rest) on the bottom(?: of your deck)?(?: in any order)?$", s)
    if m:
        return [("scry", int(m.group(1)))]
    m = re.match(r"Look at chosen opponent's hand$|Chosen (?:opponent|player) reveals their hand$", s)
    if m:
        return [("reveal_hand",)]
    m = re.match(r"You pay (\d+) \{I\} less for the next (item|action|location|song) you play this turn$", s)
    if m:
        return [("discount_type", int(m.group(1)), m.group(2))]
    if re.match(r"Put the top card of your deck into your inkwell facedown(?: and exerted)?$", s):
        return [("ink_top", "exerted" in s)]
    m = re.match(r"Put (?:a|an|any) (character |action |item |)?card from your hand into your inkwell facedown(?: and exerted)?$", s)
    if m:
        return [("ink_from_hand", (m.group(1) or "").strip() or None, s.endswith("and exerted"))]
    m = re.match(r"Each opponent chooses and discards (a|\d+|two) cards?$", s)
    if m:
        return [("discard", "opp", num(m.group(1)))]
    m = re.match(r"Chosen opponent chooses and discards (a|\d+|two) cards?$", s)
    if m:
        return [("discard", "opp", num(m.group(1)))]
    m = re.match(r"Each player chooses and discards (a|\d+) cards?$", s)
    if m:
        return [("discard", "each", num(m.group(1)))]
    m = re.match(r"(?:Choose and discard|Discard) (a|\d+|two) cards?$", s)
    if m:
        return [("discard", "you", num(m.group(1)))]
    m = re.match(r"Each opponent chooses and banishes one of their characters$", s)
    if m:
        return [("opp_banishes", 1)]
    m = re.match(r"Each opponent chooses and exerts one of their ready characters$", s)
    if m:
        return [("opp_exerts", 1)]
    m = re.match(r"You pay (\d+) \{I\} less for the next character you play this turn$", s)
    if m:
        return [("discount", int(m.group(1)), None)]
    m = re.match(r"You pay (\d+) \{I\} less for the next ([A-Z][\w ]*?) character you play this turn$", s)
    if m:
        return [("discount", int(m.group(1)), m.group(2))]

    # ---- look at the top N
    m = re.match(r"Look at the top (\d+) cards of your deck\. (?:You may reveal |Reveal )?(?:(up to (\d+)|a|an) )?"
                 r"(.*?) cards? and put (?:it|them|one|that card) into your hand\. Put the rest on the bottom of your deck in any order$", s)
    if m:
        n = int(m.group(1))
        take = int(m.group(3)) if m.group(3) else 1
        filt = _card_filter(m.group(4))
        return [("look", n, filt, take)]
    m = re.match(r"Look at the top (\d+) cards of your deck\. Put (?:one|1) into your hand and the (?:other|rest) into your inkwell facedown( and exerted)?$", s)
    if m:   # How Far I'll Go
        return [("look_ink", int(m.group(1)), bool(m.group(2)))]
    m = re.match(r"Look at the top (\d+) cards of your deck\. Put (\w+) into your hand and the (?:rest|other) on the bottom of your deck(?: in any order)?$", s)
    if m:
        return [("look", int(m.group(1)), {}, num(m.group(2)))]

    # ---- discard pile
    m = re.match(r"Return (?:a|an|up to (\d+)) (.*?) cards? (?:with cost (\d+) or less (?:each )?|named (.+?) )?from your discard to your hand$", s)
    if m:
        f = _card_filter(m.group(2) + (" named " + m.group(4) if m.group(4) else ""))
        if m.group(3):
            f["cost_max"] = int(m.group(3))
        return [("from_discard", f, int(m.group(1) or 1))]
    m = re.match(r"Play (?:a|an) (.*?)(?: with cost (\d+) or less)? from your discard for free$", s)
    if m:
        f = _card_filter(m.group(1))
        if m.group(2):
            f["cost_max"] = int(m.group(2))
        return [("play_free", "discard", f)]
    m = re.match(r"Play (?:a|an) (.*?)(?: with cost (\d+) or less)?(?: from your hand)? for free$", s)
    if m:
        f = _card_filter(m.group(1))
        if m.group(2):
            f["cost_max"] = int(m.group(2))
        return [("play_free", "hand", f)]
    m = re.match(r"Play (?:a|an) (.*?) with cost (\d+) for free$", s)
    if m:
        f = _card_filter(m.group(1))
        f["cost_max"] = f["cost_min"] = int(m.group(2))
        return [("play_free", "hand", f)]

    # ---- targeted effects
    m = re.match(r"Banish chosen character of yours to (.*)$", s)
    if m:
        return [("banish", {"scope": "chosen", "side": "own", "types": ("character",)}), ("ifdo", parse_effect(m.group(1)))]
    m = re.match(r"Return this card from your discard to your hand$", s)
    if m:
        return [("self_to_hand",)]
    m = re.match(r"(?:You may )?[Pp]ut the top card of your deck facedown under one of your characters or locations with Boost$", s)
    if m:
        return [("boost_free",)]
    m = re.match(r"Put (chosen .*?) into (?:its|their) player's inkwell facedown( and exerted)?$", s)
    if m:
        spec, rest = parse_target(m.group(1))
        _end(rest)
        return [("ink_target", spec, bool(m.group(2)))]
    m = re.match(r"Banish this (?:item|character|location)$", s)
    if m:
        return [("banish", {"scope": "self"})]
    m = re.match(r"Return this (?:item|character|card) to your hand$", s)
    if m:
        return [("bounce", {"scope": "self"})]
    m = re.match(r"Deal (\d+) damage to (.*)$", s)
    if m:
        spec, rest = parse_target(m.group(2))
        if rest.strip() == ". This damage can't be reduced by Resist" or rest.strip() == "":
            return [("damage", spec, int(m.group(1)), bool(rest.strip()))]
        raise Unparsed(rest)
    m = re.match(r"Put (\d+|a) damage counters? on (.*)$", s)
    if m:
        spec, rest = parse_target(m.group(2))
        _end(rest)
        return [("put_damage", spec, num(m.group(1)))]
    m = re.match(r"Banish (.*)$", s)
    if m:
        spec, rest = parse_target(m.group(1))
        _end(rest)
        return [("banish", spec)]
    m = re.match(r"Return (.*?) to (?:their player's|your|its player's|their) hand$", s)
    if m:
        spec, rest = parse_target(m.group(1))
        _end(rest)
        return [("bounce", spec)]
    m = re.match(r"Remove up to (\d+) damage from (.*)$", s)
    if m:
        spec, rest = parse_target(m.group(2))
        _end(rest)
        return [("heal", spec, int(m.group(1)))]
    m = re.match(r"Remove all damage from (.*)$", s)
    if m:
        spec, rest = parse_target(m.group(1))
        _end(rest)
        return [("heal", spec, 99)]
    m = re.match(r"Exert (.*)$", s)
    if m:
        spec, rest = parse_target(m.group(1))
        _end(rest)
        return [("exert", spec)]
    m = re.match(r"Ready (.*)$", s)
    if m:
        spec, rest = parse_target(m.group(1))
        _end(rest)
        return [("ready", spec)]
    m = re.match(r"Move (\d+) damage (?:counters? )?from (.*?) to (.*)$", s)
    if m:
        a, r1 = parse_target(m.group(2))
        b, r2 = parse_target(m.group(3))
        _end(r1)
        _end(r2)
        return [("move_damage", a, b, int(m.group(1)))]
    m = re.match(r"Move up to (\d+) damage (?:counters? )?from (.*?) to (.*)$", s)
    if m:
        a, r1 = parse_target(m.group(2))
        b, r2 = parse_target(m.group(3))
        _end(r1)
        _end(r2)
        return [("move_damage", a, b, int(m.group(1)))]
    m = re.match(r"Put (.*?) on the bottom of (?:their|its|your) (?:player's |players' )?decks?(?: in any order)?$", s)
    if m:
        spec, rest = parse_target(m.group(1))
        _end(rest)
        return [("tuck", spec)]
    m = re.match(r"Give (.*?) ([+-]\d+ \{[SWL]\}.*)$", s)
    if m:
        spec, rest = parse_target(m.group(1))
        dur, body = take_duration(m.group(2))
        return [("mods", spec, _stat_changes(body), dur or "turn")]

    # "<target> gets/gains ... <duration>" and "<target> can't ..."
    try:
        spec, rest = parse_target(s)
    except Unparsed:
        raise Unparsed("effect: " + s)
    rest = rest.strip()
    m = re.match(r"(gets?|gains?) (.*)$", rest)
    if m:
        dur, body = take_duration(rest)
        if dur is None:
            raise Unparsed("no duration: " + s)
        return [("mods", spec, _stat_changes(body), dur)]
    must_quest = bool(re.search(r"can't challenge and must quest", rest))
    rest = re.sub(r"can't challenge and must quest(?: if able)?( during their next turn)?(?: if able)?$", r"can't challenge\1", rest)
    if rest == "can't challenge":
        rest = "can't challenge during their next turn"
    m = re.match(r"can't (quest|challenge|ready|be challenged|quest or challenge|challenge or quest|sing songs)"
                 r"(?: at the start of their next turn| during their next turn| until the start of your next turn|"
                 r" for the rest of this turn| this turn)$", rest)
    if m:
        what = m.group(1)
        dur = "turn" if ("this turn" in rest) else "next"
        ws = ["quest", "challenge"] if "quest" in what and "challenge" in what and "be" not in what else [what]
        out = [("cant", spec, tuple(w.replace(" ", "_") for w in ws), dur)]
        if must_quest:
            # "... can't challenge and must quest if able during their next turn" (Cobra Bubbles, Gaston)
            out.append(("must_quest", {"scope": "prev"}))
        return out
    m = re.match(r"(?:is|are) dealt (\d+) damage$", rest)
    raise Unparsed("effect: " + s)


def _end(rest):
    if rest.strip(" ."):
        raise Unparsed("trailing: " + rest)


def _card_filter(s):
    """'Red Panda character card or a song' / 'character' / 'Detective character' -> filter dict."""
    s = s.strip()
    f = {}
    alts = re.split(r" or (?:a |an )?", s)
    out = []
    for a in alts:
        a = a.replace(" card", "").strip()
        m = re.match(r"([A-Z][\w'. -]*? )?(character|action|item|location|song|card)s?(?: named (.*))?$", a)
        if not m:
            raise Unparsed("card filter: " + s)
        out.append({"cls": (m.group(1) or "").strip() or None, "type": m.group(2), "name": m.group(3)})
    f["any"] = out
    return f


# --------------------------------------------------------------------------- conditions
def parse_cond(s):
    s = s.strip().rstrip(",")
    if " and " in s and not re.search(r"named \w+ and \w+", s):
        a, _, b = s.partition(" and ")
        try:
            return ("and", parse_cond(a), parse_cond(b if b.startswith(("you", "an", "a ", "this", "none", "if")) else b))
        except Unparsed:
            pass
    m = re.match(r"you have (\d+) or more cards in your discard$", s)
    if m:
        return ("discard_min", int(m.group(1)))
    m = re.match(r"you have a character or location in play with a card under (?:them|it)$", s)
    if m:
        return ("own_under",)
    m = re.match(r"there's a card under this character$|this character has at least one card under (?:it|him|her)$", s)
    if m:
        return ("has_under",)
    m = re.match(r"you have an ink drop$", s)
    if m:
        return ("ink_drop",)
    m = re.match(r"all cards in your inkwell are exerted$", s)
    if m:
        return ("ink_all_exerted",)
    m = re.match(r"you used Shift to play (?:him|her|it|them|this character)$", s)
    if m:
        return ("shifted",)
    m = re.match(r"(?:this character|he|she|it) is at a location$", s)
    if m:
        return ("at_location",)
    m = re.match(r"(?:this character|he|she|it|they) (?:has|had) a card under (?:him|her|it|them)$", s)
    if m:
        return ("has_under",)
    m = re.match(r"(?:this character|he|she|it) has (\d+) \{S\} or more$", s)
    if m:
        return ("self_str_min", int(m.group(1)))
    m = re.match(r"(\d+) or more cards were put into your discard this turn$", s)
    if m:
        return ("discarded_min", int(m.group(1)))
    m = re.match(r"an opponent has more cards in their inkwell than you$", s)
    if m:
        return ("opp_more_ink",)
    m = re.match(r"you(?:'ve)? played an? (action|item|location|character) this turn$", s)
    if m:
        return ("played_this_turn", m.group(1))
    m = re.match(r"you've played a song this turn$|you played a song this turn$", s)
    if m:
        return ("played_this_turn", "song")
    m = re.match(r"you played a (\w+) character this turn$", s)
    if m:
        return ("played_cls_this_turn", m.group(1))
    m = re.match(r"this is your first turn and you're not the first player$", s)
    if m:
        return ("underdog",)
    m = re.match(r"an opponent has an exerted character in play$", s)
    if m:
        return ("opp_has", {"exerted": True})
    m = re.match(r"an opponent has (\d+) or more ready characters in play$", s)
    if m:
        return ("opp_count", {"ready": True}, int(m.group(1)))
    m = re.match(r"an? (?:opposing )?(damaged )?(?:([A-Z][\w]*(?: or [A-Z]\w*)?) )?character is in play$", s)
    if m:
        f = {"cls": tuple(m.group(2).split(" or ")) if m.group(2) else None}
        if m.group(1):
            f["damaged"] = True
        return ("any_in_play", f, "opposing" in s)
    m = re.match(r"you have a character in play with damage$", s)
    if m:
        return ("own_has", {"damaged": True})
    m = re.match(r"you have (?:another|a) character with (\d+) \{(S|W)\} or more in play$|you have a character in play with (\d+) or more$", s)
    if m:
        return ("own_has", {"stat_min": (STATS.get(m.group(2) or "S"), int(m.group(1) or m.group(3)))})
    m = re.match(r"a character was banished this turn$", s)
    if m:
        return ("banished_this_turn", None)
    m = re.match(r"(?:one of your|a) (?:character named )?(.+?)(?: characters?)? (?:was|were) banished this turn$", s)
    if m:
        return ("banished_this_turn", m.group(1))
    m = re.match(r"you have an? (item|location|character) named (.+?) in play$", s)
    if m:
        return ("named", m.group(2), 1, False)
    m = re.match(r"you have characters named (.+?) and (.+?) in play$", s)
    if m:
        return ("and", ("named", m.group(1), 1, False), ("named", m.group(2), 1, False))
    m = re.match(r"there's an? (song|action|item|character|location) card in your discard$", s)
    if m:
        return ("discard_has", m.group(1), None, 1)
    m = re.match(r"you have (\d+) or more (\w+) character cards in your discard$", s)
    if m:
        return ("discard_has", "character", m.group(2), int(m.group(1)))
    m = re.match(r"you have a character card named (.+?) in your discard$", s)
    if m:
        return ("discard_named", m.group(1))
    m = re.match(r"being challenged$", s)
    if m:
        return ("being_challenged",)
    m = re.match(r"an opponent has (\d+) lore$", s)
    if m:
        return ("opp_lore_max", int(m.group(1)))
    m = re.match(r"none of your characters challenged this turn$", s)
    if m:
        return ("not", ("challenged_this_turn",))
    m = re.match(r"a character of yours (?:challenged|has challenged) this turn$", s)
    if m:
        return ("challenged_this_turn",)
    m = re.match(r"(?:a|any) character of yours quested this turn$|you've quested with a character this turn$", s)
    if m:
        return ("quested_this_turn",)
    m = re.match(r"you have (\d+) or more cards in your inkwell$", s)
    if m:
        return ("ink_min", int(m.group(1)))
    m = re.match(r"an opponent has (\d+) or more lore$", s)
    if m:
        return ("opp_lore_min", int(m.group(1)))
    m = re.match(r"you have (\d+) or more lore$", s)
    if m:
        return ("lore_min", int(m.group(1)))
    m = re.match(r"you have (\d+) or fewer cards in your hand$|you have (\d+) or less cards in your hand$", s)
    if m:
        return ("hand_max", int(m.group(1) or m.group(2)))
    m = re.match(r"you have no other characters in play$", s)
    if m:
        return ("not", ("count", 1, True))
    m = re.match(r"you have (?:a|an) (location|item) in play$", s)
    if m:
        return ("type_in_play", m.group(1))
    m = re.match(r"you have (\d+) or more (items|locations) in play$", s)
    if m:
        return ("type_in_play", m.group(2)[:-1], int(m.group(1)))
    m = re.match(r"you have (?:a|an) (?:character|card) named (.+?) in play$", s)
    if m:
        return ("named", m.group(1), 1, False)
    m = re.match(r"you have another (.+?) character in play$", s)
    if m:
        return ("cls", m.group(1), 1, True)
    m = re.match(r"you have (?:a|an) (.+?) character in play$", s)
    if m:
        return ("cls", m.group(1), 1, False)
    m = re.match(r"you have (\d+) or more other (.+?) characters in play$", s)
    if m:
        return ("cls", m.group(2), int(m.group(1)), True)
    m = re.match(r"you have (\d+) or more (.+?) characters in play$", s)
    if m:
        return ("cls", m.group(2), int(m.group(1)), False)
    m = re.match(r"you have (\d+) or more other characters in play$", s)
    if m:
        return ("count", int(m.group(1)), True)
    m = re.match(r"you have (\d+) or more characters in play$", s)
    if m:
        return ("count", int(m.group(1)), False)
    m = re.match(r"you have another character in play$", s)
    if m:
        return ("count", 1, True)
    m = re.match(r"you have a character with (\w+) in play$", s)
    if m:
        return ("kw_in_play", m.group(1).lower())
    m = re.match(r"you have an? (item|location) in play$", s)
    if m:
        return ("type_in_play", m.group(1))
    m = re.match(r"an opponent has more lore than you$", s)
    if m:
        return ("opp_more_lore",)
    m = re.match(r"you have no cards in your hand$", s)
    if m:
        return ("hand_max", 0)
    m = re.match(r"an opponent has more cards in their hand than you$", s)
    if m:
        return ("opp_more_cards",)
    m = re.match(r"this character is exerted$", s)
    if m:
        return ("self_exerted",)
    m = re.match(r"this character has no damage$", s)
    if m:
        return ("self_undamaged",)
    m = re.match(r"this character (?:is damaged|has damage)$", s)
    if m:
        return ("self_damaged",)
    m = re.match(r"it's your turn$|during your turn$", s)
    if m:
        return ("my_turn",)
    m = re.match(r"you have (\d+) or more cards in your hand$", s)
    if m:
        return ("hand_min", int(m.group(1)))
    m = re.match(r"you played (?:a|another) (character|song|action) this turn$", s)
    if m:
        return ("played_this_turn", m.group(1))
    m = re.match(r"there's a card under (?:this character|him|her|them|it)$", s)
    if m:
        return ("has_under",)
    m = re.match(r"you have a character here$", s)
    if m:
        return ("char_here",)
    m = re.match(r"(?:a|any) character of yours quested this turn$", s)
    raise Unparsed("cond: " + s)


# --------------------------------------------------------------------------- abilities
_NAME_RE = re.compile(r"^((?:[A-Z0-9][A-Z0-9'!?,.&\-*]*|\.\.\.|[A-Z]'[A-Z]+)(?: (?:[A-Z0-9][A-Z0-9'!?,.&\-*]*|\.\.\.)|\.\.\.)*)\s+(?=[A-Z][a-z]|\{|\d|[+-]\d|Ü|\*|-|•)")

_TRIGGERS = [
    (r"When you play this (?:character|item|location) and whenever (?:he|she|it|they|this character) quests?,? ", ("play+quest",)),
    (r"When you play this (?:character|item|location),? ", ("play",)),
    (r"Whenever this character quests,? ", ("quest",)),
    (r"When this character is banished in a challenge,? ", ("banished_challenge",)),
    (r"When this character is banished,? ", ("banished",)),
    (r"Whenever this character is banished,? ", ("banished",)),
    (r"When this (?:item|location) is banished,? ", ("banished",)),
    (r"Whenever this character challenges another character,? ", ("challenges",)),
    (r"Whenever this character is challenged,? ", ("challenged",)),
    (r"When this character is challenged and banished,? ", ("banished_challenged",)),
    (r"(?:During your turn, )?[Ww]henever this character banishes another character in a challenge,? ", ("banishes",)),
    (r"At the start of your turn,? ", ("start",)),
    (r"At the end of your turn,? ", ("end",)),
    (r"Whenever you play (?:a|an) (song)s?,? ", ("you_play", "song", None, False)),
    (r"Whenever you play (?:a|an) (action)(?: that isn't a song)?,? ", ("you_play", "action", None, False)),
    (r"Whenever you play (?:a|an) (item),? ", ("you_play", "item", None, False)),
    (r"Whenever you play (?:a|an) (location),? ", ("you_play", "location", None, False)),
    (r"Whenever you play (?:a|an) (?:(?P<cls>[A-Z][\w ]*?) )?(character),? ", ("you_play", "character", "cls", False)),
    (r"Whenever you play another (?:(?P<cls>[A-Z][\w ]*?) )?(character),? ", ("you_play", "character", "cls", True)),
    (r"Whenever one of your other (?:(?P<cls>[A-Z][\w ]*?) )?characters quests,? ", ("your_quests", "cls", True)),
    (r"Whenever one of your (?:(?P<cls>[A-Z][\w ]*?) )?characters quests,? ", ("your_quests", "cls", False)),
    (r"Whenever an opposing character is banished in a challenge,? ", ("opp_banished_challenge",)),
    (r"When this character leaves play,? ", ("leaves_play",)),
    (r"Whenever an opposing character is banished,? ", ("opp_banished",)),
    (r"Whenever (?:a|another) character is banished,? ", ("any_banished",)),
    (r"Whenever one of your other (?:(?P<cls>[A-Z][\w ]*?) )?characters is banished in a challenge,? ", ("your_banished_ch", "cls")),
    (r"When this character is challenged,? ", ("challenged",)),
    (r"Whenever (?:he|she|it) challenges another character,? ", ("challenges",)),
    (r"Whenever one of your (?:other )?(?:(?P<cls>[A-Z][\w ]*?) )?characters challenges another character,? ", ("your_challenges", "cls")),
    (r"Whenever one of your (?:other )?(?:(?P<cls>[A-Z][\w ]*?) )?characters banishes another character in a challenge,? ", ("your_banishes", "cls")),
    (r"Whenever you put a card under this character,? ", ("boosted",)),
    (r"Whenever you put a card under one of your characters or locations,? ", ("you_boost",)),
    (r"Whenever an opponent plays a (song|character|action|item),? ", ("opp_play", "1")),
    (r"Whenever a character quests while here,? ", ("here_quests",)),
    (r"Whenever (?:a|one of your) characters? is banished while here,? ", ("here_banished",)),
    (r"Whenever one of your (?:other )?characters is banished,? ", ("your_banished",)),
    # engine events (generic.emit) with a filter on who / what the event is about (generic._ev_ok)
    (r"Whenever (?:a|one of your) characters? moves? here,? ", ("ev:moved", "here")),
    (r"Whenever you move a character here,? ", ("ev:moved", "here")),
    (r"Whenever this character moves to a location,? ", ("ev:moved", "self")),
    (r"Whenever this character sings a song,? ", ("ev:sing", "self")),
    (r"Whenever this character (?:exerts|becomes exerted),? ", ("ev:exert", "self")),
    (r"Whenever an opposing character becomes exerted,? ", ("ev:exert", "opp")),
    (r"Whenever (?:a card is put into your inkwell|you put a card into your inkwell),? ", ("ev:ink", "own")),
    (r"Whenever you remove (?:1 or more )?damage from (?:one of your characters|a character of yours),? ", ("ev:heal", "own")),
    (r"Whenever you remove an ink drop,? ", ("ev:drop_removed", "own")),
    (r"Whenever a card leaves your discard,? ", ("ev:leave_discard", "own")),
]


def _split_sentences(s):
    # keep "Look at the top N ... Put the rest ..." together
    parts = re.split(r"(?<=\.) (?=[A-Z])", s.strip())
    out = []
    for p in parts:
        if out and (out[-1].startswith("Look at the top") and not out[-1].endswith("any order.")
                    and not re.search(r"bottom of your deck\.$", out[-1])):
            out[-1] += " " + p
        else:
            out.append(p)
    return out


def parse_body(text):
    """Effect text (one or more sentences) -> (effects, partial)."""
    m = re.match(r"(?:You may )?[Cc]hoose one:\s*(.*)$", text.strip())
    if m:
        opts = [x.strip() for x in re.split(r"\s*[•*]\s+|\s+-\s+(?=[A-Z])|^-\s+", m.group(1)) if x.strip()]
        modes = []
        for o in opts:
            effs, part = parse_body(o)
            if part:
                raise Unparsed("mode: " + o)
            modes.append(effs)
        if len(modes) < 2:
            raise Unparsed("modes: " + text)
        return [("choose", modes)], False
    effects = []
    bad = 0
    sents = _split_sentences(text)
    for i, sent in enumerate(sents):
        sent = sent.strip()
        # "If ..., <effect>" inside the body
        m = re.match(r"If (.+?), (.*)$", sent)
        mi = re.match(r"If (.+?), (.*?) instead\.?$", sent)
        try:
            if mi and effects:
                cond = parse_cond(mi.group(1))
                new = parse_effect(mi.group(2))
                effects[-1] = ("ifelse", cond, new, [effects[-1]])
                continue
            if m and not sent.startswith("If you do"):
                cond = parse_cond(m.group(1))
                effects.append(("if", cond, parse_effect(m.group(2))))
                continue
            m2 = re.match(r"If you do, (.*)$", sent)
            if m2:
                effects.append(("ifdo", parse_effect(m2.group(1))))
                continue
            m2 = re.match(r"(?:They|He|She|It) can't (quest|challenge|quest or challenge) for the rest of this turn\.?$", sent)
            if m2:
                effects.append(("cant", {"scope": "prev"}, tuple(m2.group(1).split(" or ")), "turn"))
                continue
            effects += parse_effect(sent)
        except Unparsed:
            # a rider we can't do ("If ... instead", "For each ...") is dropped; anything else and
            # the ability is left out entirely rather than run half of it
            if i == 0 or not re.match(r"(If |Otherwise|This damage|For each|That |Then, if)", sent):
                raise
            # kept as an explicit node (lorcana/ir.py Unsupported) instead of disappearing; the engine skips it
            effects.append(("unsupported", sent, "rider"))
            bad += 1
    return effects, bad > 0


_START_RE = re.compile(r"(?<= )(?=\{E\}|\d+ \{I\}|(?:When|Whenever|At the|During|While|If|Once|Your|This|Each|Chosen|"
                       r"For each|Characters|Opposing|All|You|Banish|Choose|Deal|Draw|Return|Exert|Ready|Look|Put|"
                       r"Remove|Gain|Play|Reveal|Move|Get|Discard)\b)")


def parse_ability(line, d):
    """One ability line of card d -> Ability (raises Unparsed). The ability's name (if any) is found by
    trying each place the effect text could start."""
    m = _NAME_RE.match(line)
    starts = [m.end()] if m else []
    starts += [0] + [x.start() for x in _START_RE.finditer(line)]
    err = None
    for st in dict.fromkeys(starts):
        try:
            return _parse_ability(line[:st].strip(), line[st:].strip(), line, d)
        except (Unparsed, KeyError, ValueError, IndexError) as e:
            err = err or e
    raise err if isinstance(err, Unparsed) else Unparsed(line)


def _parse_ability(name, body, line, d):
    ab = Ability(name=name, trigger=None, text=line)

    # ---- activated: "{E}, 2 {I} - effect"
    m = re.match(r"((?:\{E\}|\d+ \{I\}|Banish this (?:item|character)|Choose and discard (?:a|an) (?:\w+ )?card)"
                 r"(?:, (?:\{E\}|\d+ \{I\}|Banish this (?:item|character)|Choose and discard (?:a|an) (?:\w+ )?card))*) [—-] (.*)$", body)
    if m:
        cost = {"exert": "{E}" in m.group(1), "ink": 0, "banish_self": "Banish this" in m.group(1),
                "discard": 1 if "discard" in m.group(1) else 0}
        mi = re.search(r"(\d+) \{I\}", m.group(1))
        if mi:
            cost["ink"] = int(mi.group(1))
        ab.trigger, ab.cost = ("activated",), cost
        ab.effects, ab.partial = parse_body(m.group(2))
        return ab

    m = re.match(r"Once (?:during|per) your turn, (.*)$", body)
    if m:
        ab.once = True
        body = m.group(1)
        body = body[0].upper() + body[1:]
    m = re.match(r"During (your turn|an opponent's turn|opponents' turns), ((?:when|whenever) .*)$", body)
    if m:
        ab.cond = ("my_turn",) if m.group(1) == "your turn" else ("opp_turn",)
        body = m.group(2)[0].upper() + m.group(2)[1:]

    for pat, trig in _TRIGGERS:
        m = re.match(pat, body)
        if m:
            rest = body[m.end():]
            if trig[0] in ("you_play", "your_quests", "your_challenges", "your_banishes", "your_banished_ch"):
                cls = m.groupdict().get("cls")
                trig = tuple(cls if x == "cls" else x for x in trig)
            if trig[0] == "opp_play":
                trig = ("opp_play", m.group(1))
            ab.trigger = trig
            mc = re.match(r"if (.+?), (.*)$", rest)
            if mc:
                ab.cond = parse_cond(mc.group(1))
                rest = mc.group(2)
            mp = re.match(r"you may pay (\d+) \{I\} to (.*)$", rest)
            if mp:
                ab.cost = {"ink": int(mp.group(1)), "optional": True}
                rest = mp.group(2)
            md = re.match(r"you may choose and discard a card to (.*)$", rest)
            if md:
                ab.cost = {"discard": 1, "optional": True}
                rest = md.group(1)
            rest = rest[0].upper() + rest[1:] if rest else rest
            ab.effects, ab.partial = parse_body(rest)
            return ab

    # ---- actions: the whole text is the effect
    if d.type == "action":
        ab.trigger = ("action",)
        ab.effects, ab.partial = parse_body(body)
        return ab

    # ---- statics
    st = parse_static(body, d)
    if st is not None:
        ab.trigger = ("static",)
        ab.effects = st
        return ab
    raise Unparsed(line)


def parse_static(body, d):
    """Continuous effects -> list of ('aura', who, changes, cond) / ('flag', ...) / ('cost', n, cond)."""
    s = body.strip().rstrip(".")
    cond = None
    m = re.match(r"(?:While|If|As long as) (.+?), (.*)$", s)
    if m:
        cond = parse_cond(m.group(1))
        s = m.group(2)
        s = s[0].upper() + s[1:]
    m = re.match(r"(.*) while (.+)$", s)
    if m and cond is None and "while here" not in s:
        cond = parse_cond(m.group(2))
        s = m.group(1)
    m = re.match(r"During your turn, (.*)$", s)
    if m and cond is None:
        cond = ("my_turn",)
        s = m.group(1)[0].upper() + m.group(1)[1:]
    m = re.match(r"During (?:an opponent's turn|opponents' turns), (.*)$", s)
    if m and cond is None:
        cond = ("opp_turn",)
        s = m.group(1)[0].upper() + m.group(1)[1:]

    m = re.match(r"This character enters play with (\d+) damage$", s)
    if m:
        return [("flag", "enter_damage", int(m.group(1)))]
    if re.match(r"This (?:character|item|location) enters play exerted$", s):
        return [("flag", "enters_exerted", cond)]
    if re.match(r"This character may enter play exerted$", s):
        return [("flag", "may_enter_exerted", cond)]
    m = re.match(r"This character can't (challenge|quest|be challenged|sing songs|ready|quest or challenge)$", s)
    if m:
        return [("flag", "cant_" + m.group(1).replace(" ", "_"), cond)]
    m = re.match(r"This character can challenge ready characters$", s)
    if m:
        return [("flag", "challenge_ready", cond)]
    m = re.match(r"You pay (\d+) \{I\} less to play this (?:character|item|action|location)$", s)
    if m:
        return [("cost", int(m.group(1)), cond)]
    m = re.match(r"For each (.+?), you pay (\d+) \{I\} less to play this (?:character|item|action|location)$", s)
    if m and cond is None:
        what = m.group(1)
        mm = re.match(r"(?:(\w+) )?(character|action|item|song|location)? ?card in your discard$", what)
        if mm:
            return [("cost_per", int(m.group(2)), ("discard", mm.group(2) or "card", mm.group(1)))]
        if what in ("character you have in play", "location you have in play", "item you have in play"):
            return [("cost_per", int(m.group(2)), ("play", what.split()[0], None))]
        raise Unparsed("cost per: " + what)
    m = re.match(r"This character can't move to locations$", s)
    if m:
        return [("flag", "cant_move", cond)]
    m = re.match(r"This character can't ready at the start of your turn$", s)
    if m:
        return [("flag", "cant_ready", cond)]
    m = re.match(r"(?:This (?:character|item|location)) (?:gets|gains) (.*)$", s)
    if m and cond is not None:
        return [("aura", {"scope": "self"}, _stat_changes(m.group(1)), cond)]
    m = re.match(r"(Your )?(?:([A-Z]\w+) )?[Cc]haracters (?:here )?(?:get|gain) (.*?)(?: while here)?$", s)
    if m and ("while here" in s or "characters here" in s):
        who = {"scope": "each", "types": ("character",), "here": True}
        if m.group(1):
            who["side"] = "own"
        if m.group(2) and m.group(2) not in ("Your",):
            who["cls"] = (m.group(2),)
        return [("aura", who, _stat_changes(m.group(3)), cond)]
    m = re.match(r"(?:Characters|Your characters) (?:get|gain) (.*) while here$", s)
    if m:
        who = {"scope": "each", "types": ("character",), "here": True}
        if s.startswith("Your"):
            who["side"] = "own"
        return [("aura", who, _stat_changes(m.group(1)), cond)]
    m = re.match(r"(?:This (?:character|item|location)|(?:He|She|It)) (?:gets|gains) (.*)$", s)
    if m:
        body2 = m.group(1)
        mf = re.match(r"\+(\d+) \{(S|W|L)\} for each (.*)$", body2)
        if mf and not mf.group(3).startswith(FOR_EACH):
            raise Unparsed("for each: " + mf.group(3))
        if mf:
            return [("aura_per", {"scope": "self"}, STATS[mf.group(2)], int(mf.group(1)), mf.group(3), cond)]
        return [("aura", {"scope": "self"}, _stat_changes(body2), cond)]
    m = re.match(r"((?:Your|Opposing|Each opposing|All opposing|Your other|Each of your) .*?) (?:get|gain|gets|gains) (.*)$", s)
    if m:
        who, rest = parse_target(m.group(1).replace("Opposing", "each opposing").replace("Your other", "your other"))
        if rest.strip():
            raise Unparsed("static who: " + s)
        if m.group(1).startswith("Your other"):
            who["other"] = True
        if m.group(1).startswith(("Your", "Each of your")):
            who["side"] = "own"
        if "side" not in who and m.group(1).lower().startswith(("each opposing", "opposing", "all opposing")):
            who["side"] = "opp"
        return [("aura", who, _stat_changes(m.group(2)), cond)]
    return None


def parse_card(d):
    """CardDef -> (abilities, unparsed lines)."""
    abil, bad = [], []
    lines = list(d.abilities)
    # "Choose one:" + bullet lines: modal effects -> join
    joined = []
    for ln in lines:
        if joined and re.match(r"^[•*\-] ", ln) and re.search(r"[Cc]hoose one|following|:\s*$", joined[-1]):
            joined[-1] += " " + ln
        else:
            joined.append(ln)
    for ln in joined:
        if re.search(r"choose one of the following", ln, re.I):
            bad.append(ln)
            continue
        try:
            abil.append(parse_ability(ln, d))
        except (Unparsed, KeyError, ValueError, IndexError):
            bad.append(ln)
    return abil, bad

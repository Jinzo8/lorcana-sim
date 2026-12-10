"""Card definitions for the cards the simulator currently supports.

Data (cost, stats, ink, classifications) comes from the duels.ink card database.
Abilities are implemented by hand in abilities.py and attached by card id.
"""
import json
import os
import re
from dataclasses import dataclass, field, replace
from typing import Optional


@dataclass(frozen=True)
class CardDef:
    id: str
    name: str            # base name, e.g. "Judy Hopps"
    version: str         # e.g. "Lead Detective"
    type: str            # character | action | item | location
    colors: tuple
    cost: int
    inkable: bool
    strength: int = 0
    willpower: int = 0
    lore: int = 0
    classifications: tuple = ()
    song: bool = False
    # keywords
    shift: Optional[int] = None
    shift_names: tuple = ()   # names this can shift onto (defaults to own name)
    singer: Optional[int] = None
    sing_together: Optional[int] = None
    support: bool = False
    resist: int = 0
    bodyguard: bool = False
    evasive: bool = False
    alert: bool = False
    rush: bool = False
    ward: bool = False
    reckless: bool = False
    challenger: int = 0
    boost: Optional[int] = None
    cant_challenge: bool = False
    adventurous: bool = False
    may_enter_exerted: bool = False
    text: str = ""
    # added with the Core card database (lorcana/data/core_cards.json)
    move_cost: Optional[int] = None    # locations
    vanish: bool = False
    shift_any: bool = False            # Universal Shift
    shift_class: Optional[str] = None  # "[Classification] Shift": shift onto a character with that class
    duo_shift: bool = False            # "Duo Shift": onto two characters, one with each of its names
    combo_shift: bool = False          # "Combo Shift": onto one character with either name, or two (one each)
    temp_shift: bool = False           # "Temporary Shift": returns to hand at the end of the turn it was shifted
    abilities: tuple = ()              # ability texts (keywords stripped), parsed by textparse.py
    handwritten: bool = True           # abilities implemented by hand in abilities.py

    @property
    def full_name(self):
        return f"{self.name} - {self.version}" if self.version else self.name

    def has_class(self, c):
        # ink colors parse as a class filter too ("your other Ruby characters"): match the card's ink
        return c in self.classifications or c.lower() in self.colors


def C(id, full, type, colors, cost, inkable, s=0, w=0, l=0, cls=(), **kw):
    name, _, version = full.partition(" - ")
    return CardDef(id=id, name=name, version=version, type=type, colors=tuple(colors.split(",")),
                   cost=cost, inkable=inkable, strength=s, willpower=w, lore=l,
                   classifications=tuple(cls), **kw)


CARDS = {c.id: c for c in [
    # ---------------- Porfiry (Amber/Sapphire detectives) ----------------
    C("14-16", "Elisa Maza - Hardworking Detective", "character", "amber", 4, True, 3, 4, 1, ("Storyborn", "Hero", "Detective")),
    C("11-10", "Fangmeyer - Icy Officer", "character", "amber", 5, False, 4, 4, 2, ("Storyborn", "Ally", "Detective")),
    C("13-15", "Gaston - Superior Archer", "character", "amber", 5, True, 3, 4, 1, ("Storyborn", "Villain")),
    C("14-206", "Judy Hopps - Always Vigilant", "character", "amber", 4, True, 4, 4, 1, ("Dreamborn", "Hero", "Detective"), shift=2),
    C("14-PD1-13", "Judy Hopps - Day Camp Instructor", "character", "sapphire", 2, False, 2, 2, 1, ("Storyborn", "Hero", "Detective"), support=True),
    C("14-9", "Judy Hopps - Helpful Officer", "character", "amber", 1, True, 2, 1, 1, ("Storyborn", "Hero", "Detective")),
    C("10-235", "Judy Hopps - Lead Detective", "character", "sapphire", 6, True, 6, 4, 2, ("Floodborn", "Hero", "Detective"), shift=4),
    C("10-D23-14", "Judy Hopps - Uncovering Clues", "character", "sapphire", 4, True, 3, 3, 1, ("Storyborn", "Hero", "Detective")),
    C("14-RPH-5", "Nick Wilde - Providing Backup", "character", "amber", 2, True, 3, 2, 1, ("Storyborn", "Ally", "Detective")),
    C("14-14", "Nick Wilde - Toy Drive Officer", "character", "amber", 4, False, 2, 4, 1, ("Dreamborn", "Ally", "Detective"), support=True),
    C("13-34", "Besties, Assemble!", "action", "amber", 1, True),
    C("10-19", "Mowgli - Man Cub", "character", "amber", 2, True, 1, 2, 1, ("Storyborn", "Hero")),
    C("10-5", "Higgins - Undercover Officer", "character", "amber", 1, True, 2, 2, 1, ("Dreamborn", "Ally", "Detective")),
    C("12-11", "Hamm - Piggy Bank", "character", "amber", 2, True, 2, 3, 1, ("Storyborn", "Ally", "Toy")),
    C("10-217", "Daisy Duck - Ghost Finder", "character", "sapphire", 2, True, 2, 3, 1, ("Dreamborn", "Hero", "Detective"), support=True),
    C("10-207", "The Horseman Strikes!", "action", "amber", 3, True),
    C("10-137", "Judy Hopps - On the Case", "character", "sapphire", 3, True, 4, 3, 1, ("Storyborn", "Hero", "Detective")),

    # ---------------- Lilo & Stitch Songs (Amber/Steel, duels.ink meta bot deck) ----------------
    C("11-2", "Lilo - Snow Artist", "character", "amber", 1, True, 1, 2, 1, ("Storyborn", "Hero")),
    C("13-180", "Stitch - Protector of Frogs", "character", "steel", 1, True, 1, 3, 1, ("Storyborn", "Hero", "Alien")),
    C("11-25", "Angel - Siren Singer", "character", "amber", 2, True, 2, 2, 1, ("Storyborn", "Ally", "Alien"), singer=3),
    C("11-13", "Grandmother Willow - Ancient Advisor", "character", "amber", 2, False, 1, 2, 1, ("Storyborn", "Mentor")),
    C("11-195", "Lilo - Bundled Up", "character", "steel", 2, False, 1, 2, 2, ("Dreamborn", "Hero")),
    C("13-10", "Lilo - Patient Weaver", "character", "amber", 2, True, 2, 3, 1, ("Storyborn", "Hero"), support=True),
    C("4-25", "Ursula - Vanessa", "character", "amber", 2, True, 1, 4, 1, ("Storyborn", "Villain", "Sorcerer"), singer=4),
    C("11-29", "Akood et Emuti", "action", "amber", 3, False, song=True),
    C("9-174", "Lilo - Best Explorer Ever", "character", "steel", 3, True, 2, 2, 1, ("Storyborn", "Hero")),
    C("13-16", "Meilin Lee - Losing Control", "character", "amber", 3, True, 2, 3, 1, ("Storyborn", "Hero", "Red Panda")),
    C("11-18", "Pleakley - Arctic Naturalist", "character", "amber", 3, True, 2, 4, 1, ("Dreamborn", "Ally", "Alien")),
    C("2-201", "Strength of a Raging Fire", "action", "steel", 3, True, song=True),
    C("2-31", "World's Greatest Criminal Mind", "action", "amber", 3, True, song=True),
    C("11-191", "Angel - Experiment 624", "character", "steel", 4, True, 3, 3, 1, ("Storyborn", "Ally", "Alien")),
    C("10-17", "Ariel - Ethereal Voice", "character", "amber", 4, True, 3, 4, 2, ("Storyborn", "Hero", "Princess", "Whisper"), boost=1),
    C("11-11", "Chief Powhatan - Protective Leader", "character", "amber", 4, True, 5, 5, 1, ("Storyborn", "Mentor", "King"), bodyguard=True, cant_challenge=True),
    C("10-197", "He Hurled His Thunderbolt", "action", "steel", 4, False, song=True),
    C("13-31", "Lilo & Stitch - Fun-Loving Friends", "character", "amber,steel", 5, True, 3, 5, 3, ("Storyborn", "Team", "Hero", "Alien"),
      shift=3, shift_names=("Lilo", "Stitch"), resist=1, support=True),
    C("11-7", "Stitch - Carefree Snowboarder", "character", "amber", 5, True, 4, 5, 2, ("Storyborn", "Hero", "Alien")),
    C("10-173", "Goliath - Clan Leader", "character", "steel", 6, True, 6, 5, 2, ("Dreamborn", "Hero", "Gargoyle")),
    C("4-28", "Look at This Family", "action", "amber", 7, True, song=True, sing_together=7),
    # ---------------- Porfiry v2 additions ----------------
    C("10-7", "Eilonwy - Princess of Llyr", "character", "amber", 1, True, 2, 1, 1, ("Storyborn", "Ally", "Princess"), support=True),
    C("12-140", "Fauna - Good-Natured Fairy", "character", "sapphire", 1, True, 2, 1, 1, ("Storyborn", "Ally", "Fairy"), support=True),
    C("9-21", "Pluto - Friendly Pooch", "character", "amber", 1, False, 0, 2, 1, ("Storyborn", "Ally")),
    C("10-12", "Bagheera - Cautious Explorer", "character", "amber", 3, True, 4, 4, 1, ("Storyborn", "Ally")),

    # ---------------- Worlds 2026 #6 Amber/Steel (PandemoniumHeart) ----------------
    C("14-23", "Mickey Mouse - Best in Town", "character", "amber", 1, True, 0, 4, 2, ("Dreamborn", "Hero"), adventurous=True, cant_challenge=True),
    C("11-1", "Thomas - Wide-Eyed Recruit", "character", "amber", 1, True, 0, 4, 1, ("Storyborn", "Ally")),
    C("13-18", "Mike Wazowski - Heroic Climber", "character", "amber", 2, False, 0, 4, 1, ("Storyborn", "Hero", "Monster")),
    C("11-3", "Pudge - Controls the Weather", "character", "amber", 2, True, 1, 3, 1, ("Storyborn", "Deity")),
    C("14-182", "Toulouse - Rough and Tumble", "character", "steel", 2, True, 1, 2, 1, ("Storyborn", "Ally")),
    C("14-15", "Clawhauser - Safety Officer", "character", "amber", 3, True, 3, 5, 1, ("Storyborn", "Ally", "Detective"), bodyguard=True),
    C("11-20", "Nani - Stage Manager", "character", "amber", 3, True, 3, 3, 1, ("Dreamborn", "Hero")),
    C("12-22", "Dale - Ready for His Shot", "character", "amber", 4, True, 0, 4, 2, ("Dreamborn", "Hero")),
    C("10-DIS-6", "Mickey Mouse - Amber Champion", "character", "amber", 4, True, 2, 5, 1, ("Dreamborn", "Hero")),
    C("12-26", "Mickey Mouse - Expedition Leader", "character", "amber", 4, True, 2, 3, 2, ("Dreamborn", "Hero"), may_enter_exerted=True),
    C("9-P3-8", "Strength of a Raging Fire", "action", "steel", 3, True, song=True),
    # ---------------- Worlds 2026 #1 Emerald/Amber "Circle of Life" (Jacob Frank) ----------------
    # Stats and text from the Lorcast card database (api.lorcast.com), 2026-12-07.
    C("13-85", "Aladdin - Doing His Part", "character", "emerald", 2, True, 3, 2, 1, ("Dreamborn", "Hero")),
    C("12-79", "Lenny - Toy Binoculars", "character", "emerald", 3, True, 0, 2, 1, ("Storyborn", "Ally", "Toy")),
    C("14-89", "Max Goof - Karaoke Star", "character", "emerald", 3, True, 1, 3, 1, ("Dreamborn", "Hero")),
    C("9-75", "Max Goof - Rebellious Teen", "character", "emerald", 3, True, 2, 2, 1, ("Storyborn", "Hero")),
    C("13-81", "Tod - Clever Fox", "character", "emerald", 3, True, 1, 2, 1, ("Storyborn", "Hero")),
    C("11-77", "Chernabog - Unnatural Force", "character", "emerald", 5, False, 5, 4, 2, ("Storyborn", "Villain")),
    C("14-88", "Don Karnage - Debonair Pirate", "character", "emerald", 6, False, 3, 6, 2, ("Dreamborn", "Villain", "Prince", "Pirate"), shift=4),
    C("9-77", "Max Goof - Chart Topper", "character", "emerald", 6, True, 4, 5, 2, ("Floodborn", "Hero"), shift=4),
    C("12-82", "Milo Thatch - Getting His Hands Dirty", "character", "emerald", 7, True, 5, 5, 3, ("Dreamborn", "Hero"), ward=True),
    C("9-73", "Prince Phillip - Vanquisher of Foes", "character", "emerald", 9, True, 6, 6, 3, ("Floodborn", "Hero", "Prince"), shift=6, evasive=True),
    C("11-94", "Strike a Good Match", "action", "emerald", 2, True, song=True),
    C("10-97", "Malicious, Mean, and Scary", "action", "emerald", 3, True, song=True),
    C("13-101", "To Wither a Flower", "action", "emerald", 4, False, song=True),
    C("9-26", "Circle of Life", "action", "amber", 8, True, song=True, sing_together=8),
    # ---------------- seen on duels.ink (advisor) ----------------
    # DISCIPLINE AND STRENGTH {E}, 2 {I}: chosen character gets +2 {S} this turn; whenever they
    # challenge another character this turn, you may draw a card. (Inkable not confirmed.)
    C("9-134", "Medallion Weights", "item", "ruby", 2, True),
]}

# Reprints: duels.ink ids of other printings of a card the sim already implements.
# The advisor maps these to the sim's id so the card keeps its abilities.
REPRINTS = {
    "3-18": "9-21",     # Pluto - Friendly Pooch (Into the Inklands printing)
    "4-132": "9-134",   # Medallion Weights (Ursula's Return printing)
}


HANDWRITTEN = set(CARDS)
ALIASES = {}    # other printings' ids -> canonical id


KEYWORDS = ("Evasive", "Bodyguard", "Ward", "Rush", "Reckless", "Alert", "Support", "Vanish")
_KW_RE = re.compile(r"^(Universal Shift|Shift|Temporary(?: [A-Z][a-z]+)* Shift|[A-Z][a-z]+ Shift|Singer|Sing Together|Resist|Challenger|Boost)"
                    r" \+?(\d+)(?: \{I\})?\s*|^(" + "|".join(KEYWORDS) + r")\b\s*")


def split_keywords(lines):
    """Pull keyword abilities off the front of each ability line. Returns (keywords dict, other lines)."""
    kws, rest = {}, []
    for line in lines:
        while True:
            m = _KW_RE.match(line)
            if not m:
                break
            if m.group(3):
                kws[m.group(3).lower()] = True
            else:
                kws[m.group(1)] = int(m.group(2))
            line = line[m.end():].lstrip(" .,")
        if line:
            rest.append(line)
    return kws, rest


def _from_db(e):
    kws, rest = split_keywords(e["abilities"])
    kw = dict(evasive=kws.get("evasive", False), bodyguard=kws.get("bodyguard", False),
              ward=kws.get("ward", False), rush=kws.get("rush", False), reckless=kws.get("reckless", False),
              alert=kws.get("alert", False), support=kws.get("support", False), vanish=kws.get("vanish", False),
              resist=kws.get("Resist", 0), challenger=kws.get("Challenger", 0), singer=kws.get("Singer"),
              sing_together=kws.get("Sing Together"), boost=kws.get("Boost"))
    for k, v in kws.items():
        if k == "Shift":
            kw["shift"] = v
        elif k == "Universal Shift":
            kw["shift"], kw["shift_any"] = v, True
        elif isinstance(k, str) and k.startswith("Temporary"):
            kw["shift"], kw["temp_shift"] = v, True
            if k != "Temporary Shift":
                kw["shift_class"] = k[len("Temporary "):-6]
        elif k in ("Combo Shift", "Duo Shift", "Team Shift"):
            kw["shift"] = v      # onto a character with (one of) its names
            if k == "Duo Shift":
                kw["duo_shift"] = True
            elif k == "Combo Shift":
                kw["combo_shift"] = True
        elif isinstance(k, str) and k.endswith(" Shift"):
            kw["shift"], kw["shift_class"] = v, k[:-6]
    typ = e["type"]
    return CardDef(id=e["id"], name=e["name"], version=e["version"], type=typ, colors=tuple(e["colors"]),
                   cost=e["cost"], inkable=e["inkable"], strength=e["s"], willpower=e["w"], lore=e["l"],
                   classifications=tuple(e["cls"]), song=e["song"], move_cost=e["move"],
                   text=" / ".join(e["abilities"]), abilities=tuple(rest), handwritten=False, **kw)


def _load_db():
    path = os.path.join(os.path.dirname(__file__), "data", "core_cards.json")
    if not os.path.exists(path):
        return
    with open(path, encoding="utf-8") as f:
        db = json.load(f)["cards"]
    by_name = {d.full_name.lower(): cid for cid, d in CARDS.items()}
    for e in db:
        full = (e["name"] + (" - " + e["version"] if e["version"] else "")).lower()
        ids = [e["id"]] + e["alt"]
        hand = by_name.get(full)
        if hand is not None:
            # hand-written card: keep it, but remember its ability text and the other printings' ids
            CARDS[hand] = replace(CARDS[hand], abilities=split_keywords(e["abilities"])[1],
                                  text=CARDS[hand].text or " / ".join(e["abilities"]))
            for i in ids:
                if i != hand and i not in HANDWRITTEN:
                    ALIASES[i] = hand
            continue
        d = _from_db(e)
        CARDS[d.id] = d
        for i in e["alt"]:
            if i not in CARDS:
                ALIASES[i] = d.id


_load_db()
for _a, _c in ALIASES.items():
    CARDS.setdefault(_a, CARDS[_c])


LEGACY = set()   # ids of sets 1-8 cards loaded from legacy_cards.json (not Core; abilities only as the generic parser reads them)


def _load_legacy():
    """Sets 1-8 cards that Core never reprinted (lorcana/data/legacy_cards.json, tools/build_card_db.py --legacy):
    real stats and generic abilities, so older-season duels.ink replays rebuild without stand-ins. No deck uses them,
    and an id the sim already knows is never replaced."""
    path = os.path.join(os.path.dirname(__file__), "data", "legacy_cards.json")
    if not os.path.exists(path):
        return
    with open(path, encoding="utf-8") as f:
        raw = json.load(f)
    db = raw["cards"]
    by_name = {d.full_name.lower(): cid for cid, d in CARDS.items()}
    for old, full in raw.get("reprints", {}).items():   # old printings of cards Core reprinted
        cid = by_name.get(full.lower())
        if cid is not None and old not in CARDS:
            CARDS[old] = CARDS[cid]
            ALIASES[old] = cid
    for e in db:
        if e["id"] in CARDS:
            continue
        d = _from_db(e)
        CARDS[d.id] = d
        LEGACY.add(d.id)
        for i in e["alt"]:
            if i not in CARDS:
                CARDS[i] = d
                ALIASES[i] = d.id
                LEGACY.add(i)


_load_legacy()


def _flatten_aliases():
    """Point every alias straight at its card: some old printings were registered as aliases of another alias
    (4-114 -> 9-CC1-4 -> 9-126), and canon() takes one step, so such a card lost its parsed abilities."""
    for a in list(ALIASES):
        c, seen = ALIASES[a], {a}
        while c in ALIASES and c not in seen:
            seen.add(c)
            c = ALIASES[c]
        ALIASES[a] = c


_flatten_aliases()


def canon(id):
    return ALIASES.get(id, id)


def card(id) -> CardDef:
    return CARDS[id]

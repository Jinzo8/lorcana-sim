"""Build lorcana/data/core_cards.json from a card catalogue dump.

Source: the Ravensburger catalogue as mirrored in github.com/clegault/lorcana-json
(lorcana-data/lorcanito.json, same shape as the Lorcast API). Core Constructed = Fabled (set 9)
and later; older cards are legal only if reprinted there, which the same name+version covers.

    python tools/build_card_db.py /path/to/lorcanito.json
"""
import json
import re
import sys
from pathlib import Path

CORE_SETS = {"FAB": 9, "WIW": 10, "WSP": 11, "WUN": 12, "013": 13, "014": 14}
# Lorcast marks these Action/Song (the catalogue dump has no song flag), 2026-12-07.
SONGS = {x.lower() for x in """A Pirate's Life|A Whole New World|Above the Crowd|Akood et Emuti|Another Tale to Spin|Be King Undisputed|Be Our Guest|But I'm Much Faster|Can't Hold It Back Anymore|Circle of Life|Colors of the Wind|Della's Moon Lullaby|Dig a Little Deeper|Do You Want to Build A Snowman?|Down In New Orleans|Education or Elimination|Everyone Knows Juanita|Everything Else Is Obsolete|Force of a Great Typhoon|Four Dozen Eggs|Fragile as a Flower|Grab Your Bow|He Hurled His Thunderbolt|Heal What Has Been Hurt|Higitus Figitus|How Far I'll Go|I Find 'Em, I Flatten 'Em|I'm Never Not by Your Side|I2I|If I Didn't Have You|If She Doesn't Scare You|It's Gonna Be Great!|Keep the Ancient Ways|Let It Go|Let's Get Dangerous|Like A Bird In the Sky|Look at This Family|Lost in the Woods|Magnificent, Marvelous|Malicious, Mean, and Scary|Marching Off to Battle|Might Solve a Mystery|Mother Knows Best|Mother Will Protect You|Never Gonna Let You Cry|Never Too Far Apart|Nobody Like U|One Jump Ahead|One Last Hope|Or Rewrite History!|People Gonna Come Here|Poor Unfortunate Souls|Put That Thing Back|Red Moon Ritual|Remember Me|Second Star to the Right|Shed Your Weary Load|Someone Will Lose His Head|Stand Out|Strange Things|Strength of a Raging Fire|Strike A Good Match|Sudden Chill|The Cold Never Bothered Me|The Mob Song|This Growing Pressure|Though I Have to Say Goodbye|To Wither a Flower|Touch the Sky|Trust In Me|Un Poco Loco|Under the Sea|We'll Save Our Village|We've Got a Lot to Do!|What Else Can I Do?|When You Need Help, Just Call|With a Few Good Friends|World's Greatest Criminal Mind|You Can Fly!|You've Got Some Punch|You've Got a Friend in Me""".split("|")}
# Core-legal reprints whose new printing is missing from the dump: (name, version) -> id
EXTRA = {}
OUT = Path(__file__).resolve().parent.parent / "lorcana" / "data" / "core_cards.json"


def clean(t):
    t = (t or "").replace("\r", "").replace("’", "'").replace("‘", "'").replace("–", "-")
    t = t.replace("“", '"').replace("”", '"').replace("…", "...")
    return re.sub(r"[ \t]+", " ", t).strip()


def main(src):
    raw = json.load(open(src, encoding="utf-8"))
    groups = {}
    for c in raw:
        key = (clean(c["name"]), clean(c.get("version") or ""))
        setn = CORE_SETS.get(c["set"]["code"])
        if setn is None:
            if key in EXTRA and key not in groups:
                s, n = EXTRA[key].split("-")
                groups[key] = [(int(s), int(n), c, EXTRA[key])]
            continue
        m = re.match(r"set(\d+)-(?:([a-z]+\d*)-)?(\d+)", c["id"])
        if not m:
            continue
        promo = (m.group(2) or "").upper()
        num = int(m.group(3)) if not promo else 1000 + int(m.group(3))
        if promo:   # promo printings: alias like duels.ink's "9-P3-8"
            groups.setdefault(key, []).append((setn, num, c, f"{setn}-{promo}-{int(m.group(3))}"))
            continue
        groups.setdefault(key, []).append((setn, num, c, f"{setn}-{num}"))
    cards = []
    for (name, version), prints in groups.items():
        prints.sort(key=lambda x: (x[0], x[1]))
        setn, num, c, _ = prints[0]
        ids = list(dict.fromkeys(i for _, _, _, i in prints))
        inks = [i.strip().lower() for i in re.split(r"[/,]", c.get("ink_full") or c["ink"]) if i.strip()]
        text = re.sub(r"(?<=[a-z.])\.\.\.(?=[A-Z]{2})", ".\n...", c.get("text") or "")
        text = re.sub(r" ?\([^()]*\)", "", text.replace("\r", ""))    # reminder text
        abilities = [clean(x) for x in text.split("\n") if clean(x)]
        typ = c["type"].lower()
        cards.append({
            "id": ids[0], "alt": ids[1:], "name": name, "version": version, "type": typ,
            "song": typ == "action" and name.lower() in SONGS,
            "colors": inks, "cost": c["cost"], "inkable": bool(c["inkwell"]),
            "s": c.get("strength") or 0, "w": c.get("willpower") or 0, "l": c.get("lore") or 0,
            "move": c.get("move_cost"), "cls": [x for x in (c.get("classifications") or []) if x != "Song"],
            "rarity": c.get("rarity"), "abilities": abilities,
        })
    cards.sort(key=lambda c: tuple(int(x) for x in c["id"].split("-")))
    OUT.parent.mkdir(parents=True, exist_ok=True)
    with open(OUT, "w", encoding="utf-8") as f:
        f.write('{"source": "Ravensburger catalogue via clegault/lorcana-json (lorcanito.json)", "sets": [9, 10, 11, 12, 13, 14], "cards": [\n')
        f.write(",\n".join(json.dumps(c, ensure_ascii=False) for c in cards))
        f.write("\n]}\n")
    print(len(cards), "cards ->", OUT)


if __name__ == "__main__":
    main(sys.argv[1])

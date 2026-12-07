"""Decklists (card ids from duels.ink)."""
from collections import Counter

from .cards import CARDS

PORFIRY_V1 = (
    ["14-16"] * 4 + ["11-10"] * 4 + ["13-15"] * 4 + ["14-206"] * 4 + ["14-PD1-13"] * 4 + ["14-9"] * 4 +
    ["10-235"] * 4 + ["10-D23-14"] * 4 + ["14-RPH-5"] * 4 + ["14-14"] * 4 + ["13-34"] * 3 + ["10-19"] * 2 +
    ["10-5"] * 4 + ["12-11"] * 3 + ["10-217"] * 2 + ["10-207"] * 4 + ["10-137"] * 2
)

# Porfiry (current, Hayden 2026-12-06)
PORFIRY = (
    ["10-5"] * 4 + ["14-9"] * 4 + ["10-7"] * 4 + ["12-140"] * 2 + ["9-21"] * 3 + ["14-PD1-13"] * 4 +
    ["14-RPH-5"] * 4 + ["10-217"] * 2 + ["12-11"] * 1 + ["10-12"] * 2 + ["10-137"] * 2 + ["10-207"] * 3 +
    ["14-16"] * 3 + ["10-D23-14"] * 4 + ["14-206"] * 4 + ["14-14"] * 4 + ["11-10"] * 3 + ["13-15"] * 3 +
    ["10-235"] * 4
)

# Worlds 2026 (Fanfinity, Dec 4) #6 PandemoniumHeart, Amber/Steel
AMBER_STEEL_WORLDS = (
    ["11-2"] * 4 + ["14-23"] * 4 + ["13-180"] * 4 + ["11-1"] * 4 + ["11-13"] * 4 + ["11-195"] * 3 +
    ["13-18"] * 4 + ["11-3"] * 4 + ["14-182"] * 4 + ["14-15"] * 1 + ["11-20"] * 4 + ["11-11"] * 2 +
    ["12-22"] * 4 + ["10-DIS-6"] * 2 + ["12-26"] * 4 + ["13-31"] * 4 + ["9-P3-8"] * 4
)

# duels.ink bot deck "Lilo & Stitch Songs" (Amber/Steel): 52.6% over 117,632 games, Core Set 13 BO1
LILO_STITCH_SONGS = (
    ["11-2"] + ["13-180"] * 4 + ["11-25"] * 4 + ["11-13"] * 2 + ["11-195"] + ["13-10"] + ["10-19"] * 2 +
    ["4-25"] * 4 + ["11-29"] * 4 + ["9-174"] + ["13-16"] * 4 + ["11-18"] + ["2-201"] * 4 + ["2-31"] * 3 +
    ["11-191"] * 4 + ["10-17"] * 4 + ["11-11"] + ["10-197"] * 4 + ["13-15"] + ["13-31"] * 4 + ["11-7"] * 4 +
    ["10-173"] + ["4-28"]
)

# Worlds 2026 (Fanfinity, Dec 4) #1 Jacob Frank, Emerald/Amber "Circle of Life" (6-0)
CIRCLE_OF_LIFE_WORLDS = (
    ["13-85"] * 1 + ["11-25"] * 4 + ["4-25"] * 4 + ["12-79"] * 1 + ["14-89"] * 1 + ["9-75"] * 4 +
    ["13-16"] * 4 + ["13-81"] * 4 + ["10-17"] * 2 + ["11-77"] * 3 + ["14-88"] * 2 + ["9-77"] * 3 +
    ["12-82"] * 4 + ["9-73"] * 4 + ["11-94"] * 4 + ["11-29"] * 4 + ["10-97"] * 4 + ["13-101"] * 3 +
    ["9-26"] * 4
)

# Worlds 2026 (Fanfinity, Dec 4) #4 ShanersEdict, Amber/Sapphire detectives (2-2)
DETECTIVES_WORLDS = (
    ["10-5"] * 2 + ["14-9"] * 4 + ["9-21"] * 4 + ["11-145"] * 2 + ["14-PD1-13"] * 4 + ["10-19"] * 2 +
    ["14-RPH-5"] * 4 + ["10-137"] * 2 + ["14-148"] * 4 + ["11-158"] * 2 + ["12-22"] * 1 + ["14-16"] * 4 +
    ["14-206"] * 4 + ["10-D23-14"] * 4 + ["12-26"] * 2 + ["14-14"] * 4 + ["11-10"] * 3 + ["13-15"] * 3 +
    ["10-235"] * 3 + ["13-34"] * 2
)

DECKS = {"porfiry": PORFIRY, "porfiry-v1": PORFIRY_V1, "amber-steel-worlds": AMBER_STEEL_WORLDS,
         "lilo-stitch-songs": LILO_STITCH_SONGS,
         "circle-of-life-worlds": CIRCLE_OF_LIFE_WORLDS,
         "detectives-worlds": DETECTIVES_WORLDS}


def validate(deck):
    assert len(deck) >= 60, len(deck)
    colors = set()
    for cid in deck:
        colors.update(CARDS[cid].colors)
    assert len(colors) <= 2, colors
    for cid, n in Counter(deck).items():
        assert n <= 4, (cid, n)
    return True


def describe(deck):
    return "\n".join(f"{n}x {CARDS[cid].full_name}" for cid, n in Counter(deck).items())

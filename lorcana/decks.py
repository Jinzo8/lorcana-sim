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

# Worlds 2026 (Fanfinity, Dec 4) #3 IHT_Alessandro Danesi, Amber/Emerald "Princess Aggro"
# (same 60 as #7 Carretta; #2 Moluk finalist played a close variant)
PRINCESS_AGGRO_WORLDS = (
    ["9-6"] * 4 + ["10-74"] * 3 + ["14-23"] * 4 + ["9-21"] * 4 + ["11-1"] * 3 + ["13-85"] * 2 +
    ["11-13"] * 4 + ["13-18"] * 4 + ["13-12"] * 4 + ["9-90"] * 4 + ["11-20"] * 4 + ["12-22"] * 4 +
    ["12-86"] * 4 + ["10-23"] * 3 + ["12-26"] * 4 + ["11-22"] * 2 + ["14-18"] * 3
)

# Worlds 2026 (Fanfinity, Dec 4) #6 Saddler_hs, Emerald/Ruby Leviathan tempo (same 60 as #14 TT_Cav0)
EMERALD_RUBY_WORLDS = (
    ["12-123"] * 1 + ["12-87"] * 2 + ["14-89"] * 3 + ["12-113"] * 3 + ["13-81"] * 4 + ["11-79"] * 1 +
    ["11-122"] * 4 + ["9-73"] * 3 + ["12-125"] * 4 + ["9-96"] * 4 + ["12-129"] * 4 + ["14-96"] * 4 +
    ["13-102"] * 2 + ["11-94"] * 4 + ["10-97"] * 4 + ["12-96"] * 1 + ["12-95"] * 2 + ["14-132"] * 2 +
    ["11-100"] * 4 + ["14-133"] * 4
)

# DLC London Main Event 1 (Nov 13, 2026, 1,633 players) #4 TT_Cav0, Emerald/Amethyst Retro Evolution Device
# (IHT_Pivox won Ink Hearts Constructed Saga V.2, Nov 28, with nearly the same 60)
EMERALD_AMETHYST_RED = (
    ["12-62"] * 4 + ["13-85"] * 4 + ["10-45"] * 2 + ["12-79"] * 1 + ["13-81"] * 4 + ["13-59"] * 4 +
    ["10-56"] * 4 + ["12-60"] * 3 + ["11-44"] * 2 + ["12-91"] * 1 + ["12-82"] * 4 + ["9-73"] * 4 +
    ["13-102"] * 3 + ["10-97"] * 4 + ["14-95"] * 3 + ["14-60"] * 3 + ["14-65"] * 2 + ["10-66"] * 4 +
    ["11-100"] * 4
)

# Portugal Open - Final Stage (Dec 5, 2026) #3 [KTT] Octavio Almeida, Emerald/Ruby Leviathan (lorcanahunter.com, the
# latest top-cut list of the "Emerald / Ruby - Set 14" archetype on 2026-12-08). Closer to the archetype's core
# than the Worlds list above: 4 Lyle, 4 Max Goof, 4 Rivera Family Photo, 3 To Wither a Flower, no Hercules / Roller
# Bob / Stegmutt / Sabotage / Piercing Attack. Kept out of DECKS so the standard 8-deck benchmarks don't change.
EMERALD_RUBY_PORTUGAL = (
    ["12-87"] * 4 + ["14-89"] * 4 + ["13-81"] * 4 + ["11-122"] * 4 + ["9-73"] * 3 + ["12-125"] * 4 +
    ["14-96"] * 3 + ["11-94"] * 4 + ["10-97"] * 4 + ["12-95"] * 3 + ["13-101"] * 3 + ["9-96"] * 4 +
    ["12-129"] * 4 + ["14-132"] * 4 + ["11-100"] * 4 + ["14-133"] * 4
)

EXTRA_DECKS = {"emerald-ruby-portugal": EMERALD_RUBY_PORTUGAL}

DECKS = {"porfiry": PORFIRY, "porfiry-v1": PORFIRY_V1, "amber-steel-worlds": AMBER_STEEL_WORLDS,
         "circle-of-life-worlds": CIRCLE_OF_LIFE_WORLDS,
         "detectives-worlds": DETECTIVES_WORLDS,
         "princess-aggro-worlds": PRINCESS_AGGRO_WORLDS,
         "emerald-ruby-worlds": EMERALD_RUBY_WORLDS,
         "emerald-amethyst-red": EMERALD_AMETHYST_RED}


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

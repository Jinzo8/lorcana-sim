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

# Worlds 2026 (Fanfinity, Dec 4) #6 Saddler_hs, Emerald/Ruby Leviathan tempo (same 60 as #14 TT_Cav0),
# with 2 Piercing Attack + 1 Sabotage swapped for 3 To Wither a Flower (Hayden, 2026-12-09): the SKY (Worlds 3-2)
# and Portugal Open top-3 lists both run 3, and it finishes characters Malicious, Mean, and Scary only damages.
EMERALD_RUBY_WORLDS = (
    ["12-123"] * 1 + ["12-87"] * 2 + ["14-89"] * 3 + ["12-113"] * 3 + ["13-81"] * 4 + ["11-79"] * 1 +
    ["11-122"] * 4 + ["9-73"] * 3 + ["12-125"] * 4 + ["9-96"] * 4 + ["12-129"] * 4 + ["14-96"] * 4 +
    ["13-101"] * 3 + ["11-94"] * 4 + ["10-97"] * 4 + ["12-95"] * 2 + ["14-132"] * 2 +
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

# Worlds 2026 (Fanfinity, Dec 4) #3 SKY, Emerald/Ruby Leviathan (Core 3-2, the best Emerald/Ruby record there;
# decks/worlds-2026-core.md). Faster than the Saddler list: 4 White Rabbit, 2 Dangerous Plan, 4 Strange Things,
# no Lyle / Roller Bob / Rivera Family Photo. White Rabbit 1.73x and Dangerous Plan 1.60x top-cut ratio in the
# archetype (lorcanahunter.com, 30 days to 2026-12-09). Kept out of DECKS until it is tested.
EMERALD_RUBY_SKY = (
    ["11-89"] * 4 + ["14-89"] * 4 + ["13-81"] * 4 + ["12-124"] * 1 + ["11-122"] * 4 + ["9-73"] * 3 +
    ["12-125"] * 4 + ["12-133"] * 2 + ["9-96"] * 4 + ["12-129"] * 4 + ["14-96"] * 4 + ["11-94"] * 4 +
    ["10-97"] * 4 + ["12-95"] * 4 + ["13-101"] * 3 + ["11-100"] * 4 + ["14-133"] * 2 + ["14-135"] * 1
)
# Once Upon a CCQ at Last Stand (Yakima WA, Nov 21, 2026, 133 players, Core) WINNER J-Learned, Amethyst/Steel
# (10-2 Swiss, beat AJarete 2-1 in the final; lorcanahunter.com/tournament/19009, player 208320). Demona/Hades
# Gargoyles shell with Jafar, Benja, Toulouse, Shere Khan and Strength of a Raging Fire. Kept out of DECKS.
AMETHYST_STEEL_CCQ = (
    ["12-62"] * 4 + ["9-36"] * 4 + ["9-181"] * 4 + ["14-40"] * 4 + ["14-182"] * 3 + ["9-180"] * 3 +
    ["10-60"] * 3 + ["14-56"] * 2 + ["14-47"] * 3 + ["11-191"] * 1 + ["9-45"] * 3 + ["14-195"] * 3 +
    ["11-60"] * 2 + ["10-56"] * 3 + ["12-60"] * 3 + ["12-49"] * 2 + ["10-55"] * 4 + ["9-201"] * 4 +
    ["10-62"] * 2 + ["10-66"] * 3
)

# CCQ Glasgow 2026 (RNG Games, Dec 5, 2026, 74 players, Core) #2 JV4, Amethyst/Ruby (9-1-1 Swiss, top seed out of
# the 16-player cut, lost the final 1-2 to Luke Smythe's Amber/Amethyst; lorcanahunter.com/tournament/19348,
# player 212735). Kept out of DECKS.
AMETHYST_RUBY_GLASGOW = (
    ["12-62"] * 4 + ["12-117"] * 4 + ["11-111"] * 4 + ["14-40"] * 4 + ["10-60"] * 4 + ["14-47"] * 4 +
    ["9-45"] * 4 + ["11-38"] * 3 + ["14-127"] * 4 + ["12-124"] * 2 + ["10-56"] * 4 + ["12-60"] * 2 +
    ["14-125"] * 2 + ["10-55"] * 4 + ["9-126"] * 2 + ["9-133"] * 3 + ["9-134"] * 2 + ["14-68"] * 4
)

# CCQ México 2026 (Reino de Magos, Nov 29, 2026, 226 players, Core) 5th Micle, Emerald/Steel "S/E Evasive"
# (8-1-2; inkdecks.com/lorcana-metagame/deck-zl420-534002). Cheap evasive/Bodyguard characters, Elinor and Ursula -
# Deceiver for hand attack, Strength of a Raging Fire as the removal. Keane Minahan's CCQ Glasgow top 8 list (6-3,
# Dec 5) is the same shell with Darkwing Duck, Francine and The Queen. Kept out of DECKS.
EMERALD_STEEL_MEXICO = (
    ["9-78"] * 3 + ["9-84"] * 4 + ["11-87"] * 4 + ["13-85"] * 2 + ["14-171"] * 2 + ["14-182"] * 2 +
    ["9-90"] * 4 + ["11-89"] * 4 + ["11-187"] * 3 + ["9-75"] * 3 + ["13-97"] * 3 + ["11-86"] * 4 +
    ["14-178"] * 3 + ["11-191"] * 2 + ["12-86"] * 4 + ["12-80"] * 4 + ["10-190"] * 3 + ["9-178"] * 2 +
    ["9-201"] * 4
)

# CCQ Glasgow 2026 (RNG Games, Dec 5, 2026, 74 players, Core) WINNER Luke Smythe, Amber/Amethyst "YP Midrange"
# (9-0-2, beat JV4's amethyst-ruby-glasgow 2-1 in the final; inkdecks.com/lorcana-metagame/deck-yp-midrange-535390).
# Amber/Amethyst Midrange was 4.9% of the Core meta with 31 top 8s on inkdecks.com (2026-12-09) and no list here
# covered it. RHS_MrSalas took 2nd at CCQ México (226 players) with the same archetype. Kept out of DECKS.
AMBER_AMETHYST_GLASGOW = (
    ["12-62"] * 4 + ["9-36"] * 4 + ["11-13"] * 4 + ["12-11"] * 4 + ["10-19"] * 2 + ["10-60"] * 4 +
    ["14-56"] * 3 + ["10-40"] * 2 + ["14-53"] * 2 + ["11-38"] * 4 + ["11-37"] * 2 + ["13-15"] * 2 +
    ["10-56"] * 4 + ["12-60"] * 1 + ["10-55"] * 4 + ["14-18"] * 3 + ["13-34"] * 4 + ["10-207"] * 3 +
    ["14-68"] * 4
)

# Amber/Steel as Hayden's opponents play it (2026-12-11): the 15 cards seen most often in 377 games against
# Amber/Steel in his own replays (results/amber-steel/README.md), 4 copies each. Not a recorded tournament list, so
# it stays out of PROVEN_DECKS and EXTRA_DECKS (the matchup guesser reads those); the sims play it by name.
AMBER_STEEL_ANGEL = (
    ["11-25"] * 4 + ["11-29"] * 4 + ["10-197"] * 4 + ["2-201"] * 4 + ["11-191"] * 4 + ["13-180"] * 4 +
    ["11-7"] * 4 + ["11-13"] * 4 + ["13-31"] * 4 + ["10-17"] * 4 + ["10-19"] * 4 + ["4-25"] * 4 +
    ["13-16"] * 4 + ["2-31"] * 4 + ["11-20"] * 4
)

EXTRA_DECKS = {"emerald-ruby-portugal": EMERALD_RUBY_PORTUGAL, "emerald-ruby-sky": EMERALD_RUBY_SKY,
               "amethyst-steel-ccq": AMETHYST_STEEL_CCQ, "amethyst-ruby-glasgow": AMETHYST_RUBY_GLASGOW,
               "emerald-steel-mexico": EMERALD_STEEL_MEXICO,
               "amber-amethyst-glasgow": AMBER_AMETHYST_GLASGOW}

# Rules-review decks (2026-12-09): 4 copies each of 15 cards seen in S14 human games that no deck above plays.
# Not tuned to win; they exist so tools/review_games.py --set review exercises those cards. Kept out of DECKS.
def _x4(*ids):
    return [i for i in ids for _ in range(4)]


REVIEW_DECKS = {
    "gargoyles-am-st": _x4("14-38", "14-56", "10-40", "10-55", "14-53", "10-183", "10-190", "10-173", "11-187",
                           "14-187", "11-197", "11-174", "11-176", "14-180", "11-191"),
    "amethyst-ruby": _x4("14-40", "10-43", "14-68", "10-60", "14-35", "9-46", "9-45", "11-37", "13-60", "14-59",
                         "14-55", "13-39", "9-111", "14-127", "9-108"),
    "ruby-sapphire": _x4("14-109", "14-119", "14-135", "14-106", "12-133", "10-131", "14-130", "13-135", "14-122",
                         "9-118", "9-126", "9-109", "9-110", "9-132", "14-163"),
    "sapphire-amber": _x4("11-159", "13-168", "10-163", "12-170", "9-141", "10-147", "13-156", "14-157", "14-155",
                          "14-21", "10-28", "12-10", "14-31", "11-32", "12-20"),
    "amber-emerald": _x4("13-13", "14-19", "2-31", "11-24", "9-11", "9-28", "11-7", "14-29", "11-18", "10-81",
                         "9-78", "11-89", "9-95", "11-86", "13-97"),
    "ruby-steel": _x4("11-111", "11-118", "11-134", "12-112", "12-117", "14-115", "9-134", "11-123", "12-194",
                      "12-203", "13-176", "13-183", "9-P3-8", "11-197", "14-187"),
    "emerald-misc": _x4("14-75", "11-93", "12-90", "13-99", "10-81", "9-78", "11-89", "9-95", "11-86", "13-97",
                        "9-84", "13-87", "14-70", "11-87", "10-163"),
}

# Decks built from human game data for studies, playable by name only (not in any pool or the matchup guesser).
STUDY_DECKS = {"amber-steel-angel": AMBER_STEEL_ANGEL}

DECKS = {"porfiry": PORFIRY, "porfiry-v1": PORFIRY_V1, "amber-steel-worlds": AMBER_STEEL_WORLDS,
         "circle-of-life-worlds": CIRCLE_OF_LIFE_WORLDS,
         "detectives-worlds": DETECTIVES_WORLDS,
         "princess-aggro-worlds": PRINCESS_AGGRO_WORLDS,
         "emerald-ruby-worlds": EMERALD_RUBY_WORLDS,
         "emerald-amethyst-red": EMERALD_AMETHYST_RED}


# Proven decks: unmodified tournament lists with a recorded finish (event and source in the comments above and in
# decks/*.md). The default pool for the random-deck league (tools/random_league.py, rust league), the Rust
# search_league and sim100.py since 2026-12-10. Not in it: porfiry / porfiry-v1 (Hayden's own lists) and
# emerald-ruby-worlds (a Worlds list with a 3-card swap). Out since 2026-12-10 (Hayden): emerald-ruby-portugal and
# emerald-ruby-sky, until the bots pilot Emerald/Ruby well enough (they win about 20% with it); both stay in
# EXTRA_DECKS, so `--decks proven,emerald-ruby-portugal,emerald-ruby-sky` style lists still work by name.
# Keep rust/src/cards.rs PROVEN_DECKS in the same order. A tuple, so rust/tools/gen_cards.py does not export it as a deck.
PROVEN_DECKS = ("amber-steel-worlds", "circle-of-life-worlds", "detectives-worlds", "princess-aggro-worlds",
                "emerald-amethyst-red", "amethyst-steel-ccq",
                "amethyst-ruby-glasgow", "emerald-steel-mexico", "amber-amethyst-glasgow")


def deck_pool(spec=""):
    """Deck names for a sim's pool: "" or "proven" = PROVEN_DECKS, "classic" = the old default (list(DECKS)),
    otherwise a comma-separated list of deck names."""
    if spec in ("", "proven"):
        return list(PROVEN_DECKS)
    if spec == "classic":
        return list(DECKS)
    return [x for x in spec.split(",") if x]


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

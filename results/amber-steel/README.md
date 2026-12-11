# Amber/Steel in Hayden's own replays (2026-12-11)

All 5,994 of Hayden's replays imported with `tools/human_games.py --replays`; a seat is "Amber/Steel" when the
two colours seen most on its cards are Amber and Steel (at least 6 cards seen). Scripts: `scan.py` (builds
/tmp/as/games.json from the import), `a1.py` (win rates, cards), `a2.py` (wins vs losses), `a3.py` (per card).

## Results

377 games against Amber/Steel: **48% won**, against 54% versus everything else (5,608 games).

| POV deck | games | win |
| --- | --- | --- |
| Amber/Emerald | 141 | 52% |
| Amber/Steel (mirror) | 52 | 37% |
| Amethyst/Emerald | 32 | 41% |
| Amber/Amethyst | 30 | 50% |
| Amber/Ruby | 27 | 48% |
| Emerald/Steel | 24 | 25% |
| Amethyst/Ruby | 17 | 82% |
| Amethyst/Steel | 17 | 53% |

- It wins fast: games over by turn 10 are won 27%, turns 11-14 38%, 15-18 50%, past 18 65%.
- On the play 51%, on the draw 45%.
- Wins vs losses, per game: challenge kills 2.9 vs 1.7, cards played 13.2 vs 9.3, abilities 1.4 vs 0.5. The
  opponent's lore by turn 4 is 0.25 in wins vs 0.37 in losses.

What the opponents play (share of games the card was seen): Angel - Siren Singer 68%, Akood et Emuti 63%, He
Hurled His Thunderbolt 55%, Strength of a Raging Fire 55%, Angel - Experiment 624 52%, Stitch - Protector of Frogs
48% (67% in the newest 120 games), Stitch - Carefree Snowboarder 47%, Grandmother Willow 44%, Lilo & Stitch -
Fun-Loving Friends 44% (59% newest), Ariel - Ethereal Voice 41%, Mowgli 41%, Ursula - Vanessa 40%, Meilin Lee 37%.

Win rate when the card was challenged off the board vs when it survived (winning games have more kills anyway, so
these are pointers, not causes):

| Amber/Steel card | killed | survived |
| --- | --- | --- |
| Angel - Experiment 624 | 74% (27) | 41% (82) |
| Lilo & Stitch - Fun-Loving Friends | 66% (38) | 40% (75) |
| Ursula - Vanessa | 68% (34) | 49% (59) |
| Meilin Lee - Losing Control | 60% (30) | 41% (54) |
| Angel - Siren Singer | 56% (73) | 44% (104) |
| Stitch - Protector of Frogs | 55% (29) | 46% (118) |

## The sim's Amber/Steel is a different deck

`amber-steel-worlds` is the Lilo/Toulouse/Mickey list. The list Hayden meets is the Angel/Akood/Thunderbolt one,
now in `lorcana/decks.py` as `amber-steel-angel` (the 15 most-seen cards, 4 each; not a recorded list, so not in
PROVEN_DECKS).

MOOO vs MOOO, 160 games per pairing (`sim-mooo.jsonl`), win rate of the deck against each Amber/Steel list:

| deck | vs amber-steel-angel | vs amber-steel-worlds |
| --- | --- | --- |
| amber-amethyst-glasgow | 74% | 58% |
| amber-steel-worlds | 70% | 49% |
| amethyst-ruby-glasgow | 68% | 38% |
| princess-aggro-worlds | 69% | 44% |
| porfiry | 68% | 56% |
| detectives-worlds | 64% | 42% |
| emerald-steel-mexico | 61% | 41% |
| amethyst-steel-ccq | 54% | 40% |
| circle-of-life-worlds | 45% | 23% |
| emerald-amethyst-red | 32% | 23% |

The bots pilot the Angel list far worse than people do (people hold Hayden to 48%; MOOO loses 60-75% with it), so
the sim can't yet be used to test answers to it. That is the next gap.

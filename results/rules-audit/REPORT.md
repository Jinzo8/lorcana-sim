# Rules audit of the sim logs (2026-12-10)

Checked: results/no-search-as-vs-ra (1,200 games, full replay), results/kriston-vs-matt (400 games, turns 1-13 replayed),
results/fundamentals/as-vs-princess-logs (log scan). Tool: `tools/rules_audit.py` replays each game with the same
seeds and bots and checks every action: inking (once, inkable, from hand), ink paid vs cost, drying, quest/challenge
readiness, Reckless, Evasive, Bodyguard, challenge damage (strength + Challenger - Resist), singer cost, Shift
(name, keeps damage and dry state), ready and draw steps, zones (60 cards each, no card twice), lethal damage left in play.

## Engine: clean
- All 1,200 no-search games replay move-for-move to the saved logs (same winner, turns, every line).
- 0 violations of any check above in 1,600 games. (Only hit: Finnick's optional "pay 2" shows as overpaying, a checker false positive.)

## Bug 1 (confirmed, affects every study with Amethyst/Steel): Shere Khan - Khan Industries CEO, CORNER THE MARKET
Text: "Once during your turn, whenever one of your **other** characters banishes another character in a challenge, get 1 ink drop."
The text parser (lorcana/textparse.py) drops both qualifiers:
- `Once during your turn, ...` sets once=True but no my_turn condition, so it fires on the opponent's turn when one of
  your characters banishes the attacker while defending.
- the `your_banishes` trigger pattern matches "(?:other )?" without recording it, so Shere Khan banishing a character himself triggers it.

| Logs | games | illegal drops | games with one | legal drops |
|---|---|---|---|---|
| no-search kl-as | 600 | 261 | 171 | 622 |
| no-search kl-ra | 600 | 264 | 186 | 641 |
| KRISTON vs MATT, KRISTON Am/St | 200 | 118 | 63 | 295 |
| KRISTON vs MATT, MATT Am/St | 200 | 150 | 74 | 189 |
| Study 1 ZACH vs ZACH | 200 | 152 | 73 | 239 |

About 30% of all Shere Khan drops are illegal; Am/St gets an extra ink in roughly 1 game in 3. Rust uses the same
parsed data (rust/data), so the 10k Rust rows carry it too. Examples (seed 120900005 / 120900006, kl-as-logs):
```
T10 P0: Shere Khan - Khan Industries CEO challenges Luisa Madrigal - Pushing Through: deals 4, takes 0
T10 P0: Luisa Madrigal - Pushing Through is banished
T10 P0:   Shere Khan - Khan Industries CEO: CORNER THE MARKET        <- Shere Khan himself
T12 P1: Liquidator - Iced Over challenges Benja - Guardian of the Dragon Gem: deals 4, takes 2
T12 P1: Liquidator - Iced Over is banished
T12 P1:   Shere Khan - Khan Industries CEO: CORNER THE MARKET        <- opponent's turn
```
Same parser gap ("other" dropped) also hits Pluto - Steel Champion (10-191) and Gustav the Giant (3-173), not in these decks.

## Lead: KRISTON's early missed inks on Princess (0.83 vs MATT 0.26) is mostly the deck
Turns 1-6 without inking, 200 games each (k-pr: KRISTON Princess vs MATT Am/St; k-as: the reverse):

| | no inkable card in hand | skipped with inkable in hand |
|---|---|---|
| KRISTON on Princess | 0.57/game | 0.27/game |
| MATT on Princess | 0.65/game | 0.15/game |
| KRISTON on Am/St | 0.30/game | 0.20/game |
| MATT on Am/St | 0.16/game | 0.10/game |

Princess has 16 uninkables (Pluto, Grandmother Willow, Mike Wazowski, Elinor), so about 70% of the gap is forced.
The rest is KRISTON's ink search choosing "no ink" (allowed from 4 ink, ai.py NOINK_FROM), every case at 4-5 ink
with 1-3 cards left. Some of those look wrong: holding Lionheart (cost 6) at 5 ink and not inking.

## Minor
- Log noise: "Wasabi: TWIN BLADES" / "Mulan: TRIPLE SHOT" lines print on the opponent's turn because generic.run logs
  before the effect's own my-turn check; nothing happens.
- Demona - Imperious Spellcaster's discard ability is limited to once a turn (search cap in generic.activated_actions); the card has no limit.
- Mickey Mouse - Best in Town's HOT DOG adds drops directly, skipping get_drop (Baymax replacement and "got a drop" tracking).
- Dale - Ready for His Shot adds Challenger to willpower damage (abilities.challenge_damage); no Challenger in the Princess deck.

## Fix and rerun (2026-12-10)
Fixed in lorcana/textparse.py ("Once during your turn, whenever" now also requires your turn; "one of your other
characters challenges / banishes" records "other") and the "other" check in generic._cls_ok and rust/src/generic.rs
cls_ok. rust/data/abilities.json regenerated: 9 cards change (Shere Khan 14-195, Pluto - Steel Champion 10-191,
Gustav 3-173, and six "Once during your turn" cards whose triggers already only happen on your turn).
Parity: identical on 200 Am/St vs Ru/Am, 100 Am/St vs Princess and 100 games of decks built from the 9 changed cards.
Tests: tests/test_log_audit_fixes.py.

No-search rows rerun on Rust, same seeds, 10,000 games each (A win %, ±1.0):

| Row (A vs B) | before | after | change | games whose winner changed |
|---|---|---|---|---|
| KRISTON-LITE (Am/St) vs CODY (Ru/Am) | 52.0 | 51.0 | -1.0 | 305 |
| MOOO (Am/St) vs CODY (Ru/Am) | 51.7 | 50.9 | -0.9 | 305 |
| KRISTON-LITE (Ru/Am) vs CODY (Am/St) | 58.8 | 59.7 | +0.9 | 274 |
| MOOO (Ru/Am) vs CODY (Am/St) | 59.8 | 60.5 | +0.7 | 297 |
| CODY (Am/St) vs CODY (Ru/Am) | 43.7 | 42.8 | -0.9 | 334 |

Amethyst/Steel loses about 0.9 points across the board. KRISTON-LITE vs MOOO comparisons are unchanged
(both moved the same way). Rows in results/rules-audit/rerun/. Older studies (Study 1, KRISTON vs MATT) ran on
Python with the bug; their Am/St numbers are about a point high.

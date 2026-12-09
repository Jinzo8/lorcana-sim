# Lorcana fundamentals: principles from the sim

Principles, not rules: each one should carry across decks and situations. The games are evidence for them, and
each study below says what it showed and how sure we can be.

## Study 1 (2026-12-09): Amethyst/Steel vs Princess Aggro, ZACH vs ZACH

`amethyst-steel-ccq` vs `princess-aggro-worlds`, both played by ZACH, 200 games, play order alternating.

```
python batch.py --deck-a amethyst-steel-ccq --deck-b princess-aggro-worlds --ai-a zach --ai-b zach --games 200 \
    --seed 1209 --out results/fundamentals/as-vs-princess-zach-200.jsonl --logs results/fundamentals/as-vs-princess-logs
python tools/fundamentals_report.py results/fundamentals/as-vs-princess-logs results/fundamentals/as-vs-princess-zach-200.jsonl
```

Result: Amethyst/Steel 48.0% ± 6.9 (96-104). Going first 67%, going second 29%. Full report:
`results/fundamentals/as-vs-princess-report.txt`.

Caveats: bot vs bot, not humans. Most numbers below are correlations (who was winning tends to do X), so they
point at a principle rather than prove one. A split of a few dozen games is good to about ±15 points.

### 1. Initiative: being a turn ahead decides who sets the terms

Amethyst/Steel won 67% going first and 29% going second, a 38-point swing from play order alone. The player
ahead on board chooses which exchanges happen; the player behind has to answer whatever is in front of them and
never gets a free turn to develop or score.

*Principle:* tempo is a resource like cards and ink. Losing a turn of development costs more than any single card.

### 2. The lore race is about rate, not totals

Lore after each player's own turn (average):

| Own turn | Am/St (Am/St won) | Princess (Am/St won) | Am/St (Am/St lost) | Princess (Am/St lost) |
| --- | --- | --- | --- | --- |
| 3 | 0.1 | 2.2 | 0.0 | 2.8 |
| 6 | 2.0 | 5.8 | 0.8 | 11.8 |
| 8 | 7.2 | 7.6 | 3.2 | 15.4 |
| 10 | 14.9 | 9.6 | 5.3 | 16.1 |

Amethyst/Steel scores almost nothing before its 6th turn in wins and losses alike. What separates the two columns
is Princess's rate between turns 3 and 6: about 3 lore a turn in Am/St's losses, about 1.2 in its wins.

*Principle:* think in clocks, "turns until 20 at the current rate", not in lore totals. Being behind on lore is
fine while you are slowing their clock faster than they slow yours.

### 3. Value a character by what it will do while it lives, not by what it cost

Mickey Mouse - Best in Town costs 1 and quests for 2. It made more lore than any other card in the matchup (649,
nearly double the next). Am/St won 58% when it gave up no lore to Mickey, 50% at 2-4 lore, 33% at 6 or more.

*Principle:* a threat's size is lore per turn × turns it stays alive. Cheap, high-lore characters are often the
most dangerous thing on the board, and removing them early is worth more than removing a bigger, slower body.

### 4. A good challenge removes their clock and keeps yours

74% of Am/St's challenges banished the defender while the attacker survived; only 3% lost the attacker for
nothing. Each clean kill takes away a card *and* a turn of lore while Am/St keeps its body for the next turn.

*Principle:* every challenge is an exchange of resources. Ask what each side loses: cards, lore per turn, and
tempo. The best exchanges cost you less than they cost them on all three.

### 5. You earn the right to quest

Am/St won 79% when it first quested on its 3rd-4th turn, 44% when it waited until turn 5 or later. This is mostly
cause the other way round: it can quest early when the board is already under control. Questing exerts a
character, and exerted characters can be challenged, so a quest spends safety for lore.

*Principle:* quest when the board is safe enough that the character survives or the lore is worth losing it.
Early lore is a sign you are winning more than a way to win.

### 6. A defending deck needs a turn where it flips to scoring

In Am/St's wins its lore passes Princess's around turn 8. Games where Am/St never cast Demona - Scourge of the
Wyvern Clan (exert all opposing characters, quest for 2) it won 35%; games where it did, 61-66%.

*Principle:* when you are defending, plan the turn you switch to attacking. You need a play that creates a window
the opponent can't answer, such as exerting their board or wiping it, then lore in that window.

## STARSCREEN (2026-12-09): ZACH plus the six principles

`starscreen` in `lorcana/bots.py`: ZACH's search and human prior unchanged, plus general evaluation terms (all
off for every other bot): `p_bodies` (1, 4), `p_clock` (2), `p_threat` (3), lower `threat_ahead/behind` (5) and
`p_flip` (6). See the comments there for how each maps to a principle.

Same 200 seeds as the study 1 baseline, STARSCREEN on Amethyst/Steel vs ZACH on Princess Aggro:
46.0% vs ZACH's 48.0%, a paired difference of -2.0 ± 6.2 points, so no measurable change. Only 40 of 200 games
changed result (18 gained, 22 lost), and play habits barely moved (challenges 1,920 vs 1,853, quest share 0.48 vs
0.50). ZACH's search looks at only 2 candidate moves and lets the human move model decide anything the search
sees no clear edge in, so new terms in the position score rarely change the move. Files:
`results/fundamentals/starscreen-vs-*`.

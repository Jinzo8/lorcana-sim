# Why Emerald/Ruby (Action Retro) loses in the sim (2026-12-10)

## The deck wins 3-17% with every bot
60 games per matchup, emerald-ruby-worlds vs MOOO on each opponent deck (seats and first player balanced):

| ER bot | win % | lore a game |
|---|---|---|
| mooo | 8 | 3.6 |
| cody | 6 | 2.9 |
| matt | 4 | 3.5 |
| mimic (pure human model) | 3 | 2.1 |
| mooo-er (Leviathan plan, below) | 10 | 4.0 |

The Portugal and SKY lists do no better (0-17% per matchup).

## Pure human-model bots vs real duels.ink archetype win rates
MIMIC (samples moves straight from the v5 human model) on both sides, 80 games per pairing, vs `lorcana/data/duels_matchups.json`:

| Matchup | sim | real |
|---|---|---|
| Rockstar Aggro vs Action Retro | 99% | 60% |
| Princess Aggro vs Action Retro | 99% | 56% |
| Circle of Life vs Action Retro | 85% | 47% |
| Action Retro vs Detectives | 5% | 35% |
| Rockstar Aggro vs Circle of Life | 85% | 53% |
| Circle of Life vs Princess Aggro | 19% | 51% |
| Rockstar Aggro vs Detectives | 81% | 59% |

The bots copy human moves one at a time, but they don't follow a deck's long plan, so aggro decks are far too strong and
combo/control decks far too weak. Action Retro shows it worst. Spot checks: Olaf's lore loss and Max Goof's +3 work.
In 30 traced games the ER bot quested 19 times, never hard-cast The Leviathan, and fired Retro Evolution Device 5 times.

## Leviathan plan (`<bot>-er`, rust/src/bot/human.rs `er_logit`)
Nudges: Retro Evolution Device on an 8+ cost body with The Leviathan in hand (after a card already went to the discard
this turn), an action first to switch the wipe on, Olaf when the Device is available, Prince Phillip into damaged
boards, plus the Malicious -> To Wither a Flower combo and keeping the Device and Olaf out of the ink. On its own it
gives +2 points (8% -> 10%).

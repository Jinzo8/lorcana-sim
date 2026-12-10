# Amber-steel audit (seed 90000 random-deck league replayed with checks)

```
python tools/league_audit.py --assign cody=detectives-worlds,mooo=emerald-ruby-worlds,matt=circle-of-life-worlds,zach=amber-steel-worlds \
    --games 504 --seed 90000 --out results/bots/audit-amber-steel-90000
```
(logs/ not committed; rerun to regenerate.) Main c427576. The replay reproduces the league exactly: amber-steel (ZACH) 230/252 = 91.3%.

## Result

- **No rule violations and no crashes** in 504 games. Every flag below is a bot-choice flag, not an engine flag.
- Amber-steel's key cards checked against their text: Dale (challenge damage uses willpower), Mickey Amber Champion (+2 willpower to other Amber characters),
  Mickey Expedition Leader (-2 strength on quest), Pudge (free with Lilo), Lilo Snow Artist (+1 lore with Stitch), Lilo & Stitch (Shift 3 onto Lilo or Stitch), Mickey Best in Town (ink drop for each player), Toulouse, Mike Wazowski, Nani, Clawhauser. The code matches the card text in the repo's card data (not re-checked against printed cards).
- Bots already use the Dale-aware `challenge_damage` when judging challenges. Bad challenges (attacker dies, defender lives) happened in only 4-28 games per bot.

| Bot flag | Games | Times |
| --- | --- | --- |
| MOOO ended turn with characters able to quest | 221 | 607 |
| CODY ended turn without inking (had inkable) | 182 | 448 |
| CODY ended turn with characters able to quest | 191 | 406 |
| MATT ended turn with characters able to quest | 184 | 388 |
| MATT ended turn without inking | 107 | 201 |
| ZACH ended turn with characters able to quest | 122 | 197 |
| MOOO ended turn with 2+ ink and a playable card | 63 | 127 |
| MOOO / CODY / MATT / ZACH bad challenge (attacker banished, defender survives) | 28 / 23 / 15 / 4 | 34 / 28 / 19 / 4 |

## Why amber-steel wins

It goes wide with 1- and 2-cost characters (Pudge free with Lilo), quests about 1.9 times a turn (others 0.5-1.4),
and wins in about 6 of its own turns. Dale plus Amber Champion make its characters hit back with 4-7 willpower, so
challenging into the board mostly trades badly, and the opponents in that league (detectives, circle-of-life,
emerald-ruby) are slower decks. Against the closer-matched decks in the chosen-decks league it won 59.5%.

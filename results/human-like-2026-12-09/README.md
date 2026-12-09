# Making Megatron and Optimus play like people (2026-12-09)

Pairing: Amethyst/Steel CCQ vs Amethyst/Ruby Glasgow. `tools/human_gap.py` plays 120 games per run on 60 deals,
each deal twice with the pilots swapped, and reads both AIs' habits at the end of every turn. Every run uses the
same seeds (50000+), so the runs are paired. Per-run reports: `*.txt`; games: `*.jsonl.gz`.

## What was unlike people (old bots, `off.txt`)

| | Megatron | Optimus | people (S14) |
|---|---|---|---|
| skipped an ink it could make, own turn 5 / 6 / 7 | 14% / 26% / 18% | 2% / 27% / 21% | rare before the deck's top cost |
| inkwell after own turn 6 (deck tops out at 6) | 5.24 | 5.37 | |
| characters left home that nobody could punish, per turn (turns 3-6) | 0.03-0.17 | 0.14-0.31 | |
| quest share (quests / quests + challenges) | 0.62 | 0.51 | 0.66 |

Pilot swap: the Steel CCQ deck won 20% of games whoever piloted it (Megatron 18%, Optimus 22%), so the lopsided
results earlier were the matchup, not the AI.

## Changes (`lorcana/humanlike.py`, on by default in both, `human_ink=False` / `free_quest=False` turn them off)

- **Ink to the curve top.** `ink_target` = the highest cost at least 4 of the deck's own cards reach (songs left
  out), 4 to 7 (6 for both decks here). Below it, Megatron inks before its plays (card draw may go first) and may
  not end the turn without inking; Optimus no longer considers skipping the ink.
- **Free quests.** About to end the turn with a ready character that can quest for lore and that no opposing
  character could challenge, banish and survive next turn: quest with it instead (both AIs). Only printed Evasive
  protects, since "gains Evasive during your turn" (Jafar) is gone on the opponent's turn.

## Results (120 games each, Megatron's win rate against Optimus)

| run | Megatron | games whose result changed vs old/old | net for Megatron |
|---|---|---|---|
| old vs old (`off`) | 48.3% | | |
| new Megatron vs old Optimus (`megnew`) | 53.3% | 32 | +6 |
| old Megatron vs new Optimus (`optnew`) | 54.2% | 21 | +7 |
| old Megatron vs Optimus with free quests only (`optfq`) | 55.0% | 16 | +8 |
| new vs new (`new2`) | 59.2% | 37 | +13 |

After the change (`new2.txt`): neither AI skips an ink it could make through its turn 6; inkwell after turn 6 is
5.78 (Megatron) and 5.89 (Optimus); no free quests are left unused; Megatron's quest share is 0.69, Optimus's 0.56.

Reading: Megatron plays more like a person and a bit better (+5 points, not significant on its own at 120 games).
Optimus plays more like a person but loses ground to Megatron (-6 to -7 points, borderline), and the free-quest
change alone accounts for it. Optimus's search may hold characters back for reasons the rules arithmetic doesn't
see (damage from actions and abilities, Shere Khan letting characters challenge ready ones). Turn it off with
`LookaheadPolicy(free_quest=False)` if strength matters more than looking human.

Still unlike people, not changed here: Optimus challenges more than people (quest share 0.56 vs 0.66), and
both AIs leave 0-strength challengers (Luisa Madrigal - Pushing Through, Rafiki) at home most turns, which the
exposure check says is right (anything with 2+ strength banishes them).

## Re-measured on top of main after #142 (`m_off`, `m_new`)

Main gained data-fitted human nudges for both AIs (#142: ink timing, `quest_home`, `play_first`) while this was
running. Same 120 paired games, main alone (this PR's two flags off) vs main plus this PR:

| | main alone | main + this PR | people |
|---|---|---|---|
| Megatron quest share | 0.38 | 0.61 | 0.66 |
| Optimus quest share | 0.51 | 0.55 | 0.66 |
| characters left home per turn, Megatron (turns 4-9) | 1.17-1.42 | 0.26-0.55 | |
| of them unpunishable, Megatron / Optimus (turns 4-9) | 0.47-0.75 / 0.33-0.44 | 0 / 0 | |
| skipped an ink it could make, turn 6 (Megatron / Optimus) | 18% / 20% | 0% / 0% | |
| Megatron's win rate vs Optimus | 54.2% | 65.8% | |

`quest_home` on its own keeps far more characters home than people do (quest share 0.38); the free-quest guard
brings Megatron back to 0.61. As before, the guards help Megatron and cost Optimus.

# Optimus suicide chip challenges, and Megatron's "never quests" (2026-12-09)

Hayden's two asks after a 10-game Optimus (Princess Aggro, on the play) vs Megatron (Emerald/Amethyst Retro Evolution
Device) batch: Optimus made a pointless challenge (Ursula 1/3 into Hades 3/4, no follow-up), and Megatron never quested.

## Optimus: a soft penalty, not a ban

Hayden: suicide challenges are sometimes the right play, e.g. to wear down a stronger character. So Optimus never
bans them. In its look-ahead (`LookaheadPolicy._futile_pens`), a challenge flagged by `sanity.futile_challenge`
(attacker banished, defender survives, no other character can finish it this turn) gets `futile_pen` (3.0 score
points, scaled like the other look-ahead bonuses) taken off its average, so it is still chosen when it is clearly
best. No penalty at all when the chip leaves the defender within reach of our other characters next turn
(`sanity.chip_sets_up_kill`: remaining willpower <= their total strength). `futile_pen=0` turns it off. The hard
ban (`feat: ["futile"]`, `prune(futile=True)`) is still there as an opt-in.

| Test | Result |
|---|---|
| 120 paired games vs Megatron, every deck pairing, seed 880000, with vs without | all 120 games identical (46.7% both) |
| The 10-game batch, same seeds | 8-2 both ways; Ursula into Hades stays (Nani can finish Hades next turn) |

The misplay is rare (about 1 in 50 games), so neither version measurably changes strength.

## Megatron: no change

Logged its turns in the 10 games: at the end of every turn it had no castable character left and almost never a
character that could still quest. It plays what it can; its characters go into challenges (removal-first control
plan), and Princess Aggro on the play outraces it. Pilot swap on the same seeds (`pilot-swap-princess-red-80.jsonl`,
both play orders, 14 games per side):

| Pilot | Retro Evolution Device vs Princess Aggro |
|---|---|
| Megatron | 6/14 (43%) |
| Optimus | 5/14 (36%) |

In the 120-game run above, Optimus piloting Retro Evolution Device scored 0/14 against Megatron. Megatron plays
the deck at least as well as Optimus, so the losses are the matchup and play order, not a Megatron flaw. Earlier
Megatron options for this (`play_guard`, `quest_risk`, `dev_stop`) were measured in `results/logic-fixes/` with no gain.

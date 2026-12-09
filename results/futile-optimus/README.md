# Optimus suicide chip challenges, and Megatron's "never quests" (2026-12-09)

Hayden's two asks after a 10-game Optimus (Princess Aggro, on the play) vs Megatron (Emerald/Amethyst Retro Evolution
Device) batch: Optimus made a pointless challenge (Ursula 1/3 into Hades 3/4, no follow-up), and Megatron never quested.

## Optimus: `futile` on by default

`sanity.futile_challenge` (built for Megatron in the logic review, off there) drops a challenge where the attacker is
banished, the defender survives, and our other characters that can still challenge this turn can't finish it.
Optimus now applies it at real decisions (`"futile"` in `GreedyPolicy.DEFAULT_ON`; `feat: ["no_futile"]` turns it off).

| Test | Result |
|---|---|
| 120 paired games vs Megatron, every deck pairing, seed 880000, with vs without | all 120 games identical (46.7% both) |
| Optimus vs Optimus, 120 paired games | all identical (50.0%) |
| The 10-game batch, same seeds | futile chips by Optimus 1 -> 0 (Ursula into Hades gone); score 8-2 both ways |

So the misplay is rare (about 1 in 50 games) and removing it doesn't measurably change strength. It is on because
it is a move that can only lose a card.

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

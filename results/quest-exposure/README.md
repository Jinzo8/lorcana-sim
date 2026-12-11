# Questing into a free kill (`expose`, on by default)

**Where it came from:** the evening batch of spectated games (`results/spectate-2026-12-10`, 1,090 complete turns).
In 184 cases the search bot quested with a character that the human left at home. 63% of those characters could
have been banished next turn by an opposing character that survives the hit back. The rate was 47% for characters
both sides quested with.

**What it does:** `rust/src/bot/expose.rs` scores the risk of a quest, in lore.
- The risk is the character's `control::worth`, less the lore the quest gains, less the lore the cheapest killer
  gives up by challenging.
- The risk is 0 when no opposing character can banish the character and survive the hit back, after Evasive and
  "can't challenge" / "can't be challenged" effects.
- The risk is also 0 when a ready Bodyguard of ours stays home.

With `mooo+search:expose=W`, the search subtracts `W x risk` (chance to win) from that quest's score. A quest with
risk is also never skipped as a "sure" move. This is a soft weight, not a rule: a quest that is worth more than the
risk still happens. It is **on by default at 0.01** (since 2026-12-11), the weight that cost nothing on the ladder. `-noexpose` or
`expose=0` turns it off, and the ladder gauntlet is pinned `-noexpose` so old ratings stay comparable.

**Does it play like the humans?** Take spectated turn 01a261d2 turn 21 as an example. The human quested once and
kept Tod and Elinor home. `mooo+search` quests with all three. With `expose=0.05` the bot quests once and ends the
turn, which matches the human.

**Ladder (120 paired games each, against cody, matt and mooo; baseline `search-focus`, the same build with expose off):**

| weight | games played differently | results flipped | win rate | difference |
| --- | --- | --- | --- | --- |
| 0.01 | 26 | 2 | 65.8% | +0.0 ± 0.0 |
| 0.05 | 53 | 11 | 61.7% (vs 65.8%) | -4.2 ± 7.8 |

**Verdict:** no gain against the bots. The heavier weight leans negative, but within noise.

**Likely reason:** the ladder bots don't punish an exposed quester the way humans do, so staying home mostly gives up
lore. The gap is real against people (the overlay's advice and the advisor) but does not show bot-vs-bot. A version worth trying later would charge only for threats the opponent's own bot would take, so that it
learns from what the opponent actually does.

## Second try: free kills in the position score (2026-12-11)

**Do the bots punish?** Yes, as often as people do. `rust/src/bin/punish.rs` counts, at the start of each turn, the
opposing characters that are exerted and could be banished for free, and how many of them the bot challenges.
MOOO took 43% of them (671 exposed over 162 games against MOOO). Humans in the spectated games took 38% by the same
count with printed stats (855 exposed). So the bots do not undervalue free kills because they never see them punished.

**What was built:** `expose::leaf_term`, the free kills waiting in a position, in lore. It is + for the side to move,
which can take them now, and - for the side whose exerted characters are open. Each killer is counted once. It is
added to the leaf's win logit:
- Turn planner (plain MOOO's own turn): `mooo+turnplan:expose=W`. The planner judges a turn at its end, with the
  opponent to move, so open free kills count against the line that left them.
- Search: `mooo+search:leaf_expose=W`.

Both are off by default.

**Ladder (paired, against cody, matt and mooo; same build):**

| bot | weight | games | played differently | difference vs off |
| --- | --- | --- | --- | --- |
| mooo turn planner | 0.05 | 300 | 73 | -0.3 ± 3.1 |
| mooo turn planner | 0.1 | 300 | 98 | -0.7 ± 3.6 |
| mooo turn planner | 0.2 | 300 | 119 | -1.0 ± 4.7 |
| mooo+search | 0.1 (`expose=0`) | 120 | 39 | +0.0 ± 6.0 |

**Verdict:** no gain anywhere. The bots already trade free kills at about the human rate, and the value model's
judgement of a board seems to price exposure in already. The questing gap against humans is real, but it does not
cost the bots games against each other. Whether it costs them against people needs games against people.

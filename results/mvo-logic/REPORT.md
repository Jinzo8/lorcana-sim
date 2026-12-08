# Megatron vs Optimus: logic and game-theory flaws (2026-12-08)

**Setup.** Current main (fc45b77, PRs 43 to 46 merged, all defaults on). 72 games: every pairing of the 8 decks,
mirrors included, with Megatron on each side of each pairing. Who goes first alternates. Seed 1208000; the runs
are deterministic, so any game can be replayed exactly.
`python tools/mvo_logic.py` writes `games.jsonl` and one log per game in `logs/`. The logs include a board, hand
and ink snapshot at the start of every turn, plus the legal moves left at the end of the turn.

**Result (secondary).** Megatron won 42 and Optimus won 30. Optimus won 0 of 9 games with emerald-ruby-worlds.

Counts below come from scripted detectors over all 72 logs. Every example was checked by hand in the log.
"gNNN TX" means game NNN (file `logs/gNNN_*.log`), turn X.

| # | Flaw | Who | How often (72 games) | Cost |
|---|------|-----|----------------------|------|
| 1 | Misses lethal: challenges instead of questing for the win | both | 13 turns (Optimus 8, Megatron 5) | One near loss, many games dragged out |
| 2 | No lethal defense: lets the opponent quest to 20 when a challenge would stop it | Megatron | 2 games, both lost | 2 losses |
| 3 | The search favors "end turn", so it plays nothing | Megatron | 5 full pass turns, 34 turns ending with 2 or more ink unspent while a card was playable (Optimus: 10) | Tempo |
| 4 | Quests into free kills | Megatron (Optimus less) | 29% of Megatron's quests (211 of 730) vs 19% of Optimus's (123 of 649) | Cards traded for about 1 lore each |
| 5 | Too passive with control decks: never turns control into lore | Optimus | emerald-ruby: 15 quests in 76 turns, 1.9 average final lore, 0 of 9 wins | Matchup losses |
| 6 | Chip challenges that only lose the attacker | Megatron | 9 (Optimus: 1) | Card disadvantage |

---

## 1. Missed lethal (both AIs), top priority

At the start of these turns, the player's lore plus the lore of its ready, dry characters was 20 or more, yet it
did not win that turn. In every case it challenged with one or more of the questers first, which exerted them.

- **g018 T40, Megatron (porfiry-v1):** lore 16. Ready characters were Nick Wilde (1), Fangmeyer (2) and Judy Day
  Camp (1), worth 4 lore, which was exactly lethal. **The opponent was at 19.** It quested with Nick, used
  Fangmeyer to challenge Priscilla, quested with Judy, and stopped at 18. It survived only because Optimus's board
  was empty, and it won 2 turns later, 21 to 19.
- **g029 T15, Optimus (amber-steel):** lore 16. Ready characters were Lilo & Stitch (3), Chief Powhatan (1) and
  Lilo Bundled Up (2), worth 6 lore. It challenged Priscilla with Lilo & Stitch and Lilo, quested with Powhatan
  only, and ended at 17.
- **g053 T11, Optimus (princess-aggro):** lore 14, with exactly 6 ready lore. It used 2 of its 4 questers to
  challenge and ended at 18.
- **g036 T19, Megatron:** lore 15, with 6 ready lore. Milo (3 lore) challenged Fangmeyer instead.
- **g050 T10, Megatron:** lore 10, with 10 ready lore across 7 characters. Aurora challenged and the turn ended
  at 19.
- Others: g007 T20, g017 T27, g020 T16 and g056 T20 (Optimus); g012 T17 and g048 T23 (Megatron).

**Why.**
- *Optimus:* the look-ahead tests a first move and then finishes the turn with the greedy policy, and the greedy
  policy prefers good challenges. "Quest with everything" never gets evaluated as one line. `lethal_defense_challenge`
  (`lorcana/ai.py:1235`) even steps aside with the comment "we win first: let the normal search find it", but the
  normal search doesn't find it.
- *Megatron:* the rest of the turn after the root move is a random playout, so "quest with all" is just one
  unlikely continuation among many.

**Fix (both, cheap).** Add a hard check before any search: if `lore + sum(lore_value of every legal quest action) >= 20`,
return the highest-lore quest, and repeat each step. Quest triggers and "can't quest" effects are already handled,
because only legal quest actions are counted. Put it at the top of `LookaheadPolicy.choose_action` and
`MCTSPolicy.choose_action`.

## 2. Megatron has no lethal defense

Optimus has `lethal_defense_challenge`. Megatron has nothing like it, and the random playouts rarely find the one
challenge that matters.

- **g002 T18, Megatron (porfiry), lost:** Megatron was at 12. Optimus was at 17 with Mickey Expedition Leader
  (2 lore, exerted, 2/3) and Stitch (1 lore), which is exactly 20 next turn. Megatron had 6 ready characters,
  including Gaston and Nick Providing Backup (3 strength each), and either could kill Mickey for free. Megatron
  quested with all 6 instead (to 18, not lethal), and Optimus quested for 20 next turn.
- **g066 T12, Megatron (princess-aggro mirror), lost:** Optimus was at 14 with 6 board lore. Aurora (1 strength)
  could have finished Nani (exerted, 1 willpower left), which would have kept Optimus at 19. Aurora quested
  instead, and Optimus won next turn.

**Fix.** Call the same `lethal_defense_challenge(g, p, actions)` at the top of `MCTSPolicy.choose_action`, after
the lethal check from flaw 1. It doesn't read card text, so it fits Megatron's "rules only" design.

## 3. Megatron's search favors "end turn", so it develops nothing

Megatron had 5 turns where it took no action at all, with playable cards and unspent ink. Optimus had 2, both in
lost positions.

- **g007 T15 (detectives), lore 7 vs 6:** 6 ink, with Elisa Maza (4) and Nick Providing Backup (2) in hand and
  2 ready characters. It did nothing, not even ink. A probe of this position (100 shared-seed playouts per move)
  scored: **end 0.129**, play Elisa 0.113, quest 0.092. In 3 of 6 fresh searches it chose "end" again.
- **g056 T13 (porfiry mirror), 4 vs 4 lore:** empty board, 5 ink, two 4-drops in hand. It passed.
- **g041 T8 (emerald-ruby):** 8 cards in hand, 3 ink. It passed without even inking.
- It also had 34 turns that ended with 2 or more ink unspent while a card was still playable. Optimus had 10.

**Why.** For a root move like "play Elisa", the rest of the turn is played by the random playout policy (quest
weight 15, end 0.5), so those playouts usually quest everything into the opponent's ready Lead Detective. The
root move "end" is the only one that gets to stop cleanly. That makes "play a card, then hold back" a line
Megatron can't express, and "end" wins whenever holding back matters. A second cause: when every move scores
near 0 (g056: all between 0.011 and 0.024), the choice is noise.

**Fix options, cheapest first.**
- (a) For each root play, ink or shift move, also simulate a "then end the turn" variant (do X, then stop) and
  score the move by the better of the two.
- (b) Never return "end" while an ink action is still legal and the hand has an inkable card. Also, never pass
  with unspent ink and a playable character whose root value is within noise of "end".
- (c) When the best root value is below about 0.05, fall back to a heuristic move (for example Optimus's greedy
  order) instead of an almost random one.

## 4. Questing into free kills (Megatron worse)

A "free kill" here means the quester was challenged and banished on the opponent's very next turn, and the
attacker survived. That happened after 211 of Megatron's 730 quests (29%) and after 123 of Optimus's 649 (19%).
The average gain from those quests was about 1.2 lore, for a whole card. Example: g000 T5, Megatron quests with
Higgins (2/2) next to an untapped Daisy Duck (2/3); Daisy kills it for free on T6. The same pattern repeats
throughout the porfiry and detectives games.

**Why.** Megatron's `kill_boost` makes its playouts punish the *opponent's* exposed characters, but nothing at
the root weighs its *own* exposure. Optimus has `q_risk` and `hwm` for this, but still leaks 19%.

**Fix.** Add a root-level exposure check for quests: an opposing character that will be ready next turn has
strength at least the quester's remaining willpower, and willpower above the quester's strength. Subtract the
card's value unless the lore matters (it brings the player within one turn of 20, or the race clock says to
race). Optimus's `threatened()` (`lorcana/ai.py:243`) already computes this and could be shared.

## 5. Optimus with control decks never turns control into lore

With emerald-ruby-worlds, Optimus made 15 quests in 76 turns, averaged 1.9 final lore, and won 0 of 9. Megatron
with the same deck made 50 quests, averaged 9.4 lore and won 3 of 9. Optimus is also weak with
circle-of-life (2 of 9) and detectives (2 of 9).

- **g010 T17 and T19:** Optimus had Olaf (4/4, 2 lore) as its only character, at 0 lore against Megatron's 11.
  Megatron's 2/2, 3/2 and 2/3 were exerted, so Olaf could kill one for free or quest for 2. Optimus did neither
  on two turns in a row, leaving 7 ink unspent. It lost 1 to 20.
- Same 9 games with the MTG-strategy bundle off (`mtg=False`): 37 quests, 6.2 average lore, 2 of 9 wins.
  Turning off `hwm`, `clock_int` or `initiative` one at a time roughly doubled quests (23 to 26), while `role`,
  `outs`, `wipe`, `stage` and `combat` had no effect. Nine games per variant is too few to name one culprit.
  The likely story is that several exposure discounts stack: `hwm` lore discount, `initiative`, `q_risk`, plus
  the look-ahead's own opponent reply. Together they count the same risk 3 or 4 times, so questing never looks
  worth it with fragile characters.

**Fix.** Count exposure once: keep the look-ahead's real opponent reply and drop the static discounts when it
runs, or cap their combined penalty. Also add a clock guard: if the opponent's `turns_to_win` is lower than ours
and our planned turn doesn't lengthen their clock, force at least one quest or kill. Confirm with a few hundred
`h2h_all.py` games with `--only emerald-ruby-worlds`.

## 6. Chip challenges that only lose the attacker (Megatron), low priority

Megatron made 9 challenges where its attacker died, the defender survived, and nothing finished the defender
that turn. Optimus made 1. Examples: g041 T12, Tod (1/2) into Max Goof (4/5); g033 T6, Lyle (1 damage) into Lilo
& Stitch; g063 T21, Aladdin into Don Karnage (3/6). `sanity.wasted_challenge` only drops challenges that deal 0
damage. Caveat: emerald-ruby wants cards in its discard (Lyle's Dirty Tricks, Rivera Family Photo), so a few of
these may help a little, but Megatron doesn't read card text, so that would be luck.

**Fix.** Widen the filter: drop a challenge when the attacker dies, the defender survives, and the other ready
attackers can't deal the defender's remaining willpower this turn. Keep an exception for decks that count
discards if that turns out to matter.

---

### Checked and not flagged

- **Optimus lethal defense works.** In the one remaining case (g069 T21), Optimus did challenge and simply
  couldn't remove enough lore.
- **Optimus skipping ink.** It skipped inking 38 times with ink below 7 (Megatron 23). These were mostly holds at
  6 ink in decks that top out at 6, which is defensible.
- **Opening mulligans and ink order** looked normal in the games read.

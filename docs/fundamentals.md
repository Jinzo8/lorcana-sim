# Lorcana fundamentals: principles from the sim and from human games

Principles, not rules: none of these is a hard rule. Each describes a tendency and the tradeoff behind it, and the
right play still depends on the position. Each one should carry across decks and situations. The games are evidence for them, and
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

*Human games (study 2):* the first player wins 56.7% of 5,669 games; Amethyst/Steel players win 55.6% going first
and 43.3% going second. A smaller swing than between bots, in the same direction.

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

*Human games (study 2):* lore is what already happened; board lore is what happens next. After round 5, a player
ahead on lore but behind on board lore wins only 39%, and a player behind by 4+ lore but ahead on board lore wins
54% (behind on both: 27%). From round 2 to round 8, the board-lore difference predicts the winner better than the
lore difference.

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

*Human games (study 2):* net characters removed through round 4: +2 or better wins 61%, -2 or worse wins 39%.

### 5. You earn the right to quest

Am/St won 79% when it first quested on its 3rd-4th turn, 44% when it waited until turn 5 or later. This is mostly
cause the other way round: it can quest early when the board is already under control. Questing exerts a
character, and exerted characters can be challenged, so a quest spends safety for lore.

*Principle:* questing tends to be right when the character is likely to survive, or when its lore is worth losing it.
Early lore is a sign you are winning more than a way to win.

*Human games (study 2):* an exposed quester is usually a trade of that character for its lore. After a quest that
left a character the opponent could challenge and banish, the questing side lost board lore the next turn 67% of
the time, and those players won 57% (64% when no quester was left exposed).

*Human strategy writing (2026-12-10):* experts split on the default. Karsten: "only quest when ahead and/or safe".
Store blogs: "quest by default". Principle 8's table settles it: with the faster clock, mostly questing wins most
(76%); with the slower clock, questing and challenging tie (41%) and only changing the race matters. So the cautious
view fits the player who is behind or even, and the aggressive view fits the player who is ahead.

### 6. A defending deck needs a turn where it flips to scoring

In Am/St's wins its lore passes Princess's around turn 8. Games where Am/St never cast Demona - Scourge of the
Wyvern Clan (exert all opposing characters, quest for 2) it won 35%; games where it did, 61-66%.

*Principle:* when you are defending, plan the turn you switch to attacking. That usually takes a play that creates a window
the opponent can't answer, such as exerting their board or wiping it, then lore in that window.

This is one case of principle 8: the role changes, and the turn it changes needs planning.

## Study 2 (2026-12-09): 5,669 human games from duels.ink replays

`data/replays/api` on Hayden's PC: one account's duels.ink history (Core Set 12-14, ranked BO1/BO3 and quick
play), bot games and 4-player games removed. Per turn: both players' lore, ink, hand and board, and what the active
player did. 604 games have an Amethyst/Steel player. Scripts: `drafts/replay-study-scripts/` next to this file
(`extract.py` turns replays into per-turn records, `analyze.py` makes the tables).

Caveats: one account's games, so one opponent pool and one player's habits on one side of every game. 88% end in a
concession, so "won" often means "was clearly winning when the other player gave up". Everything is correlation.
With 5,669 games a 2-3 point difference is real; in the Amethyst/Steel subset only about 8+ points is.

The study also confirmed principles 1, 2, 4 and 5 (the "Human games" notes above) and added three more.

### 7. A card is worth most when it reaches the board on time

Which difference between the players predicts the winner (AUC: 0.5 = coin flip):

| After round | Lore | Board lore | Board cost | Cards in hand | Hand + board |
| --- | --- | --- | --- | --- | --- |
| 2 | 0.53 | 0.55 | 0.57 | 0.41 | 0.44 |
| 4 | 0.59 | 0.62 | 0.65 | 0.47 | 0.60 |
| 6 | 0.65 | 0.70 | 0.72 | 0.56 | 0.74 |
| 8 | 0.65 | 0.71 | 0.73 | 0.61 | 0.77 |

Early, more cards in hand points to *losing*: cards in hand early are cards that weren't played. From round 6 the
hand flips to a plus, and hand + board becomes the best single predictor, because once the boards have traded the
hand is what rebuilds. Unspent ink over your first 5 turns: none left over wins 57%, 4 or more wins 36%. First card
played on your turn 1-2: about 50%; turn 3: 37%. The ink count itself predicts nothing (0.50 through round 5).

Why: ink refreshes every turn, so ink not spent this turn is gone for good, and a card in hand does nothing until
it's played (principle 3: value is what it does while it lives).

*Principle:* a card's value depends on when it reaches the board. Early, cards and ink usually do the most on the board,
so holding back has a real cost and wants a reason. Late, cards in hand become the reserve that wins the rebuild.

Where the correlation bites: a stuck hand is both "unspent ink" and "a bad draw". The 21-point gap is what makes it
convincing.

### 8. Each turn, ask who wins if nothing changes; the player losing the race must change it

At the start of each turn, compare the clocks (turns to 20 at current board lore, principle 2), then check whether
the active player cut the opponent's board lore that turn:

| Your clock at start of turn | Cut their board | Didn't | Difference |
| --- | --- | --- | --- |
| Faster | 78% | 71% | +7 |
| Even | 68% | 54% | +14 |
| Slower | 43% | 27% | +16 |

Amethyst/Steel alone: faster 77% vs 66%, slower 42% vs 25%. When slower, *how* matters less than *whether*: mostly
questing and mostly challenging both win 41%, doing little of either wins 28%. When faster, mostly questing wins
most (76%).

Why: if your clock is shorter and nothing changes, you win, so scoring is the job and removal is a bonus. If it's
longer, you lose however much lore you have now; only a turn that lengthens their clock or shortens yours helps.
The role can change every turn, so it has to be asked every turn.

*Principle:* at the start of every turn, ask who wins if nothing changes. If you do, scoring and protecting the lead tends to
be the job. If they do, the turn is worth most when it changes the race; an even turn while behind usually just
keeps you behind. (Principle 6 is one case:
a defending deck's role changing.)

Where the correlation bites: being able to cut their board means having the cards to. But the gap is twice as big
when behind as when ahead, which is what the principle predicts.

### 9. Leave something their best turn can't reach

4,607 times a player lost 3+ characters in one opposing turn. Kept at least one character: won 45%; lost the whole
board: 29% (Amethyst/Steel: 45% vs 23%). Hand before the sweep: 1 or fewer cards won 35%, 4 or more won 43%.

Why: after a sweep the game is a rebuild race. A surviving character still quests and blocks, and a card held back
comes down at full value onto an empty board.

*Principle:* commit enough to win the board, but against a deck that can sweep or trade big, keep something in
reserve (a sturdy body, a card in hand) so their best turn doesn't end the game. This pulls against principle 7;
the two meet in one question: what happens if they have their best answer this turn? Deploying tends to pay while that answer
can't come yet, and holding something back tends to pay once it can.

Where the correlation bites: whoever kept a character usually had a bigger board to begin with. The weakest of the
three; worth testing in the sim before leaning on it.

## Ink (study 2, 2026-12-09)

Same 5,669 games as study 2, this time reading every ink and mulligan from the replay logs: which card was inked,
when in the turn, how many cards were left in hand, and for the replay owner's own hands the opening 7, the cards
sent back and what came in (5,638 hands with every card known; opponents' mulligans show only a count). Scripts:
`drafts/replay-study-scripts/extract2.py`, `analyze2.py`, `checks.py`. Same caveats as study 2; the mulligan
card-level numbers are one player's decisions, so they show what worked for that player, not for everyone.

### Ink 1. Ink is how the player who is behind buys a bigger turn

**Step by step**

1. Late game (own turn 7+), with 3 or more cards still in hand at the end of the turn, did the player ink?
2. Split by the lore position at that moment:

   | Position | Inked | Didn't ink | Difference |
   | --- | --- | --- | --- |
   | Behind by 3+ | 54% | 37% | **+17** |
   | Close | 63% | 58% | +5 |
   | Ahead by 3+ | 71% | 73% | -2 |

3. Players who first skipped an ink by their own turn 6 won 46%, against 54% for those who kept inking to turn 7+
   (games lasting 8+ own turns).
4. With an empty hand mid-game (own turns 4-6), inking the last card won 47% and keeping it won 53%.

**Why**

A player who is ahead already has the board and the faster clock (principle 8), so one more ink adds little. A
player who is behind has to change the race, which takes turns bigger than the opponent's: two plays in a turn, the
expensive answer, a play plus an activated ability. Each ink is permanent and pays every turn after, so late ink
is what makes those turns possible. A spare card in hand only pays if it gets played. The last card is different:
once the hand is empty, that card is the only possible next threat.

**Principle:** treat ink as an investment that pays every later turn. It tends to pay while you have spare cards,
most of all when you are behind and need turns bigger than theirs. The last card in hand is often worth more as a card.

**Where the correlation bites:** a player behind with an unplayable hand (all uninkable, or all too expensive)
shows up as "didn't ink". But the gap disappears when ahead, which is what the principle predicts.

### Ink 2. Ink the card you'll need least, and your top end is usually needed

**Step by step**

1. How many of a player's first three inks were cards costing 5+? None: 53%, one: 49%, two: 44%.
2. That could just be bad hands (nothing to ink but big cards). So, for the replay owner, split by how many cheap
   (cost 1-2) cards were in the hand after the mulligan:

   | Cheap cards in hand | No 5+ inked | One 5+ inked | Two 5+ inked |
   | --- | --- | --- | --- |
   | 1 | 45% | 50% | 46% |
   | 2 | 52% | 53% | 52% |
   | 3 | 55% | 52% | 44% |
   | 4+ | 58% | 54% | 45% |

3. With a hand short on early plays it makes no difference. With a hand full of early plays, inking two expensive
   cards costs about 10-13 points. (Two 5+ inked with 3-4 cheap cards is only 281 hands, so about ±6.)

**Why**

Early ink only has to reach the cost of the next play. A hand with plenty of cheap plays will have spare cheap
cards by turn 4, and those do the least later: a 1-cost body on turn 7 rarely matters, and the expensive cards are
what win the late game (principle 7: late, the hand is the reserve). A hand short on cheap plays needs to hit
its early drops more than it needs the top end, so the choice matters less there.

**Principle:** ink the card that will matter least *in this game*. With a functional early curve, that is usually a
surplus cheap card, not your finisher.

### Looked at, not a principle

- **Ink first or after acting:** players who inked after questing or playing won 55%, those who always inked first
  45%. But compared on the same kind of turn (same number of plays, nothing else before the ink), the gap goes away
  (48% vs 45%, 51% vs 52%, 59% vs 57%). The raw gap came from "quested first", which means "was winning". The
  data doesn't support or refute the habit of inking last.
- **Ramp** (extra ink from card effects): no difference (50%, 46%, 50%).
- **Inking characters vs actions/items:** inking 3 characters in the first 3 inks wins 52%, 0 wins 46% (255 games).
  Too small and too tangled with deck type.

## Mulligan (study 2, 2026-12-09)

Same data and caveats as the ink section above.

### Mulligan 1. Judge an opening by what it does on turns 1-3

**Step by step**

1. Cheap cards (cost 1-2) in the final 7: 0 wins 35%, 1 wins 47%, 2 wins 52%, 3 wins 52%, 4+ wins 56%. Going
   first: 39%, 52%, 58%, 61%. Going second: 30%, 42%, 45%, 48%. The same slope both ways.
2. Cards costing 5+ in the final 7: 0-1 wins 54-56%, 3+ wins 49%.
3. Own turns 1-3 with a card played: all three 55%, two 50%, one 26%.
4. Having a "curve" (a 1-or-2, a 3 and a 4) barely matters (54% vs 53%) once cheap cards are counted.

**Why**

Principles 1 and 7 together: the early turns decide who sets the terms, and a card is worth most when it reaches the
board on time. An opening hand's job is to make those early turns, and the expensive cards will be drawn into
anyway. Turns 4+ fix themselves more often than turns 1-3 do.

**Principle:** judge an opening hand by its first three turns. Cheap plays are usually what make a hand keepable;
expensive cards matter less in the opening.

### Mulligan 2. Don't throw back a working hand chasing a perfect one

**Step by step**

1. Group the openings by how many cheap cards they had *before* the mulligan, then look at how many went back:

   | Opening | Kept 7 or sent 1-2 back | 3-4 back | 5+ back |
   | --- | --- | --- | --- |
   | 0 cheap | (1 game) | 56% (16) | 57% (239) |
   | 1 cheap | 71% (21) | 54% (276) | 45% (519) |
   | 2+ cheap | 60% (660) | 53% (2,237) | 53% (1,669) |

2. Both players, by number sent back: going first, 1-2 back wins 61-64% and 5+ back wins 54%. Going second, 1 back
   wins 50% and 5+ back wins 42%.

**Why**

A mulligan swaps known cards for random ones, and a random card is the deck's *average* card, not its best. Sending
back a card only helps if it is worse than that average for the first three turns. A hand that already has its
early plays has few such cards, so sending back 5 of them mostly trades good-enough for average.

**Principle:** a card is worth sending back when a random card from your deck would likely serve the first three
turns better. Once the hand works, each extra card sent back tends to trade good-enough for average.

**Where the correlation bites:** a big mulligan also means the 7 were worse in ways this count doesn't see. The
1-cheap row (71% vs 45%) is the cleanest comparison, but the kept side is only 21 hands.

### Mulligan 3. Ink enough, not everything

**Step by step**

1. Inkable cards in the final 7: 4 wins 55%, 5 wins 54%, 6 wins 55%, all 7 wins 48%.
2. Openings that had an uninkable card: kept at least one 57%, sent every uninkable back 49%.
3. Within the same deck colors, the all-inkable 7 did worse in 7 of the 9 decks with enough games (Amethyst/Steel:
   46% vs 53%).

**Why**

Uninkable cards are usually a deck's strongest effects: the price of their power is that they can't be ink. A
hand only needs enough inkables to make one ink a turn for the first few turns. Four does that, so a fifth, sixth
or seventh inkable card adds nothing. A hand built only to make ink has traded away the cards that win.

**Principle:** inkable count is a floor (about 4 in 7), not a goal. Once the floor is met, a hand's power cards
tend to be worth more than extra inkables.

### Looked at, not a principle

- **Keeping one expensive card:** players already send back 82-88% of 5+ cards. Keeping one was slightly better
  than sending it back (60% vs 58% going first, 50% vs 47% going second): no lesson beyond Mulligan 1.
- **Duplicates in the final 7:** 55%, 53%, 52% for 0, 1, 2 extra copies. Too small to matter.
- **Going second:** every number is about 13 points lower, but the shapes are the same. Going second doesn't
  change *how* to mulligan, only how much the opening matters.

## From human strategy writing (2026-12-10; 11 and 12 sim-tested, 10 and 13 untested)

Ideas from the research report (`research/Lorcana fundamental principles.md`) that fundamentals.md didn't already
have. They come from expert and community writing, not from our data, so each one lists the check that would test
it. To be tested with the Rust code.

Where the writing agrees with what we already have: players cite a 53-60% first-player win rate (second-hand) next
to our 56.7% (principle 1); Karsten's "a board that gains 20 lore faster over time" and "count turns to 20 for both
sides" are principles 2 and 8; "deploy in waves" against sweepers is principle 9; "best card at each cost" and "ink
the card you least need" match Mulligan 1 and Ink 2.

### 10. A character that has paid for itself is cheap to risk

Goonhammer: a cheap quester that has quested once has "realized its ROI". Principle 5 prices a quest as safety for
lore, but what is at stake is the character's *future* lore, not its cost. A 1-cost that has already scored 4 has
little left to lose; a fresh 5-cost has everything left.

*Principle:* when deciding whether to expose a character, weigh what it would still produce, not what it cost or
what it already made. (Refines principles 3 and 5.)

*Test:* exposed questers split by lore already produced vs cost; does losing a "paid-off" character hurt the
questing side less?

### 11. Your board limits their options, even when it does nothing

Lorcana has no blocking. Karsten values Evasive and Bodyguard because they "deny the opponent the opportunity to
make favorable challenges". The mirror: every character strong enough to banish something makes that something
unsafe to quest with. A board's value includes the quests it prevents, not only the lore it makes.

*Principle:* a character's value includes the opponent's plays it makes bad. Count what their board can safely do
next turn, not only what yours can do.

*Sim test (Rust, 2026-12-10):* MATT vs MATT, Am/St vs Princess, 4,000 games. At the start of each turn (own turns
3-8), count how many of the active player's possible questers the other board could banish. At the same board-lore
difference, the defender won 14-19 points more when it covered all of them than when it covered none (even board
lore: 46% vs 28%). How the threat works depends on the deck facing it: Emerald/Ruby quested with 79% of its
characters when nothing was covered and 51% when everything was (it lost tempo); Princess quested at about the same
rate either way (it lost cards). Correlation: coverage partly measures bigger characters, but threat beyond lore is
what the principle claims. Details: `drafts/rust-tests/principles-11-12-sim.md`.

*Principle (after the test):* a board is worth its lore plus its threat. Strength that can banish their questers
either stops them questing (they lose tempo) or punishes them when they do (they lose cards). Count both sides'
threat, not only lore.

*Round 2 (4 more matchups, 3,000 games each):* every deck quested far less into full coverage (e.g. Detectives 72%
to 37%; Princess was the only deck that ignored it). At even board lore, full coverage won 9-23 points more in 4 of
5 matchups. The exception, Circle of Life vs Gargoyles: the threat still cut questing but didn't turn into wins.

*Limit:* threat pays when the game is fought on the board. Against a deck that wins another way, a board that only
threatens is a board that isn't scoring.

### 12. Order each turn so earlier actions inform or enable later ones

Delgado and the official site: draw first ("information is power"), challenge before questing ("to ensure your
lore gain is safe"), sing with the characters whose quest matters least.

*Principle:* within a turn, do first whatever changes what the rest of the turn should be. Draws reveal options;
challenges remove the threats that make quests unsafe.

*Sim test (Rust, 2026-12-10):* same games, with the bot's order forced. Am/St made to quest before challenging:
-22.6 ± 1.4 points (its challenges per game fell from 8.1 to 4.7); made to challenge first: +1.0 ± 0.6. Princess:
challenge first -3.9 ± 1.0 (it made challenges it otherwise wouldn't, 2.3 to 3.5 a game), quest first -1.3 ± 1.0.

*Principle (after the test):* order matters most for the side fighting for the board: a character that quests is a
character that can't challenge, so settle the fight before committing bodies to lore. For a deck that wins by
racing, the order matters little; don't add challenges just to go first.

*Round 2 (4 more matchups):* forcing quest-first hurt every deck, and the cost grew with how much the deck
challenges (Amethyst/Ruby at 8 challenges a game: -11.4; Sapphire/Amber at 2: -0.8). Round 1's small gain from
forcing challenge-first did not repeat (0 to -3), because forcing it adds about one challenge a game the bot
otherwise wouldn't make. Details: `drafts/rust-tests/round2-other-decks.md`.

*Limit:* the cost of questing too early scales with how much your plan depends on challenging. But going first is
not a reason to challenge: a challenge you wouldn't otherwise make is still a bad challenge.

*Payoffs (Hayden, 2026-12-10):* the same ordering idea applies to cards whose effect needs something to have
happened this turn (cards put into your discard, another character played, a song sung). Before spending one, ask
whether its condition holds now. If not, make it true earlier in the turn, or hold the card for a turn when you
can. A held payoff loses tempo, so this is a preference, not a rule: sometimes the body is worth playing anyway.
*Sim test (Rust, Emerald/Ruby vs Princess):* a shared move preference for this (`rust/src/bot/conditions.rs`) cut
The Leviathan's fizzles for MOOO from 42% to 21% (400 games each) and the "Olaf was the only discard" mistake for
STARSCREEN from 11% to 7% (534 games), with no change in win rate yet: the bots hold the payoff, but don't build
the setup more often.

### 13. An answer is worth what it hits

The research's Amethyst/Steel record: its control tools pay off in proportion to how much the opponent commits to
the board (72% vs go-wide Amber/Emerald, 18-36% vs Ruby and reanimator decks; one source). Delgado: remove what
generates lore *or enables synergies*.

*Principle:* removal and sweepers are worth the threat they take away, including engines that make other cards
better, so their value rises with how much the opponent depends on the board. (Refines principle 3.)

*Test:* the weakest of the four. Sweeper turns by number of opposing characters banished, and removal on engine
characters vs plain questers.

## Setup decks (2026-12-10): Emerald/Ruby, MATT vs MATT in Rust

Emerald/Ruby (Worlds list) won 2-36% against 15 decks and 48% in the mirror. It quested 1-4 times a game while
opponents quested 10-19. In 1,200 traced games the payoff (The Leviathan through Retro Evolution Device) almost
never landed: Leviathan was drawn in 74-90% of games and stuck in hand at the end in up to 72%. The board stayed at
1-2 characters against 2-5, and 2-3 ink went unspent each turn from turn 7. Most skipped quests were reasonable one
at a time (the opponent could punish them in 83-96% of cases); nothing on the way would ever change that. These
numbers measure the bots' piloting, not the deck. Files: `drafts/rust-tests/emerald-ruby-matt/`.

### 14. A card you can't use yet doesn't count yet

*Principle:* judge the race on what your plan can actually use in the next couple of turns, not on the whole hand.
A strong payoff that needs setup is a blank until the setup is on the table.

*Tradeoff:* setup decks win big when the payoff lands, so holding it is worth the cost only when the setup is
really coming. (Refines principles 7 and 8.)

### 15. Waiting is a plan only if something is coming

*Principle:* holding back from a risky quest is right when a later turn will change the board (a wipe, a big body,
removal). If nothing in hand or on the way changes it, each turn of waiting is free lore for the other side.

*Tradeoff:* this is principle 11 from the threatened seat. The threat holds you back, and holding back pays only if
the threat will be dealt with. (Refines 5, 8 and 11.)

### 16. Resources you can't turn into board or lore are not resources

*Principle:* unspent ink and an empty hand late in the game mean the engine ran dry. Cards drawn and cards in the
discard have to become board or lore before the other clock runs out.

*Tradeoff:* digging early is often right. It just has a deadline, and the opponent's clock sets it.

### 17. A payoff only counts if it arrives before their clock does

*Sim test (Rust, 2026-12-10):* a combo layer that makes the bots finish Emerald/Ruby's wipe (Malicious, Mean, and
Scary into To Wither a Flower or Prince Phillip) and its Retro Evolution Device -> The Leviathan line. The lines now
happen (Leviathan up to once a game, wipes 0.2-0.6 a game) but win rate rose only 1.1 points on average (-0.7 to
+3.5): they land around turns 7-10, and against aggro the game is mostly decided by turn 6.

*Principle:* judge a combo by the turn it lands, not by how big it is. Against a fast clock, a smaller play now
often beats a wipe two turns later.

*Tradeoff:* against a slow deck the big payoff is usually worth the wait. The opponent's clock decides which.
(Refines 14 and 15.)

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

## KRISTON (2026-12-09): every principle weighed at the start of every turn

Hayden's rule: the bot should consider all of the principles at the beginning of every turn. `kriston` in
`lorcana/bots.py` is ZACH with `principles: 1.0` (`lorcana/principles.py`). At his first decision of each turn he
builds an assessment and writes it to the game log, for example:

```
T6 P0:   [principles] clocks me 8 / them 3 (rate 2 vs 5), initiative them (-0.42), posture defend, safe questers 0/2, top threats: Elinor - Renowned Diplomat 4.3, ...
```

| Principle | What the assessment computes | How it changes the move |
| --- | --- | --- |
| 1 initiative | board power (lore, strength, willpower left, ink), ours vs theirs | playing a character gets a small bonus, ending the turn with one castable a small charge (both bigger when they have the initiative) |
| 2 clocks | whole turns to 20 at each board's lore rate | sets the posture: race when our clock is no slower than theirs |
| 3 threat value | each character's lore x turns the game has left, plus its card and attack value | what a challenge removes or loses is counted in these units |
| 4 exchanges | each challenge simulated: their loss minus ours, plus the quest the attacker gives up | bonus = the exchange (x1.3 when defending) |
| 5 earn the quest | which questers survive the opponent's next turn, and how many of their characters could banish one | safe quest: bonus; unsafe quest when defending: charged the character's future lore, times the share of our questers they can actually reach (none when racing, in the flip window or on lethal) |
| 6 flip turn | defending, but every quester of ours is safe this turn | posture flip: safe quests get double, unsafe quests aren't charged |

The difference from STARSCREEN, which added the same ideas as evaluation terms and changed nothing: the bonus is
added to the search's scores after the human prior (1 lore = one close call), and the best principled challenge and
quest are always among the moves the search plays out. ZACH looks at only two candidates otherwise.

Same 200 seeds as the study 1 baseline (the sim is deterministic per seed, so each game is an exact counterfactual):

| Run | Win rate | vs ZACH on the same seeds |
| --- | --- | --- |
| KRISTON on Amethyst/Steel vs ZACH on Princess | 55.5% (first 76%, second 35%) | +7.5 ± 4.6 points; 23 games changed result (19 gained, 4 lost) |
| ZACH on Amethyst/Steel vs KRISTON on Princess | Princess 49.5% | -2.5 ± 4.9 points, no measurable change (10 gained, 15 lost) |

The principles help the deck that has to defend and plan its flip (Amethyst/Steel): KRISTON challenges a little more (1.11 vs 1.05 a turn) and quests
more once it is safe (0.96 vs 0.87). On the racing deck they change little: Princess was already questing at full
speed. So KRISTON stays a separate bot and ZACH is unchanged. A first version also charged risky quests while
racing; on Princess that stalled big boards (both sides at 13 lore a turn and nobody questing) and was dropped
(its runs are in `results/fundamentals/kriston-v1/`).

Next steps worth testing: more matchups (one matchup is one deck pair), and a stronger or weaker `principles` weight.

Files: `results/fundamentals/kriston-*` (`tools/paired_compare.py BASE NEW --seat N` prints the paired numbers). The runs were made while the bot was called `zachp`, so the game records still carry that name.

### KRISTON v2 (2026-12-10): the full doc

KRISTON and KRISTON-LITE now weigh every principle above at the start of every turn (`pv: 2` in
`lorcana/principles.py` and `rust/src/bot/principles.rs`): 1-6 as before, plus 7-17, Ink 1-2 and Mulligan 3, each as
a small nudge in lore units. `kriston-v1` and `kriston-lite-v1` keep the six-principle version. What each principle
does, and the runs: `results/kriston-v2/SUMMARY.md`.

Without search, vs CODY on the study 1 seeds (2,000 games a side): KRISTON-LITE v2 wins 50.1% on Amethyst/Steel and
63.5% on Princess, +1.7 and +1.6 points over v1 and +3.5 and +4.3 over MOOO (paired). Weighed heavily it gets worse
(weight 8: 40.8% and 57.8%), as v1 did. With search (Circle of Life vs Ruby/Amethyst) it changes nothing measurable.
Mulligan 1-2 as an override of the bot's own mulligan cost Princess 3.6 points and was left out.


### Shared principles for KRISTON and STARSCREEN (2026-12-10)

The parts that helped at every weight (Ink 1-2, 11's coverage bonus, 12's turn order, and the payoff-condition
check) are one module that KRISTON, KRISTON-LITE and STARSCREEN share: `rust/src/bot/core.rs`,
`lorcana/core_principles.py`. Every other bot is unchanged, and `-nocore` turns the module off. Without search it
adds about a point (KRISTON-LITE +0.9 / +1.1 vs CODY). With search it changes nothing measurable (KRISTON -1.0 ±1.5,
STARSCREEN -0.8 ±1.3). Details: `results/core-principles/SUMMARY.md`.

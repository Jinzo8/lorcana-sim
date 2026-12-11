# 16-bot double-elimination bracket: aggro vs control (seed 17)

One run, best of three, double elimination (`league_season --legs 0 --playoff 16 --best-of 3 --double --seed 17`,
entries `entries.json`, 78 games, 160 s on 4 cores). Full bracket: `run/standings.md`; games: `run/games.jsonl`.

**Champion: MOOO-FOCUS (`mooo+search:focus=true`, Amber/Steel)**, unbeaten (5-0 in series). It beat CODY in the
winners final 2-1 and again in the grand final 2-0, so no reset final was needed.

## Roster

- Aggro (8, odd seeds): the 8 strongest distinct configs on the Elo ladder (`results/ladder/LADDER.md`) after the
  four picked for control, seeded by rating and snaked over the three aggro lists: Amber/Steel 3, Princess 3,
  Emerald/Steel 2.
- Control (8, even seeds): ZACH, MATT, MOOO-SEARCH (the three best "on control" ladder ratings) and HUMAN+search
  (it did best on Circle of Life before), then four SEGHERs, one per control list. Only four lists are tagged
  control (`rust/src/bin/ladder.rs`): Circle of Life, Emerald/Amethyst, Emerald/Ruby Portugal and Emerald/Ruby Sky.
  Sky shares 50 of 60 cards with Portugal, so it is a second Emerald/Ruby build, not a new archetype (Emerald/Ruby
  Leviathan stays excluded). SEGHERs are unrated, so they take the bottom control seeds.
- Seeding interleaves the halves, so all 8 first-round matches are aggro v control.

## Final placings

| place | entry | bot | deck | half | series W-L | games W-L |
|---|---|---|---|---|---|---|
| 1 | MOOO-FOCUS | `mooo+search:focus=true` | Amber/Steel | aggro | 5-0 | 10-3 |
| 2 | CODY | `cody` | Amber/Steel | aggro | 4-2 | 9-6 |
| 3 | MOOO-TIE | `mooo+search:quest_cand=true,leaf_tie=0.05` | Emerald/Steel | aggro | 5-2 | 11-8 |
| 4 | MOOO-LEAFX | `mooo+search:leaf_expose=0.1,expose=0` | Emerald/Steel | aggro | 3-2 | 7-5 |
| 5-6 | MOOO-EXPOSE | `mooo+search:expose=0.01` | Amber/Steel | aggro | 2-2 | 6-6 |
| 5-6 | MOOO-NOEXPOSE | `mooo+search:expose=0` | Princess | aggro | 3-2 | 7-5 |
| 7-8 | HUMAN | `human+search` | Circle of Life | control | 2-2 | 6-5 |
| 7-8 | MATT | `matt` | Emerald/Amethyst | control | 2-2 | 6-5 |
| 9-12 | ZACH | `zach` | Emerald/Ruby Portugal | control | 1-2 | 3-5 |
| 9-12 | MOOO-FUND | `mooo+search:leaf_fund=0.05` | Princess | aggro | 1-2 | 4-4 |
| 9-12 | MOOO-NODEEP | `mooo+search-nodeep+cfg:mull_model=1` | Princess | aggro | 1-2 | 3-5 |
| 9-12 | SEGHER-EA | `segher` | Emerald/Amethyst | control | 1-2 | 3-5 |
| 13-16 | SEGHER-CIRCLE | `segher` | Circle of Life | control | 0-2 | 1-4 |
| 13-16 | SEGHER-ER | `segher` | Emerald/Ruby Portugal | control | 0-2 | 1-4 |
| 13-16 | SEGHER-SKY | `segher` | Emerald/Ruby Sky | control | 0-2 | 0-4 |
| 13-16 | MOOO-SEARCH | `mooo+search` | Emerald/Ruby Sky | control | 0-2 | 1-4 |

## Every series

| round | winner | loser | score |
|---|---|---|---|
| W1 | (1) CODY, A/S | (16) SEGHER-SKY, E/R Sky | 2-0 |
| W1 | (8) HUMAN, Circle | (9) MOOO-NOEXPOSE, Princess | 2-0 |
| W1 | (13) MOOO-EXPOSE, A/S | (4) MATT, E/A | 2-1 |
| W1 | (5) MOOO-TIE, E/S | (12) SEGHER-ER, E/R Portugal | 2-1 |
| W1 | (15) MOOO-NODEEP, Princess | (2) ZACH, E/R Portugal | 2-1 |
| W1 | (7) MOOO-LEAFX, E/S | (10) SEGHER-CIRCLE, Circle | 2-0 |
| W1 | (14) SEGHER-EA, E/A | (3) MOOO-FUND, Princess | 2-1 |
| W1 | (11) MOOO-FOCUS, A/S | (6) MOOO-SEARCH, E/R Sky | 2-1 |
| L1 | (9) MOOO-NOEXPOSE, Princess | (16) SEGHER-SKY, E/R Sky | 2-0 |
| L1 | (4) MATT, E/A | (12) SEGHER-ER, E/R Portugal | 2-0 |
| L1 | (2) ZACH, E/R Portugal | (10) SEGHER-CIRCLE, Circle | 2-1 |
| L1 | (3) MOOO-FUND, Princess | (6) MOOO-SEARCH, E/R Sky | 2-0 |
| W2 | (1) CODY, A/S | (8) HUMAN, Circle | 2-1 |
| W2 | (13) MOOO-EXPOSE, A/S | (5) MOOO-TIE, E/S | 2-1 |
| W2 | (7) MOOO-LEAFX, E/S | (15) MOOO-NODEEP, Princess | 2-0 |
| W2 | (11) MOOO-FOCUS, A/S | (14) SEGHER-EA, E/A | 2-1 |
| L2 | (9) MOOO-NOEXPOSE, Princess | (14) SEGHER-EA, E/A | 2-0 |
| L2 | (4) MATT, E/A | (15) MOOO-NODEEP, Princess | 2-1 |
| L2 | (5) MOOO-TIE, E/S | (2) ZACH, E/R Portugal | 2-0 |
| L2 | (8) HUMAN, Circle | (3) MOOO-FUND, Princess | 2-1 |
| W3 | (1) CODY, A/S | (13) MOOO-EXPOSE, A/S | 2-1 |
| W3 | (11) MOOO-FOCUS, A/S | (7) MOOO-LEAFX, E/S | 2-0 |
| L3 | (9) MOOO-NOEXPOSE, Princess | (4) MATT, E/A | 2-1 |
| L3 | (5) MOOO-TIE, E/S | (8) HUMAN, Circle | 2-1 |
| W final | (11) MOOO-FOCUS, A/S | (1) CODY, A/S | 2-1 |
| L4 | (7) MOOO-LEAFX, E/S | (9) MOOO-NOEXPOSE, Princess | 2-1 |
| L4 | (5) MOOO-TIE, E/S | (13) MOOO-EXPOSE, A/S | 2-1 |
| L5 | (5) MOOO-TIE, E/S | (7) MOOO-LEAFX, E/S | 2-1 |
| L final | (1) CODY, A/S | (5) MOOO-TIE, E/S | 2-0 |
| Grand final | (11) MOOO-FOCUS, A/S | (1) CODY, A/S | 2-0 |

## Control against aggro

- Series: control won 4 of 18 against aggro (HUMAN twice, MATT once, SEGHER-EA once). Games: 16-31 (34%).
- First round (all aggro v control): control won 2 of 8. The last control entries (HUMAN, MATT) went out in losers
  round 3; the top 6 are all aggro, and both finalists are on Amber/Steel.
- SEGHERs went 1-8 in series (3-16 in games); SEGHER-EA beating MOOO-FUND (Princess) was their only win. Three of
  the four SEGHERs went out without a series win, two of them beaten by other control bots in losers round 1.
- Emerald/Ruby (Portugal and Sky, four entries) won 1 series of 8, ZACH over SEGHER-CIRCLE.
- Going first won 55 of 78 games (71%).

Caveat: one best-of-three bracket is mostly deck and luck. In the earlier knockout follow-up
(`results/tourney16/answers.md`) only 6 of 15 series went to the side that won swapped-deck replays. The 34% game
rate for control is in line with the sim's known control-vs-aggro gap (~20-38% depending on pilot), not new evidence.

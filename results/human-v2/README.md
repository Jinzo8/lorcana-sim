# Human move model v2 (2026-12-09)

Goal (Hayden, point 3): the AI should play more like a person, so that later it can improve by playing itself
(AlphaGo's order: imitate people first, then self-play). This round makes the imitation part stronger.

## The model

`lorcana/humannet.py`, fitted by `tools/human_policy2.py` on the same 1,044 S14 duels.ink games as the v1 net
(`tools/human_policy.py`). Same positions (main phase, non-ink, mover's hand known, human move legal in the sim),
same held-out 10% of games. Epochs are now picked on a separate 10% of games, so the held-out score is clean.

What v1 sees per move: kind, card, challenged card, one-step greedy gain (linear). What v2 adds:
- 37 move features: cost and ink left, spends all ink, biggest castable card, another card still castable after
  it, card type / song, lore / strength / willpower, copies in hand, quest for the win, questing into a
  counter-attack, challenge outcomes (defender banished, attacker banished, defender lore / cost / damaged),
  unspent ink when passing, the gain's gap to and rank among the moves, ready characters left;
- a card vocabulary from the training games (409 cards; v1's came from our deck lists, so most cards in other
  players' decks were "unknown");
- one hidden layer (32 tanh units) over [move features, position, kind].

## Picks the human's move (2,301 held-out positions, 6.0 legal moves on average)

| Model | Top-1 | Top-3 |
| --- | --- | --- |
| Greedy one-step pick | 49.1% | |
| v1 net (shipped `lorcana/data/human_policy.json`) | 53.4% | 88.6% |
| v2, linear (no hidden layer) | 56.6% | 90.4% |
| **v2 (`lorcana/data/human_policy2.json`)** | **58.0%** | **91.3%** |
| v2, 64 hidden units | 59.0% | 90.5% |
| v2 rules-only, no greedy gain (`human_policy2_nogain.json`, for search AIs) | 56.7% | 90.7% |

About ±1 point (one standard error). By the human's move (v2): end turn 61%, play 64%, quest 57%, challenge 42%,
sing 40%, activated abilities 45%.

## Inside the look-ahead AI (`tools/ai_agreement.py --policy-holdout --limit 800`)

658 positions from the held-out games (ink decisions included, judged by the same ink model in every row), same
positions for every row. "Gained / lost" counts positions vs today's default.

| AI | Same move as the human | Gained / lost vs default |
| --- | --- | --- |
| Greedy | 50.2% | |
| Look-ahead, `human_prior` 2 with v1 net (today's default) | 53.8% | |
| Look-ahead, `human_prior` 2 with v2 net | **56.5%** | 43 / 25 |
| Look-ahead, `human_prior` 4 with v2 net | 57.0% | 54 / 33 |
| Look-ahead, `human_prior` 4 + `human_k` 2 with v2 net | 57.3% | 58 / 35 |
| Look-ahead, `human_prior` 4 + `human_k` 2 with v1 net | 53.0% | |
| v2 net alone, no search (`HumanPolicy`) | 57.0% | 80 / 59 |

So swapping the net raises agreement by about 3 points; a bigger prior or extra human candidates add little more.

## Strength

- v2 net alone (`'{"ai": "human"}'` in `h2h_all.py`, no search): **42.0% ± 4.7 vs greedy** (400 paired games).
  It plays like people move by move but has no plan, so it is a prior and a fast self-play opponent, not a player.
- Look-ahead with the v2 net vs today's default: **50.7% ± 2.6 over 720 paired games** (every deck pairing and mirror),
  SPRT [-3, 0] accepted "no loss" (`h2h-v2prior-vs-default.txt`). So the v2 net is now the look-ahead's default
  (`human_policy="data/human_policy2.json"`; pass `"data/human_policy.json"` for the old one).

## How to use

```
python tools/human_policy2.py --data data/human --rows data/human/rows2.pkl.gz            # refit (needs data/human)
python h2h_all.py '{"kw":{"human_policy":"data/human_policy2.json"}}' optimus --sprt=-3,0  # look-ahead with v2
python h2h_all.py human greedy                                                             # the net alone
python tools/ai_agreement.py --policy-holdout --policy human --limit 800 --jobs 4          # agreement
```
`lorcana.ai.human_logp(pol, path, g, p, acts)` reads either net version; `HumanPolicy(temp=1.0)` samples moves
instead of taking the top one, for varied self-play games.

## Next steps (human-likeness half; the self-play half is its own thread)

1. **More games.** Only 1,044 of the 5,990 replays on Hayden's PC are in `data/human`. Re-running
   `tools/human_games.py` over all of them gives ~6x the positions; behaviour cloning usually gains a few points
   from that alone.
2. **Strong players only / rating input.** `games.jsonl` has ratings; fit on 1,900+ games, or add the rating as an
   input, so the model imitates good play rather than average play.
3. **Turn-level agreement.** About 20 points of the look-ahead's misses are move order (it makes the human's move
   later in the turn). Score whole turns as a set of moves, so the metric tracks plan, not sequence.
4. **Hand to self-play.** Use the v2 net (or the rules-only one) as the starting move prior for the self-play loop
   (AlphaGo SL policy -> RL), and `HumanPolicy(temp=1)` as a human-like sparring partner in the league.

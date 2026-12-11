# Where the bot's extra quests go (all batches)

Over 1,888 complete spectated turns the bot quests 2,063 times and the humans 1,768. Challenges are level
(919 vs 951), and so is the lore of the characters each side quests with (1.20 on average). duels.ink logs the
singers of a sung song (`singers` on the play), which the importer used to drop. It now keeps them on the action
(`singers`, `singer_names`), and `tools/spectate_holdback.py` sorts every character the bot quested with by what the
human did with it instead, using the next turn's snapshot:

| 1,042 characters the bot quested with | share | exposed to a free kill |
| --- | --- | --- |
| human quested too | 63% | 46% |
| human challenged with it | 11% | 46% |
| **stayed ready (a real hold-back)** | **9%** | **59%** |
| human sang a song with it | 6% | 57% |
| exerted with no logged move (an effect) | 5% | 50% |
| left play that turn (shifted onto, bounced, banished) | 3% | 56% |
| moved it to a location | 2% | 50% |
| used its ability | 2% | 25% |

- Only 9% of the bot's quests are characters a human kept home. Those are more exposed (59% vs 46%), and most are
  1-lore characters while the human is ahead. That is the free-kill caution the `expose` work measured: on by
  default at 0.01, with no gain at heavier weights or as a leaf term (PR 211, PR 217).
- The rest of the "extra" quests are characters humans spent another way. In the replay the bot often has spare
  ink, because its hand is only the cards the human used, so it pays for a song and quests with the singer.
- So it isn't one big hole. There's no new weight to try here until the bots can be rated against human-like
  opponents.

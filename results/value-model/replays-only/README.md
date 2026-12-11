# Value model trained on replays only (2026-12-11)

Hayden: drop the 80k bot games from value-model training (rules-only bots ~1436 vs ~1800 with search) and use only
real replays; add bot games back once the bots are better. All of 2026-12-11's generated datasets are also kept out.

Data: the same valuedata dump of 8,456 duels.ink replays the previous model used (669k positions, 493k training;
test = newest 1,263 games, val = the 846 before them). Read with `--zones-like` the shipped model (10 zones).

## Overfitting
At the default size (h1 128, h2 64, k 32) the replays alone overfit within a fifth of an epoch (val loss 0.596 then
up). Smaller nets and stronger weight decay help. Held-out replays (log loss / accuracy):

| Variant | Settings | Test replays |
|---|---|---|
| a | default size, l2-card 1e-3 | 0.571 / 67.1% |
| b | h1 32, h2 16, k 8, l2 1e-4, l2-card 1e-2, lr 5e-4 | 0.557 / 68.6% |
| c | h1 64, h2 32, k 16, l2 1e-3, l2-card 1e-2, lr 1e-3, min-count 100 | 0.562 / 68.5% |
| **d (shipped)** | h1 128, h2 64, k 32, l2 1e-3, l2-card 3e-2, lr 3e-4, min-count 100 | **0.557 / 68.9%** |
| e | h1 16, h2 8, k 4, l2 1e-3, l2-card 3e-2, lr 5e-4, min-count 100 | 0.561 / 68.6% |
| previous (replays + bot games) | | 0.553 / 69.6% |

So on predicting replay outcomes the replays-only model is slightly worse (the bot games did add some signal).

    python tools/value_train.py data/value/human --zones-like rust/data/value_model_botmix.json --epochs 30 \
        --checks 20 --patience 10 --h1 128 --h2 64 --k 32 --l2 1e-3 --l2-card 3e-2 --lr 3e-4 --min-count 100 \
        --out rust/data/value_model.json --report results/value-model/replays-only/report.json

## In play (`league_h2h.jsonl`)
`mooo+search:leaf=value@<replays-only>` vs `mooo+search` (previous model), proven deck pool, seeds 120000-120599,
each deal played twice with seats swapped (two league runs with the bot order flipped), 1,200 games:

**Replays-only won 625 / 1,200 = 52.1% (95% +-2.8).** Of 600 paired deals, replays-only won both seats 87 times,
the previous model 62 times (sign test p ~ 0.04), 451 split. At least as strong, so it replaced the shipped model.

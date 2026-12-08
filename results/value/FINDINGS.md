# Value network for Megatron (2026-12-08)

Net: lorcana/value_net.json, 52 inputs -> 64 -> 32 -> win chance, trained on 40,000 greedy games (15% random
moves) and 160 Optimus self-play games, deck pairs half from the newest decks. Held-out games: predicts the
winner 82.1% of the time (log loss 0.376); Megatron's old lore formula 74.5% (0.515). On Optimus games
only: 83.0% vs 69.9%.

Benchmarks (newest decks: princess-aggro-worlds, emerald-ruby-worlds, emerald-amethyst-red, mirrors included,
blocks of 4 games with shared seeds; stopped early at Hayden's request):

| A | B | games | A wins | 95% CI |
|---|---|---|---|---|
| Megatron + value net (vmix 0.5) | old Megatron | 120 | 56.7% | 47.8-65.5 |
| Megatron + value net | Optimus | 120 | 61.7% | 53.0-70.4 |
| old Megatron | Optimus | 98 (of 120) | 62.2% | ~52-72 |

Per deck vs old Megatron: princess-aggro 67.5%, emerald-amethyst-red 62.5%, emerald-ruby 40.0% (40 games each).

Reading: a likely but not yet proven gain over old Megatron (the interval still includes 50%), and no
measurable gain against Optimus, which old Megatron already beats on these decks. Hayden chose to turn it
on by default anyway: MCTSPolicy() now uses the net; MCTSPolicy(value=None) is the old Megatron.

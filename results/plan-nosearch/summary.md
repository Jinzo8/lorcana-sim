# Goal planning without search: seed-paired A/B (500 deals, seed 800000)

Win rate of the deck's own bot in seat 0 against the plain bot of the other deck, same deals in every arm.

| arm | games | win % | vs its control (paired) |
|---|---|---|---|
| plain | 500 | 49.4 | |
| argmax | 500 | 46.2 | vs plain: -3.2 ± 3.9 (95%), n=500 |
| plan | 500 | 48.4 | vs argmax: +2.2 ± 2.9 (95%), n=500 |
| tpctrl | 500 | 50.4 | vs plain: +1.0 ± 2.0 (95%), n=500 |
| tpplan | 500 | 49.2 | vs tpctrl: -1.2 ± 2.7 (95%), n=500 |

Per deck (seat 0), win %:

| deck | bot | plain | argmax | plan | tpctrl | tpplan |
|---|---|---|---|---|---|---|
| detectives-worlds | mooo | 69.4 (85) | 54.1 (85) | 55.3 (85) | 72.9 (85) | 65.9 (85) |
| emerald-amethyst-red | kriston | 34.1 (85) | 28.2 (85) | 35.3 (85) | 34.1 (85) | 35.3 (85) |
| amethyst-ruby | mooo | 16.5 (85) | 17.6 (85) | 18.8 (85) | 16.5 (85) | 17.6 (85) |
| amethyst-steel-ccq | mooo | 42.4 (85) | 47.1 (85) | 47.1 (85) | 41.2 (85) | 42.4 (85) |
| princess-aggro-worlds | cody | 70.0 (80) | 67.5 (80) | 70.0 (80) | 71.2 (80) | 71.2 (80) |
| amber-steel-worlds | matt | 66.2 (80) | 65.0 (80) | 66.2 (80) | 68.8 (80) | 65.0 (80) |

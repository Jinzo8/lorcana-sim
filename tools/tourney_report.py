"""Summarise a 16-bot knockout tournament: swapped-deck replays (bot or deck?) and title odds over seeds.

  python tools/tourney_report.py results/tourney16
"""
import json, sys, glob, os
from collections import defaultdict

root = sys.argv[1]
ent = {e['name']: e for e in json.load(open(f'{root}/entries.json'))}
short = lambda d: {'amber-steel-worlds': 'Amber/Steel', 'circle-of-life-worlds': 'Circle', 'detectives-worlds': 'Detectives',
                   'princess-aggro-worlds': 'Princess', 'emerald-amethyst-red': 'Em/Amethyst', 'amethyst-steel-ccq': 'Amethyst/Steel',
                   'amethyst-ruby-glasgow': 'Amethyst/Ruby', 'emerald-steel-mexico': 'Em/Steel', 'amber-amethyst-glasgow': 'Amber/Amethyst',
                   'emerald-ruby-portugal': 'Em/Ruby'}.get(d, d)
# series winners in the main run
games = [json.loads(l) for l in open(f'{root}/run/games.jsonl') if l.strip()]
series = {}
for g in games:
    k = (g['stage'], g['a'], g['b'])
    s = series.setdefault(k, [0, 0])
    s[0] += g['w']; s[1] += 1 - g['w']
sw = defaultdict(lambda: [0.0, 0, 0.0, 0])  # a's score own decks, n, swapped, n
for l in open(f'{root}/swap.jsonl'):
    r = json.loads(l)
    x = sw[(r['a'], r['b'])]
    if r['swapped']:
        x[2] += r['w']; x[3] += 1
    else:
        x[0] += r['w']; x[1] += 1
print('## Bot or deck? Each match replayed 10 games on its own decks and 10 with the decks swapped\n')
print('| round | winner (deck) | loser (deck) | series | winner, own decks | winner, decks swapped | winner, all 20 | verdict |')
print('|---|---|---|---|---|---|---|---|')
tally = defaultdict(int)
for (stage, a, b), (wa, wb) in series.items():
    win, lose = (a, b) if wa > wb else (b, a)
    x = sw.get((a, b)) or sw.get((b, a))
    flip = (a, b) not in sw
    own = x[0] / x[1]; swp = x[2] / x[3]
    if (win == a) == flip:  # stored from the other side
        own, swp = 1 - own, 1 - swp
    if own >= 0.6 and swp >= 0.6: v = 'bot'
    elif own >= 0.6 and swp <= 0.4: v = 'deck'
    elif own <= 0.4 and swp <= 0.4: v = 'luck: loser is the better bot'
    elif own <= 0.4 and swp >= 0.6: v = 'luck: loser had the better deck'
    else: v = 'close'
    tally[v] += 1
    print(f"| {stage} | {win} ({short(ent[win]['deck'])}) | {lose} ({short(ent[lose]['deck'])}) | {max(wa,wb):.0f}-{min(wa,wb):.0f} | {own*100:.0f}% | {swp*100:.0f}% | {(own+swp)*50:.0f}% | {v} |")
print('\nVerdicts:', dict(tally))
# title odds over all runs
runs = [f'{root}/run'] + sorted(glob.glob(f'{root}/seeds/*'))
others = [p for p in glob.glob(f'{root}-seed6') if os.path.isdir(p)]
runs += others
reach = defaultdict(lambda: defaultdict(int))
for r in runs:
    gs = [json.loads(l) for l in open(f'{r}/games.jsonl') if l.strip()]
    for stage in ['quarterfinal', 'semifinal', 'final']:
        for g in gs:
            if g['stage'] == stage:
                reach[g['a']][stage] += 0; reach[g['b']][stage] += 0
        names = {n for g in gs if g['stage'] == stage for n in (g['a'], g['b'])}
        for n in names: reach[n][stage] += 1
    fin = [g for g in gs if g['stage'] == 'final']
    s = defaultdict(float)
    for g in fin:
        s[g['a']] += g['w']; s[g['b']] += 1 - g['w']
    reach[max(s, key=s.get)]['title'] += 1
print(f'\n## Over {len(runs)} brackets (seeds 16, 6, 101-106)\n')
print('| seed | bot | deck | titles | finals | semis | quarters |\n|---|---|---|---|---|---|---|')
for i, (n, e) in enumerate(ent.items(), 1):
    r = reach[n]
    print(f"| {i} | {n} | {short(e['deck'])} | {r['title']} | {r['final']} | {r['semifinal']} | {r['quarterfinal']} |")

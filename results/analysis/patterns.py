import sys, json, multiprocessing as mp, collections
import os; sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
from lorcana.engine import Game
from lorcana.ai import LookaheadPolicy
from lorcana.decks import DECKS
KW = dict(all_challenges=True, top_k=6, samples=4)
def one(i):
    g = Game([DECKS['porfiry'], DECKS['circle-of-life-worlds']], [LookaheadPolicy(i*31+1, **KW), LookaheadPolicy(i*31+2, **KW)], seed=900000+i, first=i % 2, log=True)
    w = g.play_game()
    ev = collections.Counter(); first_turn = {}; seq = {}
    for l in g.log_lines:
        t = int(l.split(' ')[0][1:]); who = l.split(' ')[1][1]
        body = l.split(': ', 1)[1]
        keys = []
        if who == '1':
            if 'Prince Phillip' in body and ('plays' in body or 'from discard' in body): keys.append('phillip_enters')
            if 'from discard for free' in body and 'P1 plays' in body: keys.append('circle_reanimate')
            if body.startswith('sings Circle') or body.startswith('plays Circle'): keys.append('circle_cast')
            if 'Malicious' in body and (body.startswith('sings') or body.startswith('plays')): keys.append('malicious')
            if 'Wither' in body and (body.startswith('sings') or body.startswith('plays')): keys.append('wither')
            if 'Milo Thatch' in body and body.startswith('plays'): keys.append('milo')
            if 'Chernabog' in body and body.startswith('plays'): keys.append('chernabog')
            if 'Don Karnage' in body and body.startswith('plays'): keys.append('karnage')
        else:
            if 'Gaston' in body and body.startswith('plays'): keys.append('gaston')
            if 'Lead Detective' in body and (body.startswith('plays') or body.startswith('shifts')): keys.append('lead_det')
        if who == '1' and (body.startswith('sings') or body.startswith('plays') or 'from discard for free' in body):
            tag = 'MMS' if 'Malicious' in body else 'W' if 'Wither' in body else 'PH' if 'Prince Phillip' in body else None
            if tag:
                seq.setdefault(t, []).append(tag)
        if who == '1' and body.startswith('inks') and any(x in body for x in ('Malicious','Circle of Life','Prince Phillip','Wither')):
            keys.append('ink_combo_piece')
        if body.endswith('is banished'):
            keys.append(f'banished_on_P{who}_turn')
        for k in keys:
            ev[k] += 1
            first_turn.setdefault(k, (t + 1) // 2)
    for t, tags in seq.items():
        if 'MMS' in tags and 'W' in tags[tags.index('MMS'):]: ev['combo_mms_wither'] += 1
        if 'PH' in tags and any(x in tags[:tags.index('PH')] for x in ('MMS', 'W')): ev['combo_damage_phillip'] += 1
    # P0 banished on P1 turn = Porfiry characters removed by E/A
    return dict(winner=w, first=g.first, turns=g.turn, lore=[g.players[0].lore, g.players[1].lore], ev=dict(ev), ft=first_turn)
if __name__ == '__main__':
    n = int(sys.argv[1])
    with mp.Pool(4) as p:
        res = p.map(one, range(n), chunksize=2)
    json.dump(res, open('patterns-sample.json', 'w'))
    print('done', len(res))

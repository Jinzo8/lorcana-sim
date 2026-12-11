"""Opening hands from duels.ink replays: what was dealt, what was sent back, who won.

    python tools/duels_openers.py data/replays openers.jsonl [seconds budget]   (resumable: re-run to continue)

One JSON line per replay: perspective player `me`, `winner`, `first`, `deck` (decklist), dealt `hand`, `back`
(cards sent back), `drew`, `opp_mull` (how many the opponent sent back), and `ev` (each [round, 1 = me / 2 = opponent,
log type, card ids, cost] for inks and plays). The replay logs carry INITIAL_HAND and MULLIGAN entries; their
turnNumber counts rounds. Read by tools/mull_human.py.
"""
import gzip, json, os, sys, time

root = sys.argv[1]; out = sys.argv[2]; budget = float(sys.argv[3]) if len(sys.argv) > 3 else 1e9
done = set()
if os.path.exists(out):
    for l in open(out):
        try: done.add(json.loads(l)['file'])
        except Exception: pass
files = sorted(os.path.join(dp, f) for dp, _, fs in os.walk(root) for f in fs if f.endswith('.replay.gz'))
t0 = time.time(); n = 0
with open(out, 'a') as fo:
    for path in files:
        rel = os.path.relpath(path, root)
        if rel in done: continue
        if time.time() - t0 > budget: break
        try:
            d = json.load(gzip.open(path))
        except Exception as e:
            fo.write(json.dumps({'file': rel, 'err': str(e)[:100]}) + '\n'); continue
        me = d.get('perspective'); b = d.get('baseSnapshot') or {}
        rec = {'file': rel, 'id': d.get('gameId'), 'me': me, 'winner': d.get('winner'), 'why': d.get('victoryReason'),
               'turns': d.get('turnCount'), 'deck': d.get('decklist'), 'created': d.get('createdAt'),
               'pg': d.get('fromPlayground'), 'names': d.get('playerNames')}
        first = None
        for f in d.get('frames', [])[:4]:
            for op in f.get('patch', []):
                if op.get('path') == '/firstPlayer': first = op.get('value')
        rec['first'] = first if first is not None else b.get('firstPlayer')
        ev = []
        for l in d.get('logs', []):
            t = l.get('type'); refs = [c.get('id') for c in (l.get('cardRefs') or [])]
            if t == 'INITIAL_HAND' and l.get('player') == me:
                rec['hand'] = refs
            elif t == 'MULLIGAN':
                if l.get('player') == me:
                    k = (l.get('data') or {}).get('mulliganCount')
                    if k is None:
                        try: k = int(l['message'].split('mulliganed ')[1].split(' ')[0])
                        except Exception: k = None
                    rec['back'] = refs[:k] if k is not None else refs
                    rec['drew'] = refs[k:] if k is not None else []
                else:
                    rec['opp_mull'] = (l.get('data') or {}).get('mulliganCount')
            elif t in ('CARD_INKED', 'CARD_PLAYED', 'CARD_PUT_INTO_INKWELL', 'SONG_SUNG', 'CARD_DRAWN') or (t or '').startswith('CHARACTER_'):
                ev.append([l.get('turnNumber'), 1 if l.get('player') == me else 2, t, refs[:2], (l.get('data') or {}).get('cardCost')])
        if 'hand' in rec and 'back' not in rec:
            rec['back'] = []; rec['drew'] = []
        rec['ev'] = ev
        fo.write(json.dumps(rec) + '\n'); n += 1
print('wrote', n, 'done before', len(done), 'total files', len(files), 'secs', round(time.time() - t0))

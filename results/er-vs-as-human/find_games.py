import json,sys,collections,os
sys.path.insert(0,'tools'); sys.path.insert(0,'.')
import spectate_control as sc
for d in sys.argv[1:]:
    for l in open(d+'/games.jsonl'):
        g=json.loads(l)
        ps=g['players']; labs=[]
        for p in ps:
            ds={sc.canon(x) for x in p['deck_seen'] if x in sc.CARDS}
            cols=collections.Counter(col for x in ds for col in sc.CARDS[x]['colors'])
            labs.append("/".join(sorted(k for k,_ in cols.most_common(2))))
        s=set(labs)
        if any('emerald/ruby'==x for x in labs):
            print(os.path.basename(d),g['game_id'][:12],labs,'first',g['first'],'win',g['winner'],g['turns'],g['quality']['complete'],len(ps[0]['deck_seen']),len(ps[1]['deck_seen']))

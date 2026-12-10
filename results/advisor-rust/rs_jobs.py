import json, sys, os
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT); sys.path.insert(0, os.path.join(ROOT, "tools"))
os.chdir(ROOT)
import bot_league as BL
bot, games, seed = sys.argv[1], int(sys.argv[2]), int(sys.argv[3])
for i, j in enumerate(BL.jobs([bot, "mooo-v4"], games, seed, [])):
    d = BL.rust_job(j); d["id"] = i; d["meta"] = {"k": j[3], "block": j[2], "decks": list(j[4])}
    print(json.dumps(d))

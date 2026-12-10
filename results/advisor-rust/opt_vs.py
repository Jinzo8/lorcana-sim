"""Python Optimus (overlay settings) vs Python MOOO (= Rust mooo-v4), bot_league duplicate format."""
import json, sys, os, time
from multiprocessing import Pool
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT); sys.path.insert(0, os.path.join(ROOT, "tools"))
os.chdir(ROOT)
import bot_league as BL
OPT = json.dumps({"ai": "optimus", "kw": {"top_k": 6, "samples": 6, "all_challenges": True}})
def run(j):
    t = time.time(); r = BL.play(j); r["secs"] = round(time.time() - t, 1); r["bots"] = ["optimus" if b == OPT else b for b in r["bots"]]; return r
if __name__ == "__main__":
    games, seed, out, procs = int(sys.argv[1]), int(sys.argv[2]), sys.argv[3], int(sys.argv[4])
    js = BL.jobs([OPT, "mooo"], games, seed, [])
    with Pool(procs) as p, open(out, "w") as f:
        for r in p.imap_unordered(run, js):
            f.write(json.dumps(r) + "\n"); f.flush()

"""Expert iteration (phase 4): the champion plays itself, the nets are retrained on its games, and the new
nets replace the old only if the AI using them beats the champion in a sequential paired test.

    python tools/expert_iter.py --gens 3 --games 300           # resumable: state in results/expert/STATE.json

Each generation:
1. data: `tools/gen_data.py --ai optimus` with the champion's nets, `--games` games (resumable parts);
2. train: value and policy nets on all generations' data so far (plus the greedy data in --base-data);
3. gate: `h2h_all.py CHALLENGER CHAMPION --sprt 0,3 --games --gate-games`; the challenger is the champion's
   config with the new nets; accepted -> it becomes the champion, rejected -> the data is kept and the next
   generation trains on more of it;
4. the champion is added to the league (tools/league.py) so later generations are also rated against it.

The loop only changes files under results/expert/ (configs, nets, logs); promote a champion to the defaults
by hand after checking it.
"""
import argparse, json, os, subprocess, sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DIR = os.path.join(ROOT, "results", "expert")
STATE = os.path.join(DIR, "STATE.json")


def run(cmd, log):
    print("$ " + " ".join(cmd), flush=True)
    with open(log, "a") as f:
        p = subprocess.run(cmd, cwd=ROOT, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
        f.write(p.stdout)
    print(p.stdout[-1500:], flush=True)
    if p.returncode:
        raise SystemExit(f"failed: {' '.join(cmd)}")
    return p.stdout


def load_state(A):
    if os.path.exists(STATE):
        with open(STATE) as f:
            return json.load(f)
    return {"gen": 0, "champion": json.loads(A.start), "history": []}


def save_state(s):
    os.makedirs(DIR, exist_ok=True)
    with open(STATE + ".tmp", "w") as f:
        json.dump(s, f, indent=1)
    os.replace(STATE + ".tmp", STATE)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--gens", type=int, default=3)
    ap.add_argument("--games", type=int, default=300, help="self-play games per generation")
    ap.add_argument("--gate-games", type=int, default=2000, help="cap on gate games (SPRT usually stops earlier)")
    ap.add_argument("--start", default='{"kw": {}, "w": {}}', help="starting champion config")
    ap.add_argument("--base-data", nargs="*", default=[], help="extra data dirs always used (e.g. greedy games)")
    ap.add_argument("--blend", type=float, default=0.5, help="value_blend for the challenger")
    A = ap.parse_args()
    s = load_state(A)
    py = sys.executable
    while s["gen"] < A.gens:
        g = s["gen"] + 1
        gdir = os.path.join(DIR, f"gen{g:02d}")
        os.makedirs(gdir, exist_ok=True)
        log = os.path.join(gdir, "log.txt")
        data = os.path.join(gdir, "data")
        # 1. self-play data with the champion (its config, nets included)
        run([py, "tools/gen_data.py", "--ai", "optimus", "--games", str(A.games), "--seed", str(700000 + 10000 * g),
             "--config", json.dumps(s["champion"]), "--out", data], log)
        dirs = A.base_data + [os.path.join(DIR, f"gen{k:02d}", "data") for k in range(1, g + 1)]
        vpath, ppath = os.path.join(gdir, "value_net.json"), os.path.join(gdir, "policy_net.json")
        if not os.path.exists(vpath):
            run([py, "tools/train_nets.py", "value", *dirs, "--out", vpath], log)
        if not os.path.exists(ppath):
            run([py, "tools/train_nets.py", "policy", *dirs, "--out", ppath], log)
        champ = s["champion"]
        chal = json.loads(json.dumps(champ))
        chal.setdefault("w", {}).update({"value_blend": A.blend, "value_file": vpath})
        chal.setdefault("kw", {})["policy_file"] = ppath
        out = run([py, "h2h_all.py", json.dumps(chal), json.dumps(champ), "--sprt", "0,3",
                   "--games", str(A.gate_games), "--seed", str(900000 + 10000 * g),
                   "--out", os.path.join(gdir, "gate.jsonl")], log)
        accepted = "SPRT" in out and ": accept" in out
        s["history"].append({"gen": g, "challenger": chal, "accepted": accepted})
        if accepted:
            s["champion"] = chal
            run([py, "tools/league.py", "add", f"expert-gen{g:02d}", json.dumps(chal)], log)
        s["gen"] = g
        save_state(s)
        print(f"generation {g}: {'accepted' if accepted else 'rejected'}", flush=True)


if __name__ == "__main__":
    main()

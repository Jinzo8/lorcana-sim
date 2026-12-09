"""Offline check for tools/alphazero.py --qmix: fine-tune the baseline value net on self-play decisions with target
(1 - qmix) * who won + qmix * root search value, and score it on held-out games against who won.

    python tools/az_qmix_check.py az3/gen_1/selfplay.jsonl          # any self-play file whose rows have "q" and card features
"""
import sys, os, json, random, math
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import numpy as np
from lorcana.nets import ValueNet
rows = [json.loads(l) for l in open(sys.argv[1])]
games = sorted({r["game"] for r in rows}); random.Random(7).shuffle(games)
n = len(games); te = set(games[: n // 5]); va = set(games[n // 5: n // 5 + n // 10]); trg = [x for x in games if x not in te and x not in va]
def side(rs, qmix):
    out = []
    for r in rs:
        y = (1 - qmix) * r["y"] + qmix * r["q"]
        out += [(r["vd"], r["vs"], y), (r["vdo"], r["vso"], 1 - y)]
    return [d for d, _, _ in out], [s for _, s, _ in out], [y for _, _, y in out]
T = side([r for r in rows if r["game"] in te], 0); V = side([r for r in rows if r["game"] in va], 0)
base = json.load(open("results/baseline/value.json"))
q = np.clip([r["q"] for r in rows if r["game"] in te], 1e-4, 1 - 1e-4); yq = np.array([r["y"] for r in rows if r["game"] in te])
print(f"games: {len(trg)} train, {len(va)} val, {len(te)} test; test positions {len(T[2])}")
print(f"root value q as a predictor on test: log loss {-np.mean(yq*np.log(q)+(1-yq)*np.log(1-q)):.4f}, acc {np.mean((q>0.5)==(yq>0.5)):.3f}")
b = ValueNet.from_json(base); print(f"starting net: test log loss {b.log_loss(*T):.4f}, acc {b.accuracy(*T):.3f}")
for ng in [len(trg) // 4, len(trg)]:
    sub = set(trg[:ng])
    for qmix in [0.0, 0.25, 0.5, 0.75, 1.0]:
        res = []
        for seed in (0, 1):
            net = ValueNet.from_json(json.load(open("results/baseline/value.json")))
            net.fit(*side([r for r in rows if r["game"] in sub], qmix), epochs=8, lr=float(sys.argv[2]) if len(sys.argv) > 2 else 2e-4,
                    val=V, keep_norm=True, seed=seed, log=lambda m: None)
            res.append((net.log_loss(*T), net.accuracy(*T)))
        ll = np.mean([x for x, _ in res]); ac = np.mean([y for _, y in res])
        print(f"train games {ng:4d}  qmix {qmix:.2f}: test log loss {ll:.4f}, acc {ac:.3f}", flush=True)

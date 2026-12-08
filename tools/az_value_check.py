"""Try value-net fine-tuning learning rates on an existing self-play run, without changing it.

  python tools/az_value_check.py az --gen 5 --lrs 1e-3,5e-4,2e-4,1e-4
Trains from that generation's starting best value net on the same window of games the loop used, and prints
the held-out log loss per epoch for each learning rate. Writes nothing.
"""
import argparse, json, os, sys, tempfile
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from tools.alphazero import load_rows, train_value  # noqa: E402

ap = argparse.ArgumentParser()
ap.add_argument("out"); ap.add_argument("--gen", type=int, required=True)
ap.add_argument("--lrs", default="1e-3,5e-4,2e-4,1e-4"); ap.add_argument("--window", type=int, default=3)
ap.add_argument("--base", help="starting value net (default: the best before that generation, from state.json history)")
ap.add_argument("--epochs", type=int, default=8); ap.add_argument("--l2", type=float, default=1e-5)
ap.add_argument("--seed", type=int, default=1)
a = ap.parse_args()
base = a.base
if not base:
    st = json.load(open(os.path.join(a.out, "state.json")))
    kept = [h["gen"] for h in st["history"] if h["kept"] and h["gen"] < a.gen]
    base = os.path.join(a.out, f"gen_{kept[-1]}", "value.json") if kept else os.path.join(
        os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "lorcana", "value_net.json")
paths = [os.path.join(a.out, f"gen_{k}", "selfplay.jsonl") for k in range(max(1, a.gen - a.window + 1), a.gen + 1)]
rows = load_rows(paths)
print(f"base {base}; {len(rows)} decisions from {paths}")
for lr in a.lrs.split(","):
    a.vlr = float(lr)
    print(f"--- lr {lr}")
    with tempfile.TemporaryDirectory() as d:
        b, af = train_value(rows, base, os.path.join(d, "v.json"), a)
    print(f"lr {lr}: held-out log loss {b[0]:.4f} -> {af[0]:.4f}, acc {100*b[1]:.1f}% -> {100*af[1]:.1f}%")

"""Train the phase 3 nets on tools/gen_data.py output.

    python tools/train_nets.py value  data/greedy data/optimus --out lorcana/value_net_cards.json
    python tools/train_nets.py policy data/optimus --out lorcana/policy_net.json
    python tools/train_nets.py policy data/optimus --no-gain --out lorcana/policy_net_rules.json   # for Megatron

Held-out data = the last 10% of the saved parts (whole games), so positions from one game never sit on both
sides. The value report compares the net with the current logistic model (lorcana/learned.py) on the same
held-out positions.
"""
import argparse, gzip, os, pickle, sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
import numpy as np   # noqa: E402
from lorcana import encode as E   # noqa: E402
from lorcana.nets import PolicyNet, ValueNet   # noqa: E402


def parts(dirs):
    out = []
    for d in dirs:
        out += [os.path.join(d, n) for n in sorted(os.listdir(d)) if n.endswith(".pkl.gz")]
    return out


EVERY = 1


def load(files, key):
    rows = []
    for path in files:
        with gzip.open(path) as f:
            x = pickle.load(f)[key]
        rows += x[::EVERY] if key == "value" else x
    return rows


def split(dirs, key, hold):
    if not dirs:
        return [], []
    files = parts(dirs)
    # hold out the last parts of every directory
    tr, te = [], []
    for d in dirs:
        fs = [f for f in files if os.path.dirname(f) == d.rstrip("/")]
        k = max(1, int(len(fs) * hold)) if len(fs) > 1 else 0
        tr += fs[:len(fs) - k]
        te += fs[len(fs) - k:]
    return load(tr, key), load(te, key)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("what", choices=["value", "policy"])
    ap.add_argument("dirs", nargs="*")
    ap.add_argument("--out", required=True)
    ap.add_argument("--epochs", type=int, default=8)
    ap.add_argument("--hidden", type=int, default=32)
    ap.add_argument("--lr", type=float, default=3e-3)
    ap.add_argument("--l2", type=float, default=1e-4)
    ap.add_argument("--hold", type=float, default=0.1)
    ap.add_argument("--no-gain", action="store_true", help="policy: no greedy-score input (rules-only, for Megatron)")
    ap.add_argument("--max", type=int, default=0, help="use at most this many training rows")
    ap.add_argument("--search-dirs", nargs="*", default=[], help="value: dirs whose 'search' rows are added")
    ap.add_argument("--search", type=float, default=0.5, help="value: weight of the search value in their label")
    ap.add_argument("--search-weight", type=int, default=1, help="value: repeat search rows this many times")
    ap.add_argument("--every", type=int, default=1, help="value: keep every n-th position (neighbours are near copies)")
    A = ap.parse_args()
    global EVERY
    EVERY = A.every
    if A.what == "value":
        tr, te = split(A.dirs, "value", A.hold)
        if A.max:
            tr = tr[:A.max]
        if A.search_dirs:
            # search-backed labels: mix the game result with the look-ahead's own estimate at that position
            str_, ste = split(A.search_dirs, "search", A.hold)
            lam = A.search
            mix = lambda rows: [(d, s, (1 - lam) * z + lam * sv) for d, s, z, sv in rows]
            print(f"search rows: {len(str_)} training, {len(ste)} held out; label = {1 - lam:g} x result + {lam:g} x search value")
            tr = tr + mix(str_) * A.search_weight
            te = te + [(d, s, z) for d, s, z, _ in ste]   # held-out scored against real results
        print(f"value: {len(tr)} training positions, {len(te)} held out")
        net = ValueNet(hidden=A.hidden)
        val = ([d for d, _, _ in te], [s for _, s, _ in te], [y for _, _, y in te])
        # the current logistic model on the same held-out positions (its features are the first 19 dense ones)
        from lorcana.learned import load as load_lr
        bias, w, mean, std = load_lr()
        z = []
        for d in val[0]:
            f = d[:19]
            if mean:
                f = [(x - m) / s for x, m, s in zip(f, mean, std)]
            z.append(bias + sum(a * b for a, b in zip(w, f)))
        z = np.asarray(z)
        y = np.asarray(val[2])
        pr = np.clip(1 / (1 + np.exp(-z)), 1e-7, 1 - 1e-7)
        keep = y != 0.5
        print(f"  current logistic model: held-out log loss {float(-(y*np.log(pr)+(1-y)*np.log(1-pr)).mean()):.4f}, "
              f"accuracy {float(((z[keep] > 0) == (y[keep] > 0.5)).mean()):.3f}")
        net.fit([d for d, _, _ in tr], [s for _, s, _ in tr], [y for _, _, y in tr],
                epochs=A.epochs, lr=A.lr, l2=A.l2, val=val)
    else:
        tr, te = split(A.dirs, "policy", A.hold)
        if A.max:
            tr = tr[:A.max]
        strip = (lambda rows: [(k, c, t, 0.0) for k, c, t, _ in rows]) if A.no_gain else (lambda rows: rows)
        tr = [(d, strip(rows), c) for d, rows, c, _ in tr]
        te = [(d, strip(rows), c) for d, rows, c, _ in te]
        print(f"policy: {len(tr)} training decisions, {len(te)} held out")
        greedy_top1 = sum(int(np.argmax([g for *_, g in rows])) == c for _, rows, c in te) / max(1, len(te))
        if not A.no_gain:
            print(f"  greedy's pick (largest one-step gain) matches the AI's move {greedy_top1:.3f} of held-out decisions")
        net = PolicyNet(use_gain=not A.no_gain)
        net.fit(tr, epochs=A.epochs, lr=A.lr * 3, l2=A.l2, val=te)
    E.save_json(A.out, net.to_json())
    print(f"saved {A.out}")


if __name__ == "__main__":
    main()

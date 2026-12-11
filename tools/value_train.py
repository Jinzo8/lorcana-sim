"""Train the Rust value model (rust/src/value) and measure it on held-out games. Plain numpy.

    rust/target/release/valuedata selfplay --games 80000 --out data/value/self
    rust/target/release/valuedata replays data/replays --out data/value/human
    python tools/value_train.py data/value/human data/value/self --out rust/data/value_model.json --report results/value-model/report.json

Each folder is one valuedata dump. Games are split, never positions: a game's positions all land on one side.
- duels.ink replays: the newest 15% of games by play time are the test set, the 10% before them validation.
- self-play: 5% of games test, 5% validation (by game number).
Training stops when the validation log loss stops improving (human validation games if there are any).

Model (what rust/src/value/mod.rs runs): x = standardised dense features; each card in the bag adds its card vector
C[card] (K numbers, shared by every zone) through its zone's projection P[zone] (K x H1):
    h1 = tanh(x W1 + sum_zone (sum of C over the zone's cards) P[zone] + b1)
    h2 = tanh(h1 W2 + b2)
    logit = calib_a * (h2 w3 + b3 + x wlin) + calib_b      (calib: temperature fitted on the validation games)
Cards seen in fewer than --min-count training positions share the "unknown card" vector (row 0).
"""
import argparse
import gzip
import json
import os
import sys
import time

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


# ---------------------------------------------------------------- data
def _arr(path, dtype):
    with gzip.open(path, "rb") as f:
        return np.frombuffer(f.read(), dtype=dtype)


def load(folder, zones=None):
    meta = json.load(open(os.path.join(folder, "meta.json")))
    D = len(meta["dense_names"])
    rows = _arr(os.path.join(folder, "rows.i32.gz"), "<i4").reshape(-1, 6)
    dense = _arr(os.path.join(folder, "dense.f32.gz"), "<f4").reshape(-1, D)
    base = _arr(os.path.join(folder, "base.f32.gz"), "<f4").reshape(-1, 3)
    tok = _arr(os.path.join(folder, "tok.u32.gz"), "<u4")
    vocab = json.load(open(os.path.join(folder, "vocab.json")))
    games = [json.loads(l) for l in open(os.path.join(folder, "games.jsonl"))]
    off = np.zeros(len(rows) + 1, np.int64)
    np.cumsum(rows[:, 5], out=off[1:])
    assert off[-1] == len(tok), (folder, off[-1], len(tok))
    if zones and meta["zones"] != zones:
        # a dump from a build with more card zones: keep only the zones this model reads
        assert meta["zones"][:len(zones)] == zones, (folder, meta["zones"])
        keep = (tok >> 16) < len(zones)
        cs = np.concatenate([[0], np.cumsum(keep)])
        off, tok = cs[off], tok[keep]
        meta = dict(meta, zones=zones)
        print(f"{folder}: dropped the cards of zones past {zones[-1]} ({int((~keep).sum())} tokens)", file=sys.stderr)
    return dict(meta=meta, rows=rows, dense=dense, base=base, tok=tok, off=off, vocab=vocab, games=games, folder=folder)


def split_games(ds, test_frac, val_frac):
    """0 train, 1 val, 2 test per game."""
    games = ds["games"]
    n = len(games)
    sp = np.zeros(n, np.int8)
    human = any(str(g.get("source", "")).startswith("replay") for g in games)
    if human:
        key = lambda i: (str(games[i].get("played_at") or ""), str(games[i].get("file") or ""))
        order = sorted(range(n), key=key)
        nt, nv = int(round(n * test_frac)), int(round(n * val_frac))
        for i in order[n - nt:]:
            sp[i] = 2
        for i in order[n - nt - nv:n - nt]:
            sp[i] = 1
        # the same game seen from both seats (two replays) must not straddle the split
        by_id = {}
        for i, g in enumerate(games):
            by_id.setdefault(g.get("id"), []).append(i)
        for ids in by_id.values():
            m = max(sp[i] for i in ids)
            for i in ids:
                sp[i] = m
    else:
        h = (np.arange(n) * 2654435761) % 1000
        sp[h < test_frac * 1000] = 2
        sp[(h >= test_frac * 1000) & (h < (test_frac + val_frac) * 1000)] = 1
    return sp, human


class Data:
    """All folders stacked, tokens remapped to one global card vocabulary."""

    def __init__(self, folders, test_frac_h=0.15, val_frac_h=0.10, test_frac_s=0.05, val_frac_s=0.05, drop_decks=(), zones=None,
                 drop_zones=()):
        sets = [load(f, zones) for f in folders]
        names = sets[0]["meta"]["dense_names"]
        for s in sets:
            assert s["meta"]["dense_names"] == names, "dumps made with different feature lists"
        self.dense_names = names
        all_zones = sets[0]["meta"]["zones"]
        for s in sets:
            assert s["meta"]["zones"] == all_zones, "dumps made with different card zones"
        # zones left out (e.g. --drop-zones my_deck for a model like the one before that zone existed)
        zkeep = [z for z in all_zones if z not in drop_zones]
        znew = np.array([zkeep.index(z) if z in zkeep else -1 for z in all_zones], np.int64)
        self.zones = zkeep
        gv = {}
        dense, base, rows, toks, offs, split, src, human_flag, acct2, vdeck = [], [], [], [], [], [], [], [], [], []
        start = 0
        for k, s in enumerate(sets):
            remap = np.array([gv.setdefault(c, len(gv)) for c in s["vocab"]] or [0], np.uint32)
            t = s["tok"]
            zone = znew[(t >> 16).astype(np.int64)]
            card = remap[t & 0xFFFF]
            if (zone < 0).any():
                keep = zone >= 0
                row_of = np.repeat(np.arange(len(s["rows"])), s["rows"][:, 5])
                cnt = np.bincount(row_of[keep], minlength=len(s["rows"]))
                s["rows"] = s["rows"].copy()
                s["rows"][:, 5] = cnt
                s["off"] = np.concatenate([[0], np.cumsum(cnt)]).astype(np.int64)
                zone, card = zone[keep], card[keep]
            toks.append((zone.astype(np.uint32) << 16) | card)
            offs.append(s["off"][:-1] + start)
            start += len(zone)
            sp, human = split_games(s, *(test_frac_h, val_frac_h) if any(
                str(g.get("source", "")).startswith("replay") for g in s["games"]) else (test_frac_s, val_frac_s))
            if drop_decks and not human:
                # bot games with any seat on one of these decks leave training and validation; test keeps them so
                # the report compares models on the same held-out games
                dropg = np.array([any(d in drop_decks for d in (g.get("decks") or [])) for g in s["games"]], bool)
                sp = np.where(dropg & (sp != 2), 3, sp).astype(np.int8)
                print(f"{s['folder']}: dropped {int((dropg & (sp == 3)).sum())} bot games with a seat on "
                      f"{', '.join(sorted(drop_decks))} from training / validation", file=sys.stderr)
            gi = s["rows"][:, 0]
            split.append(sp[gi])
            src.append(np.full(len(gi), k, np.int16))
            human_flag.append(np.full(len(gi), human, bool))
            a2 = np.array([str(g.get("source", "")) == "replay:account2" for g in s["games"]], bool)
            acct2.append(a2[gi])
            # the viewer's deck label (replays: None unless the deck was recognised; "?" marks a guess)
            dk = [[str(d).rstrip("?") if d else "" for d in (g.get("decks") or [None, None])] for g in s["games"]]
            seat = s["rows"][:, 2]
            vdeck.append(np.array([dk[a][b] if b < len(dk[a]) else "" for a, b in zip(gi, seat)], object))
            dense.append(s["dense"])
            base.append(s["base"])
            rows.append(s["rows"])
            print(f"{s['folder']}: {len(s['games'])} games, {len(gi)} positions, "
                  f"test {int((sp == 2).sum())} games / val {int((sp == 1).sum())} games"
                  + (" (newest by play time)" if human else ""), file=sys.stderr)
        self.vocab = [None] * len(gv)
        for c, i in gv.items():
            self.vocab[i] = c
        self.dense = np.concatenate(dense)
        self.base = np.concatenate(base)
        self.rows = np.concatenate(rows)
        self.tok = np.concatenate(toks)
        self.off = np.concatenate(offs + [np.array([start], np.int64)])
        self.split = np.concatenate(split)
        self.src = np.concatenate(src)
        self.human = np.concatenate(human_flag)
        self.acct2 = np.concatenate(acct2)
        self.vdeck = np.concatenate(vdeck)
        self.y = (self.rows[:, 3].astype(np.float32) / 2.0)
        self.turn = self.rows[:, 1]
        self.folders = folders

    def bag(self, idx):
        """(segment, zone, card) of every token of rows idx."""
        a, b = self.off[idx], self.off[idx + 1]
        n = b - a
        seg = np.repeat(np.arange(len(idx)), n)
        starts = np.repeat(a - np.concatenate([[0], np.cumsum(n)[:-1]]), n)
        pos = np.arange(n.sum()) + starts
        t = self.tok[pos]
        return seg, (t >> 16).astype(np.int64), (t & 0xFFFF).astype(np.int64)


# ---------------------------------------------------------------- model
class Model:
    def __init__(self, D, Z, NV, K=32, H1=128, H2=64, seed=0):
        r = np.random.default_rng(seed)
        f = np.float32
        self.p = {
            "W1": (r.standard_normal((D, H1)) * np.sqrt(1.0 / D)).astype(f),
            "C": (r.standard_normal((NV, K)) * 0.1).astype(f),
            "P": (r.standard_normal((Z, K, H1)) * np.sqrt(1.0 / (K * 8))).astype(f),
            "b1": np.zeros(H1, f),
            "W2": (r.standard_normal((H1, H2)) * np.sqrt(1.0 / H1)).astype(f),
            "b2": np.zeros(H2, f),
            "w3": (r.standard_normal(H2) * np.sqrt(1.0 / H2)).astype(f),
            "b3": np.zeros(1, f),
            "wlin": np.zeros(D, f),
        }
        self.m = {k: np.zeros_like(v) for k, v in self.p.items()}
        self.v = {k: np.zeros_like(v) for k, v in self.p.items()}
        self.t = 0
        self.Z, self.K = Z, K

    def forward(self, x, seg, zone, card, B):
        p = self.p
        Z, K = self.Z, self.K
        bagz = np.zeros((B * Z, K), np.float32)
        if len(card):
            # tokens come grouped by row and sorted by zone inside a row, so the keys never go down
            key = seg * Z + zone
            starts = np.flatnonzero(np.r_[True, key[1:] != key[:-1]])
            bagz[key[starts]] = np.add.reduceat(p["C"][card], starts, axis=0)
        bagz = bagz.reshape(B, Z * K)
        a1 = x @ p["W1"] + bagz @ p["P"].reshape(Z * K, -1) + p["b1"]
        h1 = np.tanh(a1)
        h2 = np.tanh(h1 @ p["W2"] + p["b2"])
        z = h2 @ p["w3"] + p["b3"][0] + x @ p["wlin"]
        return z, (x, bagz, h1, h2, seg, zone, card)

    def backward(self, dz, cache):
        p = self.p
        x, bagz, h1, h2, seg, zone, card = cache
        g = {}
        g["w3"] = h2.T @ dz
        g["b3"] = np.array([dz.sum()], np.float32)
        g["wlin"] = x.T @ dz
        da2 = np.outer(dz, p["w3"]) * (1 - h2 * h2)
        g["W2"] = h1.T @ da2
        g["b2"] = da2.sum(0)
        da1 = (da2 @ p["W2"].T) * (1 - h1 * h1)
        g["W1"] = x.T @ da1
        g["b1"] = da1.sum(0)
        Z, K = self.Z, self.K
        g["P"] = (bagz.T @ da1).reshape(Z, K, -1)
        dbag = (da1 @ p["P"].reshape(Z * K, -1).T).reshape(-1, Z, K)
        dt = dbag[seg, zone]
        nv = p["C"].shape[0]
        g["C"] = np.stack([np.bincount(card, weights=dt[:, j], minlength=nv) for j in range(K)], 1).astype(np.float32)
        return g

    def step(self, g, lr, l2, l2_card):
        self.t += 1
        b1, b2, eps = 0.9, 0.999, 1e-8
        for k, gk in g.items():
            if k in ("W1", "W2", "P", "w3", "wlin"):
                gk = gk + l2 * self.p[k]
            elif k == "C":
                gk = gk + l2_card * self.p[k]
            self.m[k] = b1 * self.m[k] + (1 - b1) * gk
            self.v[k] = b2 * self.v[k] + (1 - b2) * gk * gk
            mh = self.m[k] / (1 - b1 ** self.t)
            vh = self.v[k] / (1 - b2 ** self.t)
            self.p[k] -= (lr * mh / (np.sqrt(vh) + eps)).astype(np.float32)


def sigmoid(z):
    return 1.0 / (1.0 + np.exp(-np.clip(z, -30, 30)))


def metrics(p, y, w=None):
    p = np.clip(p.astype(np.float64), 1e-6, 1 - 1e-6)
    y = y.astype(np.float64)
    ll = -(y * np.log(p) + (1 - y) * np.log(1 - p))
    decided = y != 0.5
    acc = ((p > 0.5) == (y > 0.5))[decided]
    return {"n": int(len(y)), "log_loss": float(ll.mean()), "accuracy": float(acc.mean()) if len(acc) else None,
            "brier": float(((p - y) ** 2).mean())}


def by_game(p, y, games):
    """Per game: mean accuracy over its positions, so long games don't count more (reported next to per-position)."""
    out = {}
    for g in np.unique(games):
        m = games == g
        out[g] = ((p[m] > 0.5) == (y[m] > 0.5)).mean()
    return float(np.mean(list(out.values())))


# ---------------------------------------------------------------- training
def predict(model, data, idx, mean, std, vmap, bs=8192):
    out = np.empty(len(idx), np.float32)
    for s in range(0, len(idx), bs):
        b = idx[s:s + bs]
        x = (data.dense[b] - mean) / std
        seg, zone, card = data.bag(b)
        z, _ = model.forward(x, seg, zone, vmap[card], len(b))
        out[s:s + bs] = z
    return out


def saved_logits(path, data, idx, bs=8192):
    """Logits of a saved model file (e.g. the shipped one) on rows idx; zones it doesn't know are ignored."""
    d = json.load(open(path))
    assert d["dense_names"] == data.dense_names, "the saved model reads other dense features"
    mz = d["zones"] if isinstance(d["zones"], list) else data.zones[:d["zones"]]
    zmap = np.array([mz.index(z) if z in mz else -1 for z in data.zones], np.int64)
    vid = {c: i + 1 for i, c in enumerate(d["vocab"])}
    vmap = np.array([vid.get(c, 0) for c in data.vocab], np.int64)
    C, W1 = np.array(d["C"], np.float32), np.array(d["W1"], np.float32)
    H1, K, Z = W1.shape[1], C.shape[1], len(mz)
    P = np.array(d["P"], np.float32).reshape(Z * K, H1)
    W2, w3, wlin = np.array(d["W2"], np.float32), np.array(d["w3"], np.float32), np.array(d["wlin"], np.float32)
    b1, b2 = np.array(d["b1"], np.float32), np.array(d["b2"], np.float32)
    mean, std = np.array(d["mean"], np.float32), np.array(d["std"], np.float32)
    std[std < 1e-6] = 1.0
    out = np.empty(len(idx), np.float64)
    for s0 in range(0, len(idx), bs):
        b = idx[s0:s0 + bs]
        x = (data.dense[b] - mean) / std
        seg, zone, card = data.bag(b)
        zone = zmap[zone]
        k = zone >= 0
        bag = np.zeros((len(b) * Z, K), np.float32)
        np.add.at(bag, seg[k] * Z + zone[k], C[vmap[card[k]]])
        h1 = np.tanh(x @ W1 + bag.reshape(len(b), Z * K) @ P + b1)
        z = np.tanh(h1 @ W2 + b2) @ w3 + d["b3"] + x @ wlin
        out[s0:s0 + bs] = d["calib"][0] * z + d["calib"][1]
    return out


def fit_platt(z, y):
    """Logistic calibration a*z + b (for the hand-written evaluation's baseline)."""
    a, b = 1.0, 0.0
    for _ in range(200):
        p = sigmoid(a * z + b)
        ga, gb = ((p - y) * z).mean(), (p - y).mean()
        w = p * (1 - p)
        haa, hab, hbb = (w * z * z).mean() + 1e-6, (w * z).mean(), w.mean() + 1e-6
        det = haa * hbb - hab * hab
        a -= (hbb * ga - hab * gb) / det
        b -= (haa * gb - hab * ga) / det
    return a, b


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("folders", nargs="+")
    ap.add_argument("--out", default=None, help="model JSON (rust/data/value_model.json)")
    ap.add_argument("--report", default=None)
    ap.add_argument("--epochs", type=int, default=12)
    ap.add_argument("--bs", type=int, default=1024)
    ap.add_argument("--lr", type=float, default=2e-3)
    ap.add_argument("--l2", type=float, default=1e-5)
    ap.add_argument("--l2-card", type=float, default=1e-4)
    ap.add_argument("--h1", type=int, default=128)
    ap.add_argument("--h2", type=int, default=64)
    ap.add_argument("--k", type=int, default=32)
    ap.add_argument("--min-count", type=int, default=30)
    ap.add_argument("--human-weight", type=float, default=1.0, help="weight of a replay position vs a self-play one")
    ap.add_argument("--self-max", type=int, default=0, help="use at most this many self-play training positions")
    ap.add_argument("--drop-self-decks", default="", help="comma list: drop bot games where either seat plays one of "
                    "these decks from training and validation (replays are kept)")
    ap.add_argument("--zones-like", default="", help="a model JSON: read only the card zones that model reads (for a "
                    "dump made by a build with extra zones)")
    ap.add_argument("--report-decks", default="circle-of-life-worlds,emerald-amethyst-red,emerald-ruby-worlds",
                    help="extra held-out subsets: positions seen by a player on this deck")
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--drop-zones", default="", help="card zones to leave out, comma-separated (e.g. my_deck)")
    ap.add_argument("--folder-weights", default="", help="weight of each folder's positions, comma-separated")
    ap.add_argument("--val-folders", default="", help="stop early and fit the temperature on these folders' validation "
                    "games only (0-based, comma-separated; default: the replays if any, else all)")
    ap.add_argument("--compare", default="", help="also report this saved model on the test sets (e.g. the shipped one)")
    ap.add_argument("--max-rows", default="", help="training positions to use at most per folder, comma-separated (0 = all)")
    ap.add_argument("--checks", type=int, default=6, help="validation checks per epoch")
    ap.add_argument("--patience", type=int, default=6, help="stop after this many checks without a better val loss")
    ap.add_argument("--no-calib", action="store_true", help="don't fit the output temperature on the validation games")
    a = ap.parse_args()
    t0 = time.time()
    zones = json.load(open(a.zones_like))["zones"] if a.zones_like else None
    data = Data(a.folders, zones=zones, drop_decks=tuple(d for d in a.drop_self_decks.split(",") if d),
                drop_zones=[z for z in a.drop_zones.split(",") if z])
    tr = np.where(data.split == 0)[0]
    if a.max_rows:
        r = np.random.default_rng(a.seed + 1)
        parts = []
        for k, m in enumerate(int(x) for x in a.max_rows.split(",")):
            t = tr[data.src[tr] == k]
            parts.append(np.sort(r.choice(t, m, replace=False)) if 0 < m < len(t) else t)
        tr = np.sort(np.concatenate(parts))
    if a.self_max and (~data.human[tr]).sum() > a.self_max:
        r = np.random.default_rng(a.seed)
        s_idx = tr[~data.human[tr]]
        keep = r.choice(s_idx, a.self_max, replace=False)
        tr = np.sort(np.concatenate([tr[data.human[tr]], keep]))
    va = np.where(data.split == 1)[0]
    has_h = data.human.any()
    va_main = va[data.human[va]] if has_h else va
    if a.val_folders:
        va_main = va[np.isin(data.src[va], [int(x) for x in a.val_folders.split(",")])]
    # vocabulary: cards in enough training positions
    _, _, card = data.bag(tr)
    cnt = np.bincount(card, minlength=len(data.vocab))
    keep = np.where(cnt >= a.min_count)[0]
    vmap = np.zeros(len(data.vocab), np.int64)
    vmap[keep] = np.arange(1, len(keep) + 1)
    vocab = [data.vocab[i] for i in keep]
    mean = data.dense[tr].mean(0)
    std = data.dense[tr].std(0)
    std[std < 1e-6] = 1.0
    D = data.dense.shape[1]
    print(f"{len(tr)} training positions ({int(data.human[tr].sum())} from replays), {len(va)} validation, "
          f"{len(vocab)} cards in the vocabulary, {D} dense features", file=sys.stderr)
    model = Model(D, len(data.zones), len(vocab) + 1, K=a.k, H1=a.h1, H2=a.h2, seed=a.seed)
    w_all = np.where(data.human, a.human_weight, 1.0).astype(np.float32)
    if a.folder_weights:
        fw = np.array([float(x) for x in a.folder_weights.split(",")], np.float32)
        w_all *= fw[data.src]
    rng = np.random.default_rng(a.seed)
    best, best_p, bad = 1e9, None, 0
    lr = a.lr
    steps_per = max(1, -(-len(tr) // a.bs))
    check_every = max(1, steps_per // a.checks)
    step, stop = 0, False
    for ep in range(a.epochs):
        perm = rng.permutation(tr)
        tl, tn = 0.0, 0
        for s in range(0, len(perm), a.bs):
            b = perm[s:s + a.bs]
            x = (data.dense[b] - mean) / std
            seg, zone, card = data.bag(b)
            z, cache = model.forward(x, seg, zone, vmap[card], len(b))
            p = sigmoid(z)
            w = w_all[b]
            dz = ((p - data.y[b]) * w / w.sum()).astype(np.float32)
            tl += float((-(data.y[b] * np.log(p + 1e-7) + (1 - data.y[b]) * np.log(1 - p + 1e-7)) * w).sum() / w.sum())
            tn += 1
            model.step(model.backward(dz, cache), lr, a.l2, a.l2_card)
            step += 1
            if step % check_every and s + a.bs < len(perm):
                continue
            zv = predict(model, data, va_main, mean, std, vmap)
            m = metrics(sigmoid(zv), data.y[va_main])
            print(f"epoch {ep + step % steps_per / steps_per if step % steps_per else ep + 1:.2f}: train loss {tl / tn:.4f}, "
                  f"val log loss {m['log_loss']:.4f}, acc {m['accuracy']:.4f}, lr {lr:.1e}, {time.time() - t0:.0f}s",
                  file=sys.stderr)
            tl, tn = 0.0, 0
            if m["log_loss"] < best - 1e-4:
                best, bad = m["log_loss"], 0
                best_p = {k: v.copy() for k, v in model.p.items()}
            else:
                bad += 1
                if bad % 2 == 0:
                    lr *= 0.5
                if bad >= a.patience:
                    stop = True
                    break
        if stop:
            break
    model.p = best_p
    # temperature: a * logit + b fitted on the validation games (human ones when there are any), so the chances are
    # honest where it matters; the search only compares them, so this changes little there
    zv = predict(model, data, va_main, mean, std, vmap).astype(np.float64)
    calib = [1.0, 0.0] if a.no_calib else list(fit_platt(zv, data.y[va_main].astype(np.float64)))
    print(f"calibration on validation: logit x {calib[0]:.3f} {calib[1]:+.3f}", file=sys.stderr)

    # ------------------------------------------------ held-out report
    te = np.where(data.split == 2)[0]
    zt = predict(model, data, te, mean, std, vmap)
    # calibrate the hand-written evaluation fairly: fit its temperature on the training positions
    ev = data.dense_names.index("eval")
    e_tr = data.dense[tr, ev].astype(np.float64)
    ca, cb = fit_platt(e_tr, data.y[tr].astype(np.float64))
    subsets = {}
    if has_h:
        subsets["replays"] = te[data.human[te]]
        if data.acct2[te].any():
            subsets["replays_account2"] = te[data.human[te] & data.acct2[te]]
            subsets["replays_main_account"] = te[data.human[te] & ~data.acct2[te]]
    if (~data.human[te]).any():
        subsets["selfplay"] = te[~data.human[te]]
        if len(a.folders) > 1:
            for k, f in enumerate(a.folders):
                m = (~data.human[te]) & (data.src[te] == k)
                if m.any():
                    subsets["selfplay:" + os.path.basename(f.rstrip("/"))] = te[m]
    for d in a.report_decks.split(","):
        if not d:
            continue
        m = data.vdeck[te] == d
        if (m & data.human[te]).sum() >= 200:
            subsets[f"replays_viewer_{d}"] = te[m & data.human[te]]
        if (m & ~data.human[te]).sum() >= 200:
            subsets[f"selfplay_viewer_{d}"] = te[m & ~data.human[te]]
    pos = {k: np.searchsorted(te, v) for k, v in subsets.items()}
    report = {"model": {"dense": D, "cards": len(vocab), "h1": a.h1, "h2": a.h2, "k": a.k},
              "training_positions": int(len(tr)), "folders": a.folders, "best_val_log_loss": best, "calibration": calib,
              "args": vars(a), "eval_calibration": [ca, cb], "test": {}}
    buckets = [(1, 4), (5, 8), (9, 12), (13, 99)]
    for name, idx in subsets.items():
        y = data.y[idx]
        zm = zt[pos[name]]
        preds = {
            "value_model": sigmoid(calib[0] * zm + calib[1]),
            "value_model_uncalibrated": sigmoid(zm),
            "evaluate_T25 (search leaf now)": data.base[idx, 0],
            "evaluate_calibrated": sigmoid(ca * data.dense[idx, ev] + cb),
            "learned_logit (ai.learned)": sigmoid(data.base[idx, 1]),
            "human_value_net (results/baseline)": sigmoid(data.base[idx, 2]),
        }
        if a.compare:
            preds["compare: " + os.path.basename(a.compare)] = sigmoid(saved_logits(a.compare, data, idx))
        r = {}
        for pn, pp in preds.items():
            mm = metrics(pp, y)
            mm["accuracy_per_game"] = by_game(pp, y, data.rows[idx, 0].astype(np.int64) + 1_000_000 * data.src[idx].astype(np.int64))
            mm["by_turn"] = {f"{lo}-{hi}": metrics(pp[(data.turn[idx] >= lo) & (data.turn[idx] <= hi)],
                                                     y[(data.turn[idx] >= lo) & (data.turn[idx] <= hi)])
                             for lo, hi in buckets}
            r[pn] = mm
        # calibration of the value model: predicted vs actual in 10 bins
        pm = preds["value_model"]
        bins = np.clip((pm * 10).astype(int), 0, 9)
        r["value_model"]["calibration"] = [
            [float(pm[bins == k].mean()) if (bins == k).any() else None,
             float(y[bins == k].mean()) if (bins == k).any() else None, int((bins == k).sum())] for k in range(10)]
        report["test"][name] = r
        print(f"\n== held-out {name}: {len(idx)} positions, {len(np.unique(data.rows[idx, 0]))} games", file=sys.stderr)
        for pn in preds:
            mm = r[pn]
            print(f"  {pn:38s} log loss {mm['log_loss']:.4f}  accuracy {mm['accuracy']:.4f}  brier {mm['brier']:.4f}  "
                  f"per-game acc {mm['accuracy_per_game']:.4f}", file=sys.stderr)
        print("  value model accuracy by turn: " + ", ".join(
            f"{k}: {v['accuracy']:.3f}" for k, v in r["value_model"]["by_turn"].items() if v["accuracy"] is not None),
            file=sys.stderr)
    if a.report:
        os.makedirs(os.path.dirname(a.report) or ".", exist_ok=True)
        json.dump(report, open(a.report, "w"), indent=1)
    if a.out:
        P = model.p
        r6 = lambda v: np.round(v.astype(np.float64), 6).tolist()
        out = {
            "version": time.strftime("%Y-%m-%d") + f" h1={a.h1} h2={a.h2} k={a.k} train={len(tr)}",
            "dense_names": data.dense_names, "zones": data.zones, "vocab": vocab,
            "mean": r6(mean), "std": r6(std),
            "W1": r6(P["W1"]), "C": r6(P["C"]), "P": r6(P["P"].reshape(-1, P["P"].shape[2])),
            "b1": r6(P["b1"]), "W2": r6(P["W2"]), "b2": r6(P["b2"]), "w3": r6(P["w3"]),
            "b3": float(P["b3"][0]), "wlin": r6(P["wlin"]), "calib": calib,
        }
        with open(a.out, "w") as f:
            json.dump(out, f, separators=(",", ":"))
        print(f"wrote {a.out} ({os.path.getsize(a.out) / 1e6:.1f} MB)", file=sys.stderr)


if __name__ == "__main__":
    main()

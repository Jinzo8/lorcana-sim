"""Fit the per-deck opening-hand models from keep-7 games and save lorcana/mulligan_weights.json.

python -m mulligan.fit results/mulligan/keep7-all.jsonl [--report results/mulligan/fit-report.txt]
Regularisation strengths are picked by 5-fold cross-validated log loss.
"""
import argparse, json, math
import numpy as np
from lorcana.decks import DECKS
from lorcana.mulligan import WEIGHTS_PATH, feature_names, featurize

NOPEN = {"bias", "first"}   # not shrunk


def samples(rows):
    """(deck, opp, hand, first, won) per player per game."""
    out = []
    for r in rows:
        if r["winner"] is None:
            continue
        for p in (0, 1):
            out.append((r["decks"][p], r["decks"][1 - p], r["hands"][p], int(r["first"] == p), int(r["winner"] == p)))
    return out


def fit_logreg(X, y, lam, prior=None, pen=None, iters=30):
    """L2 logistic regression by Newton: penalty lam * pen_j * (w_j - prior_j)^2."""
    n, k = X.shape
    prior = np.zeros(k) if prior is None else prior
    pen = np.ones(k) if pen is None else pen
    w = prior.copy()
    for _ in range(iters):
        z = X @ w
        p = 1 / (1 + np.exp(-np.clip(z, -30, 30)))
        g = X.T @ (p - y) + 2 * lam * pen * (w - prior)
        H = (X * (p * (1 - p))[:, None]).T @ X + np.diag(2 * lam * pen + 1e-9)
        step = np.linalg.solve(H, g)
        w -= step
        if np.abs(step).max() < 1e-7:
            break
    return w


def logloss(X, y, w):
    p = 1 / (1 + np.exp(-np.clip(X @ w, -30, 30)))
    p = np.clip(p, 1e-6, 1 - 1e-6)
    return float(-(y * np.log(p) + (1 - y) * np.log(1 - p)).mean())


def cv(X, y, fit, folds=5, seed=0):
    idx = np.random.RandomState(seed).permutation(len(y))
    tot = 0.0
    for f in range(folds):
        te = idx[f::folds]
        tr = np.setdiff1d(idx, te)
        w = fit(X[tr], y[tr], tr)
        tot += logloss(X[te], y[te], w) * len(te)
    return tot / len(y)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("data", nargs="+")
    ap.add_argument("--report", default=None)
    a = ap.parse_args()
    rows = [json.loads(l) for fn in a.data for l in open(fn)]
    S = samples(rows)
    opps = list(DECKS)
    models, lines = {}, []
    say = lambda s: (print(s, flush=True), lines.append(s))
    say(f"{len(rows)} keep-7 games, {len(S)} opening hands")
    for deck in DECKS:
        names = feature_names(DECKS[deck])
        rs = [s for s in S if s[0] == deck]
        Xh = np.array([featurize(h, f, names) for _, _, h, f, _ in rs])
        O = np.array([[float(o == q) for q in opps] for _, o, _, _, _ in rs])
        X = np.hstack([Xh[:, 1:], O])   # opponent one-hot replaces the bias
        y = np.array([w for *_, w in rs], dtype=float)
        pen = np.array([0.0 if n in NOPEN else 1.0 for n in names[1:]] + [0.0] * len(opps))
        base = cv(X, y, lambda Xt, yt, _: fit_logreg(Xt, yt, 1e6, pen=pen))   # intercepts + first only
        grid = [1, 3, 10, 30, 100]
        scores = {l: cv(X, y, lambda Xt, yt, _, l=l: fit_logreg(Xt, yt, l, pen=pen)) for l in grid}
        lam = min(scores, key=scores.get)
        wp = fit_logreg(X, y, lam, pen=pen)
        hw = wp[:len(names) - 1]
        ob = {q: float(b) for q, b in zip(opps, wp[len(names) - 1:])}
        pooled = [0.0] + [float(v) for v in hw]
        say(f"\n== {deck}: {len(y)} hands, win {100*y.mean():.1f}%; lambda {lam}; CV log loss "
            f"{scores[lam]:.4f} vs {base:.4f} without hand features (gain {1000*(base-scores[lam]):.1f} mnats)")
        # matchup models: shrink toward pooled (+ that opponent's intercept)
        matchup = {}
        mlam_scores = {}
        oi = np.array([o for _, o, *_ in rs])
        pen2 = np.ones(len(names))
        for ml in (30, 100, 300, 1000, 3000, 1e6):
            tot, n = 0.0, 0
            for q in opps:
                m = oi == q
                Xq, yq = Xh[m], y[m]
                prior = np.array([ob[q]] + list(hw))
                tot += cv(Xq, yq, lambda Xt, yt, _: fit_logreg(Xt, yt, ml, prior=prior, pen=pen2)) * len(yq)
                n += len(yq)
            mlam_scores[ml] = tot / n
        # same for the pooled model scored per matchup (to compare)
        pooled_q = 0.0
        for q in opps:
            m = oi == q
            prior = np.array([ob[q]] + list(hw))
            pooled_q += logloss(Xh[m], y[m], prior) * m.sum()
        ml = min(mlam_scores, key=mlam_scores.get)
        say(f"   matchup shrinkage {ml}: CV log loss {mlam_scores[ml]:.4f} (pooled in-sample {pooled_q/len(y):.4f})")
        for q in opps:
            m = oi == q
            prior = np.array([ob[q]] + list(hw))
            wq = fit_logreg(Xh[m], y[m], ml, prior=prior, pen=pen2)
            matchup[q] = [float(v) for v in wq]
            say(f"   vs {q}: {m.sum()} hands, win {100*y[m].mean():.1f}%")
        models[deck] = {"names": names, "pooled": pooled, "opp_bias": ob, "matchup": matchup,
                        "lambda": lam, "matchup_lambda": ml, "hands": int(len(y))}
        top = sorted(zip(names[1:], hw), key=lambda t: -abs(t[1]))[:14]
        say("   biggest pooled effects (log-odds): " + ", ".join(f"{n} {v:+.2f}" for n, v in top))
    with open(WEIGHTS_PATH, "w") as f:
        json.dump(models, f, indent=0)
    say(f"\nsaved {WEIGHTS_PATH}")
    if a.report:
        open(a.report, "w").write("\n".join(lines) + "\n")


if __name__ == "__main__":
    main()

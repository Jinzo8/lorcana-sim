"""Fit bot strength and deck strength from deck-rotation league seasons (results/league16-rotation/).

Model, one game: P(a beats b) = logistic(bot[a] - bot[b] + deck[a] - deck[b] + first * (+1 if a went first else -1)),
fit by maximum likelihood (a draw counts as half a win each way), bots and decks each centred on 0. Ratings are on
the Elo scale (400 / ln 10 per logit unit), with 95% ranges from the inverse Hessian.

Then, with deck strengths fixed, each bot's strength again from only the games where it piloted a deck of one
archetype ("on control" and so on): a bot that is much worse on control decks than its overall rating is a bot that
pilots control badly, after taking out how good the control decks are.

Usage: python tools/league_rotation_fit.py results/league16-rotation [archetypes.json] > report.md
archetypes.json (default DIR/archetypes.json): {"deck name": "control" | "midrange" | "aggro" | ...}.
"""
import json, math, os, sys
from collections import defaultdict

import numpy as np

D = sys.argv[1]
arch = json.load(open(sys.argv[2] if len(sys.argv) > 2 else os.path.join(D, "archetypes.json")))
games = []
rots = sorted(x for x in os.listdir(D) if x.startswith("r-") and os.path.isdir(os.path.join(D, x)))
for r in rots:
    for line in open(os.path.join(D, r, "games.jsonl")):
        if line.strip():
            g = json.loads(line)
            if g["stage"] == "regular":
                g["rot"] = r
                games.append(g)
bots = sorted({g["a"] for g in games} | {g["b"] for g in games})
decks = sorted({g["deck_a"] for g in games} | {g["deck_b"] for g in games})
bi = {b: i for i, b in enumerate(bots)}
di = {d: i for i, d in enumerate(decks)}
nb, nd = len(bots), len(decks)
P = nb + nd + 1  # bot, deck, going first
ELO = 400 / math.log(10)


def design(gs):
    X = np.zeros((len(gs), P))
    y = np.zeros(len(gs))
    for k, g in enumerate(gs):
        X[k, bi[g["a"]]] += 1
        X[k, bi[g["b"]]] -= 1
        X[k, nb + di[g["deck_a"]]] += 1
        X[k, nb + di[g["deck_b"]]] -= 1
        X[k, -1] = 1 if g["a_first"] else -1
        y[k] = g["w"]
    return X, y


def fit(X, y, ridge=1e-4, fixed=None):
    """Newton's method; `fixed` (a mask) holds those parameters at their value in beta0 (passed in fixed[1])."""
    beta = np.zeros(X.shape[1]) if fixed is None else fixed[1].copy()
    free = np.ones(X.shape[1], bool) if fixed is None else ~fixed[0]
    for _ in range(50):
        p = 1 / (1 + np.exp(-X @ beta))
        grad = X.T @ (y - p) - ridge * beta
        H = (X * (p * (1 - p))[:, None]).T @ X + ridge * np.eye(X.shape[1])
        step = np.zeros_like(beta)
        step[free] = np.linalg.solve(H[np.ix_(free, free)], grad[free])
        beta += step
        if np.abs(step).max() < 1e-9:
            break
    p = 1 / (1 + np.exp(-X @ beta))
    H = (X * (p * (1 - p))[:, None]).T @ X + ridge * np.eye(X.shape[1])
    cov = np.zeros((X.shape[1], X.shape[1]))
    cov[np.ix_(free, free)] = np.linalg.pinv(H[np.ix_(free, free)])
    return beta, cov


def centred(beta, cov, idx):
    """Values of beta[idx] minus their mean, with standard errors of those differences."""
    n = len(idx)
    C = np.eye(n) - 1 / n
    v = C @ beta[idx]
    se = np.sqrt(np.diag(C @ cov[np.ix_(idx, idx)] @ C.T))
    return v, se


# Bot and deck strength can only be told apart if the graph "bot piloted deck" is connected: a group of bots that
# only ever pilots a group of decks (no other bot pilots those decks) can trade a constant between its bots and its
# decks without changing any prediction. The rotation by +4 alone (offsets 0, 4, 8, 12) splits into 4 such groups.
parent = list(range(nb + nd))


def root(x):
    while parent[x] != x:
        parent[x] = parent[parent[x]]
        x = parent[x]
    return x


for g in games:
    for side in ("a", "b"):
        parent[root(bi[g[side]])] = root(nb + di[g["deck_" + side]])
groups = defaultdict(list)
for b in bots:
    groups[root(bi[b])].append(b)
if len(groups) > 1:
    print(f"WARNING: bot and deck strength are not separable: the pilot graph has {len(groups)} groups "
          f"({'; '.join(', '.join(v) for v in groups.values())}). Ratings compare only within a group.\n")

X, y = design(games)
beta, cov = fit(X, y)
bv, bse = centred(beta, cov, list(range(nb)))
dv, dse = centred(beta, cov, list(range(nb, nb + nd)))
first = beta[-1]

out = []
out.append(f"# Deck-rotation league: bot strength with deck strength taken out\n")
out.append(f"{len(games)} regular-season games over {len(rots)} rotations ({', '.join(rots)}). Model: bot + deck + going first, "
           f"Elo scale, 0 = average. Going first is worth {2 * first * ELO:+.0f} Elo "
           f"({100 / (1 + math.exp(-2 * first)):.0f}% for the first player between equal sides).\n")
out.append("Elo to win rate: +35 ~ 55%, +70 ~ 60%, +120 ~ 67%, +190 ~ 75%.\n")

rec = defaultdict(lambda: [0.0, 0])  # (bot, deck) -> points, games
brec = defaultdict(lambda: [0.0, 0])
for g in games:
    for side, opp_w in (("a", g["w"]), ("b", 1 - g["w"])):
        k = (g[side], g["deck_" + side])
        rec[k][0] += opp_w
        rec[k][1] += 1
        brec[g[side]][0] += opp_w
        brec[g[side]][1] += 1

# per-archetype bot strength, deck strengths and going first held fixed
archs = sorted(set(arch.get(d, "?") for d in decks))
by_arch = {}
for a in archs:
    mask = np.zeros(P, bool)
    mask[nb:] = True  # decks + first fixed
    gs = [g for g in games if arch.get(g["deck_a"], "?") == a or arch.get(g["deck_b"], "?") == a]
    # only the side piloting archetype a gets a fresh bot parameter; the other side keeps its overall rating
    Xa = np.zeros((len(gs), P + nb))
    ya = np.zeros(len(gs))
    offs = np.zeros(len(gs))
    for k, g in enumerate(gs):
        for side, sign in (("a", 1), ("b", -1)):
            if arch.get(g["deck_" + side], "?") == a:
                Xa[k, P + bi[g[side]]] += sign
            else:
                offs[k] += sign * beta[bi[g[side]]]
            offs[k] += sign * beta[nb + di[g["deck_" + side]]]
        offs[k] += first * (1 if g["a_first"] else -1)
        ya[k] = g["w"]
    # fit only the new bot columns with the offsets
    Z = Xa[:, P:]
    t = np.zeros(nb)
    for _ in range(50):
        p = 1 / (1 + np.exp(-(Z @ t + offs)))
        grad = Z.T @ (ya - p) - 1e-2 * t
        H = (Z * (p * (1 - p))[:, None]).T @ Z + 1e-2 * np.eye(nb)
        s = np.linalg.solve(H, grad)
        t += s
        if np.abs(s).max() < 1e-9:
            break
    p = 1 / (1 + np.exp(-(Z @ t + offs)))
    H = (Z * (p * (1 - p))[:, None]).T @ Z + 1e-2 * np.eye(nb)
    se = np.sqrt(np.diag(np.linalg.pinv(H)))
    mean_b = beta[:nb].mean()
    n_g = (np.abs(Z) > 0).sum(axis=0)
    by_arch[a] = (t - mean_b, se, n_g)

out.append("## Bots\n")
hdr = "| # | bot | rating | 95% range | W-L (pts/games) | " + " | ".join(f"on {a}" for a in archs) + " | decks piloted (pts/games) |"
out.append(hdr)
out.append("|" + "---|" * (5 + len(archs) + 1))
for r, i in enumerate(np.argsort(-bv)):
    b = bots[i]
    pts, n = brec[b]
    cells = []
    for a in archs:
        t, se, ng = by_arch[a]
        cells.append(f"{t[i] * ELO:+.0f} ± {1.96 * se[i] * ELO:.0f} ({ng[i]})" if ng[i] >= 10 else (f"({ng[i]})" if ng[i] else "-"))
    dl = ", ".join(f"{d} {rec[(b, d)][0]:g}/{rec[(b, d)][1]}" for d in decks if rec[(b, d)][1])
    out.append(f"| {r + 1} | **{b}** | {bv[i] * ELO:+.0f} | ± {1.96 * bse[i] * ELO:.0f} | {pts:g}/{n} | " + " | ".join(cells) + f" | {dl} |")
out.append("\n\"on control\" and the like: the bot's rating from only the games where it piloted a deck of that archetype, "
           "with deck strengths and the opponents' overall ratings held fixed (games in brackets; shown only from 10 games). Compare it with the "
           "bot's overall rating: a lower number means the bot does worse with that kind of deck than its overall skill "
           "predicts.\n")

out.append("## Decks\n")
out.append("| # | deck | archetype | strength | 95% range | pts/games | bots (pts/games) |")
out.append("|---|---|---|---|---|---|---|")
for r, j in enumerate(np.argsort(-dv)):
    d = decks[j]
    pts = sum(rec[(b, d)][0] for b in bots)
    n = sum(rec[(b, d)][1] for b in bots)
    bl = ", ".join(f"{b} {rec[(b, d)][0]:g}/{rec[(b, d)][1]}" for b in bots if rec[(b, d)][1])
    out.append(f"| {r + 1} | **{d}** | {arch.get(d, '?')} | {dv[j] * ELO:+.0f} | ± {1.96 * dse[j] * ELO:.0f} | {pts:g}/{n} | {bl} |")

# archetype averages
out.append("\n## Archetypes\n")
out.append("| archetype | decks | mean deck strength |")
out.append("|---|---|---|")
for a in archs:
    js = [j for j, d in enumerate(decks) if arch.get(d, "?") == a]
    out.append(f"| {a} | {len(js)} | {np.mean(dv[js]) * ELO:+.0f} |")

# how much of a season's record is bot vs deck
var_b = np.var(bv)
var_d = np.var(dv)
out.append(f"\nSpread (standard deviation, Elo): bots {math.sqrt(var_b) * ELO:.0f}, decks {math.sqrt(var_d) * ELO:.0f}. "
           f"Share of the rating spread from the deck: {var_d / (var_b + var_d):.0%}.\n")
print("\n".join(out))

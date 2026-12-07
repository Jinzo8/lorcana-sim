"""Porfiry vs Circle of Life: win rate by AI version, with 95% intervals."""
import math
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

runs = [  # label, porfiry wins, games
    ("First AI\n1,000 games", 678, 1000),
    ("Round 1 upgrade\n5,000 games", 3401, 5000),
    ("Round 2 upgrade\n750 games (stopped early)", 486, 750),
]
BLUE, INK, INK2, GRID = "#257de0", "#191919", "#666666", "#e6e6e6"
plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 11})
fig, ax = plt.subplots(figsize=(8, 4.6), dpi=200)
xs = range(len(runs))
for x, (lab, w, n) in zip(xs, runs):
    p = w / n
    e = 1.96 * math.sqrt(p * (1 - p) / n)
    ax.plot([x, x], [100 * (p - e), 100 * (p + e)], color=BLUE, lw=2, solid_capstyle="round")
    ax.plot([x - 0.06, x + 0.06], [100 * (p - e)] * 2, color=BLUE, lw=2)
    ax.plot([x - 0.06, x + 0.06], [100 * (p + e)] * 2, color=BLUE, lw=2)
    ax.plot(x, 100 * p, "o", ms=9, color=BLUE, mec="white", mew=2)
    ax.annotate(f"{100*p:.1f}%  (±{100*e:.1f})", (x, 100 * p), xytext=(14, -4), textcoords="offset points",
                color=INK, fontsize=11)
ax.axhline(50, color=INK2, lw=1, ls=(0, (3, 3)))
ax.text(len(runs) - 0.55, 50.6, "even matchup", color=INK2, fontsize=9, ha="right")
ax.set_xticks(list(xs), [r[0] for r in runs], color=INK)
ax.set_ylim(45, 80)
ax.set_xlim(-0.5, len(runs) - 0.3)
ax.set_ylabel("Porfiry win rate (%)", color=INK2)
ax.yaxis.grid(True, color=GRID, lw=1)
ax.set_axisbelow(True)
for s in ("top", "right", "left"):
    ax.spines[s].set_visible(False)
ax.spines["bottom"].set_color(GRID)
ax.tick_params(axis="y", colors=INK2, length=0)
ax.tick_params(axis="x", length=0)
ax.set_title("Porfiry vs Circle of Life (Worlds 2026 #1 Emerald/Amber)\nWin rate stayed near 65-68% through every AI upgrade; bars are 95% intervals",
             loc="left", color=INK, fontsize=12)
fig.tight_layout()
fig.savefig("results/charts/porfiry-vs-circle-of-life-win-rates.png")

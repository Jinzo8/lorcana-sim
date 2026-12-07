"""Build the best-of-3 summary chart as HTML (then screenshot it with shot.js).

Usage: python results/charts/make_bo3_chart.py results/bo3/*.jsonl > results/charts/bo3-summary.html
       node results/charts/shot.js results/charts/bo3-summary.html results/charts/bo3-summary.png
"""
import html
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", ".."))
from analyze_bo3 import SHORT, analyse, load  # noqa: E402

BLUE, ORANGE, MID = (0x25, 0x7d, 0xe0), (0xf4, 0x72, 0x30), (0xef, 0xef, 0xef)


def mix(a, b, t):
    return "#%02x%02x%02x" % tuple(round(x + (y - x) * t) for x, y in zip(a, b))


def div_color(p):   # 0.5 -> gray, 1 -> blue (row deck favored), 0 -> orange
    t = min(1, abs(p - 0.5) / 0.25)
    return mix(MID, BLUE if p >= 0.5 else ORANGE, t)


def main():
    o = analyse(load(sys.argv[1:]))
    decks = o["decks"]
    s = o["series"]
    f = o["first"]
    n_games = f["g1_n"] + f["g2+_n"]
    # ---------- heatmap
    cell, left, top = 92, 190, 120
    W = left + cell * len(decks) + 20
    H = top + cell * len(decks) + 60
    svg = [f'<svg width="{W}" height="{H}" font-family="Inter,Helvetica,Arial,sans-serif">',
           f'<text x="0" y="22" font-size="18" font-weight="600" fill="#191919">Game win % (row deck vs column deck)</text>',
           f'<text x="0" y="44" font-size="13" fill="#666">Blue: row deck favored · orange: row deck behind · cell shows game win % and games played</text>']
    for j, b in enumerate(decks):
        x = left + j * cell + cell / 2
        for k, word in enumerate(SHORT[b].split(" ", 1)):
            svg.append(f'<text x="{x}" y="{top - 30 + 15 * k}" font-size="12" text-anchor="middle" fill="#666">{html.escape(word)}</text>')
    for i, a in enumerate(decks):
        y = top + i * cell
        svg.append(f'<text x="{left - 10}" y="{y + cell / 2 + 4}" font-size="13" text-anchor="end" fill="#191919">{html.escape(SHORT[a])}</text>')
        for j, b in enumerate(decks):
            x = left + j * cell
            v = o["game_matrix"].get(f"{a}|{b}")
            if not v:
                svg.append(f'<rect x="{x + 1}" y="{y + 1}" width="{cell - 2}" height="{cell - 2}" rx="4" fill="#f9f9f9"/>')
                continue
            p = v[0] / v[1]
            svg.append(f'<rect x="{x + 1}" y="{y + 1}" width="{cell - 2}" height="{cell - 2}" rx="4" fill="{div_color(p)}"/>')
            ink = "#ffffff" if abs(p - 0.5) > 0.17 else "#191919"
            svg.append(f'<text x="{x + cell / 2}" y="{y + cell / 2 + 2}" font-size="20" font-weight="600" text-anchor="middle" fill="{ink}">{100 * p:.0f}%</text>')
            svg.append(f'<text x="{x + cell / 2}" y="{y + cell / 2 + 20}" font-size="11" text-anchor="middle" fill="{ink}">n={v[1]}</text>')
    svg.append("</svg>")
    # ---------- going first by deck (dot plot)
    rowh, l2, w2 = 34, 170, 360
    H2 = 70 + rowh * len(decks) + 40
    sv2 = [f'<svg width="{l2 + w2 + 40}" height="{H2}" font-family="Inter,Helvetica,Arial,sans-serif">',
           '<text x="0" y="22" font-size="18" font-weight="600" fill="#191919">Going first vs second (game win %)</text>',
           f'<circle cx="8" cy="44" r="6" fill="#{"%02x%02x%02x" % BLUE}"/><text x="20" y="48" font-size="13" fill="#666">first</text>',
           f'<circle cx="70" cy="44" r="6" fill="#{"%02x%02x%02x" % ORANGE}"/><text x="82" y="48" font-size="13" fill="#666">second</text>']
    def X(p):
        return l2 + (p - 0.2) / 0.6 * w2
    for t in (0.2, 0.35, 0.5, 0.65, 0.8):
        sv2.append(f'<line x1="{X(t)}" x2="{X(t)}" y1="62" y2="{62 + rowh * len(decks)}" stroke="{"#bbb" if t == 0.5 else "#eee"}" stroke-width="1"/>')
        sv2.append(f'<text x="{X(t)}" y="{80 + rowh * len(decks)}" font-size="11" text-anchor="middle" fill="#666">{100 * t:.0f}%</text>')
    for i, d in enumerate(decks):
        v = o["first_by_deck"][d]
        y = 62 + rowh * i + rowh / 2
        pf, ps = v["first_w"] / v["first_n"], v["second_w"] / v["second_n"]
        sv2.append(f'<text x="{l2 - 10}" y="{y + 4}" font-size="13" text-anchor="end" fill="#191919">{html.escape(SHORT[d])}</text>')
        sv2.append(f'<line x1="{X(min(pf, ps))}" x2="{X(max(pf, ps))}" y1="{y}" y2="{y}" stroke="#ccc" stroke-width="2"/>')
        sv2.append(f'<circle cx="{X(ps)}" cy="{y}" r="6" fill="#{"%02x%02x%02x" % ORANGE}" stroke="#fff" stroke-width="2"/>')
        sv2.append(f'<circle cx="{X(pf)}" cy="{y}" r="6" fill="#{"%02x%02x%02x" % BLUE}" stroke="#fff" stroke-width="2"/>')
        sv2.append(f'<text x="{X(max(pf, ps)) + 12}" y="{y + 4}" font-size="11" fill="#666">{100 * (pf - ps):+.0f} pts</text>')
    sv2.append("</svg>")
    # ---------- Porfiry key cards (opening-hand win % delta)
    rows = [r for r in o["cards"].get("porfiry", []) if r["delta"] is not None and r["in_hand"][1] >= 30]
    rows = rows[:4] + rows[-4:]
    l3, w3, rh = 230, 300, 28
    sv3 = [f'<svg width="{l3 + w3 + 60}" height="{70 + rh * len(rows) + 30}" font-family="Inter,Helvetica,Arial,sans-serif">',
           '<text x="0" y="22" font-size="18" font-weight="600" fill="#191919">Porfiry: card in opening hand</text>',
           '<text x="0" y="44" font-size="13" fill="#666">Game win % with the card in the kept hand minus without (pts)</text>']
    zero = l3 + w3 / 2
    sc = (w3 / 2) / 0.15
    sv3.append(f'<line x1="{zero}" x2="{zero}" y1="58" y2="{60 + rh * len(rows)}" stroke="#bbb"/>')
    for i, r in enumerate(rows):
        y = 60 + rh * i
        d = max(-0.15, min(0.15, r["delta"]))
        x0, wdt = (zero, d * sc) if d >= 0 else (zero + d * sc, -d * sc)
        col = "#%02x%02x%02x" % (BLUE if d >= 0 else ORANGE)
        sv3.append(f'<text x="{l3 - 10}" y="{y + rh / 2 + 4}" font-size="12" text-anchor="end" fill="#191919">{html.escape(r["name"])}</text>')
        sv3.append(f'<rect x="{x0}" y="{y + 5}" width="{max(2, wdt)}" height="{rh - 10}" rx="3" fill="{col}"/>')
        tx = zero + d * sc + (6 if d >= 0 else -6)
        sv3.append(f'<text x="{tx}" y="{y + rh / 2 + 4}" font-size="11" text-anchor="{"start" if d >= 0 else "end"}" fill="#666">{100 * r["delta"]:+.0f}</text>')
    sv3.append("</svg>")
    # ---------- stat tiles
    def tile(big, label):
        return (f'<div style="padding:12px 16px;background:#f9f9f9;border-radius:8px;min-width:170px">'
                f'<div style="font-size:28px;font-weight:600;color:#191919">{big}</div>'
                f'<div style="font-size:13px;color:#666;max-width:190px">{label}</div></div>')
    tiles = [
        tile(f"{100 * s['game3'] / s['matches']:.0f}%", "of matches went to game 3"),
        tile(f"{100 * s['g1_winner_wins_match'] / s['matches']:.0f}%", "game 1 winner went on to win the match"),
        tile(f"{100 * f['g1_w'] / f['g1_n']:.0f}%", "first player win rate in game 1 (coin flip)"),
        tile(f"{100 * f['g2+_w'] / f['g2+_n']:.0f}%", "first player win rate in games 2-3 (loser goes first)"),
    ]
    sub = ("Look-ahead AI on both sides; loser of each game goes first in the next. "
           "Circle of Life is under-played by the AI (combo lines), so treat its numbers as a floor")
    page = f"""<!DOCTYPE html><html><head><meta charset="utf-8"><style>
body{{margin:0;padding:28px;background:#fff;font-family:Inter,Helvetica,Arial,sans-serif;width:{W + l2 + w2 + 110}px}}
</style></head><body>
<div style="font-size:24px;font-weight:700;color:#191919">Lorcana sim: {s['matches']} best-of-3 matches, {n_games} games, 6 decks</div>
<div style="font-size:14px;color:#666;margin:4px 0 18px">{sub}</div>
<div style="display:flex;gap:12px;margin-bottom:22px">{''.join(tiles)}</div>
<div style="display:flex;gap:40px;align-items:flex-start">{''.join(svg)}<div style="display:flex;flex-direction:column;gap:24px">{''.join(sv2)}{''.join(sv3)}</div></div>
</body></html>"""
    print(page)


if __name__ == "__main__":
    main()

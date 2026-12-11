"""Summarise several league_season runs (results/league16-ten/season-*/): champions, playoff runs, regular-season
records pooled over seasons, rank spread. Usage: python tools/league_seasons_report.py DIR [DIR ...] > report.md"""
import json, math, re, sys
from collections import defaultdict

dirs = sys.argv[1:]
seasons = []
for d in dirs:
    md = open(f"{d}/standings.md").read()
    seed = re.search(r"# League season (\d+)", md).group(1)
    rows = re.findall(r"^\| (\d+) \| \*\*(.+?)\*\* \| `(.+?)` \| (.+?) \| (\d+)-(\d+)-(\d+) \| ([\d.]+) \| ([+-]\d+) \|$", md, re.M)
    table = [dict(rank=int(r[0]), name=r[1], bot=r[2], deck=r[3], w=int(r[4]), l=int(r[5]), d=int(r[6]), lore=int(r[8])) for r in rows]
    po = {}
    for stage in ("Quarterfinals", "Semifinals", "Final"):
        m = re.search(rf"\*\*{stage}\*\*\n\n((?:- .*\n)+)", md)
        po[stage] = re.findall(r"- \((\d+)\) (.+?) beat \((\d+)\) (.+?), (\d+)-(\d+)", m.group(1)) if m else []
    champ = re.search(r"\*\*Champion: (.+?) \(", md).group(1)
    games = [json.loads(l) for l in open(f"{d}/games.jsonl") if l.strip()]
    seasons.append(dict(dir=d, seed=seed, table=table, po=po, champ=champ, games=games))

names = [r["name"] for r in sorted(seasons[0]["table"], key=lambda r: r["name"])]
info = {r["name"]: r for r in seasons[0]["table"]}
st = defaultdict(lambda: defaultdict(float))
for s in seasons:
    for r in s["table"]:
        a = st[r["name"]]
        a["w"] += r["w"]; a["l"] += r["l"]; a["d"] += r["d"]; a["lore"] += r["lore"]
        a.setdefault("ranks", []).append(r["rank"]) if False else None
        st[r["name"]]["ranks_" + s["seed"]] = r["rank"]
        if r["rank"] <= 8: a["playoffs"] += 1
    for stage, key in (("Quarterfinals", "qf"), ("Semifinals", "sf"), ("Final", "f")):
        for (sw, w, sl, l, a_, b_) in s["po"][stage]:
            st[w][key + "_w"] += 1; st[l][key + "_l"] += 1
            st[w]["po_g_w"] += int(a_); st[w]["po_g_l"] += int(b_)
            st[l]["po_g_w"] += int(b_); st[l]["po_g_l"] += int(a_)
    st[s["champ"]]["titles"] += 1

def ranks(n): return [st[n]["ranks_" + s["seed"]] for s in seasons]
N = len(seasons)
out = []
out.append(f"# {N} league seasons (seeds {', '.join(s['seed'] for s in seasons)})\n")
out.append("## Champions\n\n| season seed | champion | runner-up | final | regular-season #1 |\n|---|---|---|---|---|")
for s in seasons:
    f = s["po"]["Final"][0]
    top = s["table"][0]
    out.append(f"| {s['seed']} | **{f[1]}** ({f[0]}) | {f[3]} ({f[2]}) | {f[4]}-{f[5]} | {top['name']} ({top['w']}-{top['l']}-{top['d']}) |")
out.append("\n## Per entry, pooled over seasons\n")
out.append("Each entry keeps its deck every season, so a bot's line is also its deck's line.\n")
out.append("| entry | bot | deck | titles | finals | semis | playoffs | reg. W-L-D | reg. win % | ranks by season | mean rank | playoff series W-L | playoff games W-L |")
out.append("|---|---|---|---|---|---|---|---|---|---|---|---|---|")
def key(n):
    a = st[n]; g = a["w"] + a["l"] + a["d"]
    return (-a["titles"], -(a["f_w"] + a["f_l"]), -(a["w"] + a["d"] / 2) / max(g, 1))
for n in sorted(names, key=key):
    a = st[n]; g = a["w"] + a["l"] + a["d"]; p = (a["w"] + a["d"] / 2) / g
    se = math.sqrt(p * (1 - p) / g) * 100
    finals = int(a["f_w"] + a["f_l"]); semis = int(a["sf_w"] + a["sf_l"])
    sw = int(a["qf_w"] + a["sf_w"] + a["f_w"]); sl = int(a["qf_l"] + a["sf_l"] + a["f_l"])
    rk = ranks(n)
    out.append(f"| **{n}** | `{info[n]['bot']}` | {info[n]['deck']} | {int(a['titles'])} | {finals} | {semis} | {int(a['playoffs'])} | "
               f"{int(a['w'])}-{int(a['l'])}-{int(a['d'])} | {p*100:.1f} ± {se:.1f} | {' '.join(map(str, rk))} | {sum(rk)/N:.1f} | {sw}-{sl} | {int(a['po_g_w'])}-{int(a['po_g_l'])} |")
# first player, game lengths
reg = [g for s in seasons for g in s["games"] if g["stage"] == "regular"]
fw = sum(1 for g in reg if (g["a_first"] and g["w"] == 1.0) or (not g["a_first"] and g["w"] == 0.0))
po = [g for s in seasons for g in s["games"] if g["stage"] != "regular"]
pfw = sum(1 for g in po if (g["a_first"] and g["w"] == 1.0) or (not g["a_first"] and g["w"] == 0.0))
out.append(f"\nGoing first won {fw} of {len(reg)} regular-season games ({fw/len(reg)*100:.1f}%) and {pfw} of {len(po)} playoff games.")
# rank consistency: Spearman between pairs of seasons
def spear(x, y):
    n = len(x); return 1 - 6 * sum((a - b) ** 2 for a, b in zip(x, y)) / (n * (n * n - 1))
if N > 1:
    cs = [spear(ranks_s1, ranks_s2) for i, s1 in enumerate(seasons) for s2 in seasons[i + 1:]
          for ranks_s1, ranks_s2 in [([st[n]["ranks_" + s1["seed"]] for n in names], [st[n]["ranks_" + s2["seed"]] for n in names])]]
    out.append(f"Rank agreement between seasons (Spearman, mean of {len(cs)} pairs): {sum(cs)/len(cs):.2f} (1 = same order every season, 0 = unrelated).")
# head to head matrix pooled (regular + playoffs)
h = defaultdict(lambda: [0.0, 0])
for s in seasons:
    for g in s["games"]:
        h[(g["a"], g["b"])][0] += g["w"]; h[(g["a"], g["b"])][1] += 1
        h[(g["b"], g["a"])][0] += 1 - g["w"]; h[(g["b"], g["a"])][1] += 1
order = sorted(names, key=key)
out.append("\n## Head to head (all games, row's score / games)\n")
out.append("| | " + " | ".join(n[:8] for n in order) + " |")
out.append("|---" * (len(order) + 1) + "|")
for a_ in order:
    cells = []
    for b_ in order:
        if a_ == b_: cells.append("")
        else:
            sc, gm = h[(a_, b_)]; cells.append(f"{sc:g}/{gm}" if gm else "")
    out.append(f"| **{a_}** | " + " | ".join(cells) + " |")
print("\n".join(out))

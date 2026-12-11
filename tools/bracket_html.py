"""Render a double-elimination league_season run as a self-contained HTML bracket page.
Usage: bracket_html.py ENTRIES RUN_DIR OUT.html "Title" """
import html, json, re, sys
from collections import Counter, defaultdict

SHORT = {"amber-steel-worlds": "Amber/Steel", "princess-aggro-worlds": "Princess", "emerald-steel-mexico": "Emerald/Steel",
         "circle-of-life-worlds": "Circle of Life", "emerald-amethyst-red": "Emerald/Amethyst", "emerald-ruby-sky": "E/R Sky",
         "emerald-ruby-portugal": "E/R Portugal", "detectives-worlds": "Detectives", "amethyst-steel-ccq": "Amethyst/Steel",
         "amethyst-ruby-glasgow": "Amethyst/Ruby", "amber-amethyst-glasgow": "Amber/Amethyst"}
CONTROL = {"circle-of-life-worlds", "emerald-amethyst-red", "emerald-ruby-sky", "emerald-ruby-portugal"}


def stage_key(st):
    if st.startswith("grand"):
        return (3, 1 if "reset" in st else 0)
    m = re.match(r"([wl])b(\d+)", st)
    return (0 if m.group(1) == "w" else 1, int(m.group(2)))


def main():
    entries, run, out, title = sys.argv[1:5]
    E = json.load(open(entries))
    seed = {e["name"]: i + 1 for i, e in enumerate(E)}
    by = {e["name"]: e for e in E}
    ser = defaultdict(list)
    for line in open(run + "/games.jsonl"):
        g = json.loads(line)
        ser[(g["stage"], g["a"], g["b"])].append(g)
    S = []
    for (st, a, b), gs in ser.items():
        gs.sort(key=lambda g: g["g"])
        wa = sum(g["w"] == 1 for g in gs)
        wb = sum(g["w"] == 0 for g in gs)
        w, l = (a, b) if wa > wb else (b, a)
        # k: the series' index within its round (league_season's base seed), which is bracket order
        S.append(dict(st=st, a=a, b=b, wa=wa, wb=wb, w=w, l=l, k=gs[0]["seed"] % 10000 // 100))
    S.sort(key=lambda s: (stage_key(s["st"]), s["k"]))
    # placings: eliminated in the round of their second loss
    losses = Counter()
    out_round = {}
    for s in sorted(S, key=lambda s: stage_key(s["st"])):
        losses[s["l"]] += 1
        if losses[s["l"]] == 2 or (s["st"].startswith("grand") and s is S[-1]):
            out_round[s["l"]] = s["st"]
    last = [s for s in S if s["st"].startswith("grand")][-1]
    champ, runner = last["w"], last["l"]
    # place bands: group eliminated entries by round, later = better
    rounds = sorted({r for r in out_round.values()}, key=stage_key, reverse=True)
    place = {champ: "1"}
    pos = 2
    for r in rounds:
        grp = [n for n, x in out_round.items() if x == r and n != champ]
        if r.startswith("grand"):
            grp = [runner]
        lo, hi = pos, pos + len(grp) - 1
        for n in grp:
            place[n] = str(lo) if lo == hi else f"{lo}-{hi}"
        pos += len(grp)
    rec = defaultdict(lambda: [0, 0, 0, 0])
    for s in S:
        for n, w, l in ((s["a"], s["wa"], s["wb"]), (s["b"], s["wb"], s["wa"])):
            r = rec[n]
            r[0] += w > l
            r[1] += l > w
            r[2] += w
            r[3] += l
    fam = lambda n: n.split("-")[0]
    tool = lambda n: n.split("-", 1)[1] if "-" in n else ""
    # aggregates by family, tool, deck (game wins)
    def agg(key):
        a = defaultdict(lambda: [0, 0, -999])
        for n, r in rec.items():
            k = key(n)
            a[k][0] += r[2]
            a[k][1] += r[3]
            a[k][2] = max(a[k][2], -int(place[n].split("-")[0]))
        return sorted(a.items(), key=lambda kv: -kv[1][0] / max(1, kv[1][0] + kv[1][1]))
    esc = html.escape

    def card(s):
        rows = ""
        for n, sc in ((s["a"], s["wa"]), (s["b"], s["wb"])):
            win = n == s["w"]
            ctl = by[n]["deck"] in CONTROL
            rows += (f'<div class="p{" w" if win else ""}"><span class="sd">{seed[n]}</span>'
                     f'<span class="nm">{esc(n)}<small class="{"c" if ctl else ""}">{esc(SHORT.get(by[n]["deck"], by[n]["deck"]))}</small></span>'
                     f'<b>{sc}</b></div>')
        return f'<div class="m">{rows}</div>'

    def label(st):
        if st.startswith("grand"):
            return "Grand final reset" if "reset" in st else "Grand final"
        k, n = stage_key(st)
        cnt = sum(1 for s in S if s["st"] == st)
        if k == 0:
            return {1: "Winners final", 2: "Winners semis", 4: "Winners quarters"}.get(cnt, f"Winners R{n}")
        return f"Losers R{n}" if not (cnt == 1 and n == max(stage_key(x["st"])[1] for x in S if x["st"].startswith("lb"))) else "Losers final"

    def cols(prefix):
        sts = sorted({s["st"] for s in S if s["st"].startswith(prefix)}, key=stage_key)
        return "".join(f'<div class="col"><h3>{label(st)}</h3><div class="ms">' +
                       "".join(card(s) for s in S if s["st"] == st) + "</div></div>" for st in sts)

    games = sum(len(v) for v in ser.values())
    first = sum((g["a_first"] and g["w"] == 1) or (not g["a_first"] and g["w"] == 0) for v in ser.values() for g in v)
    top = sorted(rec, key=lambda n: (int(place[n].split("-")[0]), seed[n]))
    toprows = "".join(
        f'<tr><td>{place[n]}</td><td><b>{esc(n)}</b></td><td><code>{esc(by[n]["bot"])}</code></td>'
        f'<td>{esc(SHORT.get(by[n]["deck"], by[n]["deck"]))}</td><td>{rec[n][0]}-{rec[n][1]}</td><td>{rec[n][2]}-{rec[n][3]}</td></tr>'
        for n in top)

    def bars(rows, title):
        h = f'<div class="agg"><h3>{title}</h3>'
        for k, (w, l, best) in rows:
            p = w / max(1, w + l)
            h += (f'<div class="bar"><span class="k">{esc(k)}</span><span class="t"><i style="width:{p * 100:.0f}%"></i></span>'
                  f'<span class="v">{p:.0%} <small>({w}-{l}), best {-best}</small></span></div>')
        return h + "</div>"
    aggs = (bars(agg(fam), "By bot") + bars(agg(lambda n: SHORT.get(by[n]["deck"], by[n]["deck"])), "By deck") +
            bars(agg(tool), "By tool"))
    cw, cl = 0, 0
    for s in S:
        ka, kb = by[s["a"]]["deck"] in CONTROL, by[s["b"]]["deck"] in CONTROL
        if ka != kb:
            c_is_a = ka
            cw += s["wa"] if c_is_a else s["wb"]
            cl += s["wb"] if c_is_a else s["wa"]
    ce = by[champ]
    page = f"""<!DOCTYPE html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{esc(title)}</title>
<meta name="claude:search" content="A double-elimination tournament bracket for Lorcana simulator bots: winners and losers bracket columns of best-of-three series with scores, a final placings table and win-rate bars by bot, deck and tool. Like a sports playoff bracket.">
<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Red+Hat+Display:wght@800&family=Red+Hat+Text:wght@400;600&display=swap">
<style>
:root{{color-scheme:dark;--bg:#0b1433;--ink:#eef1ff;--dim:#9aa6d6;--card:#14204a;--line:#2a3a78;--acc:#f7e463;--c:#4fc1c6}}
*{{box-sizing:border-box;min-width:0}}
body{{margin:0;background:var(--bg);color:var(--ink);font:16px/1.5 "Red Hat Text",system-ui,sans-serif;overflow-x:clip}}
header{{padding:28px 20px 8px;max-width:1240px;margin:auto}}
h1{{font:800 clamp(30px,5vw,50px)/1.05 "Red Hat Display",sans-serif;margin:0 0 10px}}
h1 em{{font-style:normal;color:var(--acc)}}
h2{{font:800 24px/1.1 "Red Hat Display",sans-serif;margin:28px 0 12px}}
h3{{font-size:14px;color:var(--dim);margin:0 0 8px;font-weight:600}}
p{{color:var(--dim);max-width:70ch;margin:6px 0}}
section{{max-width:1240px;margin:auto;padding:0 20px 20px}}
.br{{overflow-x:auto;overflow-y:visible;display:flex;align-items:stretch;gap:14px;padding:4px 20px 18px}}
.col{{flex:none;width:230px;display:flex;flex-direction:column}}
.ms{{display:flex;flex-direction:column;justify-content:space-around;gap:8px;flex:1}}
.m{{background:var(--card);border:1px solid var(--line);border-radius:6px;overflow:hidden}}
.p{{display:flex;align-items:center;gap:6px;padding:4px 8px;font-size:13px;color:var(--dim)}}
.p+.p{{border-top:1px solid var(--line)}}
.p.w{{color:var(--ink);font-weight:600}}
.p.w b{{color:var(--acc)}}
.sd{{width:20px;font-size:11px;opacity:.7;text-align:right;flex:none}}
.nm{{flex:1;display:flex;flex-direction:column;line-height:1.2;overflow:hidden}}
.nm small{{font-size:11px;font-weight:400;color:var(--dim)}}
.nm small.c{{color:var(--c)}}
.stats{{display:flex;flex-wrap:wrap;gap:24px;margin:14px 0}}
.stats div b{{display:block;font:800 28px/1.1 "Red Hat Display",sans-serif;color:var(--acc)}}
.stats div span{{font-size:13px;color:var(--dim)}}
.grid{{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,360px),1fr));gap:24px}}
.bar{{display:grid;grid-template-columns:9em minmax(0,1fr) 9.5em;gap:8px;align-items:center;font-size:13px;margin:4px 0}}
.t{{background:var(--line);height:10px;border-radius:5px;overflow:hidden}}
.t i{{display:block;height:100%;background:var(--c)}}
.v small{{color:var(--dim)}}
.scroll{{overflow-x:auto}}
table{{border-collapse:collapse;width:100%;font-size:13px}}
td,th{{padding:5px 8px;border-bottom:1px solid var(--line);text-align:left;white-space:nowrap}}
th{{color:var(--dim);font-weight:600}}
code{{font-size:12px;color:var(--dim)}}
.key{{font-size:13px;color:var(--dim)}} .key i{{color:var(--c);font-style:normal}}
</style></head><body>
<header>
<h1><em>{esc(champ)}</em> wins the {len(E)}-bot bracket</h1>
<p>{esc(ce["bot"])} on {esc(SHORT.get(ce["deck"], ce["deck"]))}, {rec[champ][0]}-{rec[champ][1]} in series. Runner-up {esc(runner)} ({esc(SHORT.get(by[runner]["deck"], by[runner]["deck"]))}). Double elimination, best of three; a second series loss ends a run.</p>
<div class="stats"><div><b>{len(S)}</b><span>series</span></div><div><b>{games}</b><span>games</span></div>
<div><b>{first / games:.0%}</b><span>won by the side going first</span></div>
<div><b>{cw / max(1, cw + cl):.0%}</b><span>control's game share v non-control ({cw}-{cl})</span></div></div>
<p class="key">Winner in white, score in yellow; <i>teal deck</i> = control. Numbers are draw positions. Scroll sideways.</p>
</header>
<section><h2>Winners bracket</h2></section><div class="br">{cols("wb")}</div>
<section><h2>Losers bracket</h2></section><div class="br">{cols("lb")}{cols("grand")}</div>
<section><h2>Who did well</h2><p>Game win rate over every series played; "best" is the best place reached.</p><div class="grid">{aggs}</div>
<h2>Final placings</h2><div class="scroll"><table><thead><tr><th>place</th><th>entry</th><th>bot</th><th>deck</th><th>series</th><th>games</th></tr></thead><tbody>{toprows}</tbody></table></div>
<p>One run of best-of-three series is mostly deck and luck: treat single results as one sample.</p></section>
</body></html>"""
    open(out, "w").write(page)


main()

"""Sealed draft league: random booster pools, bot deckbuilding, Bo3 round robins.

Each event: one Core set (9-14) is picked, every bot opens 6 boosters of it (72 cards), builds a 40+ card deck from
that pool with its own playtesting, then the six bots play a Bo3 round robin (rust bo3_league) with those decks.

Boosters (12 cards, as printed): 6 commons, 3 uncommons, 2 "rare or better" slots, 1 foil slot of any rarity.
Rare-slot odds (community estimates, Ravensburger publishes none): Rare 74.5%, Super Rare 17%, Legendary 8.5%.
Foil slot: Common 50%, Uncommon 30%, Rare 12%, Super Rare 5.5%, Legendary 2.5% (enchanteds count as their card).
Sealed rules (Ravensburger limited): 6 boosters, at least 40 cards, any number of inks, any number of copies you
opened.

Deckbuilding (every bot the same method, but playtested with its own instincts):
  1. Each card in the pool gets a limited-style rating from its stats, keywords and ability text (`rating`).
  2. Candidates. Ink is colourless in Lorcana and sealed allows any number of inks, so three "piles" take the best
     40 of any ink: "best" (rating), "aggro" (rating + cheap lore), "control" (rating + removal and big bodies).
     The rest are focused decks: every 3-ink combination's best cards, curve-capped, topped up to 40 from the best
     fourth ink when short, ranked by rating total (with inkable and early-curve checks); the best go on, up to
     `--cands` candidates in all.
  3. Playtest: the candidates play a round robin against each other (`--test-games` per pair, both seats) piloted
     by the bot's no-search self (STARSCREEN/ZACH/MOOO -> mooo, KRISTON -> kriston, CODY -> cody-search,
     MATT -> matt-search). The candidate with the best win rate is the deck.

Usage:
  python3 scripts/sealed.py run --events 12 --seed 1000 --out results/sealed/run1 [--threads 16] [--sets 9,10,..]
  python3 scripts/sealed.py analyze results/sealed/run1
"""
import argparse
import collections
import itertools
import json
import os
import random
import re
import subprocess
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RUST = os.path.join(ROOT, "rust", "target", "release")
EXE = ".exe" if os.name == "nt" else ""
INKS = ["amber", "amethyst", "emerald", "ruby", "sapphire", "steel"]

# Hayden's tiers as in results/bo3-league/entries-de5.json (the last six-bot double elimination)
ROSTER = [
    {"name": "STARSCREEN", "bot": "starscreen+search:sims=96,cands=6,depth=3,leaf_fund=0.15", "pilot": "mooo"},
    {"name": "KRISTON", "bot": "kriston+search:algo=mcts,iters=300,cands=6,depth=3,leaf_fund=0.15",
     "principles": 2.0, "pilot": "kriston"},
    {"name": "MOOO", "bot": "mooo+search:algo=mcts,iters=100,cands=6,depth=3", "pilot": "mooo"},
    {"name": "ZACH", "bot": "zach+search:leaf=value,sims=36,cands=6,depth=3", "pilot": "mooo"},
    {"name": "CODY", "bot": "cody+search:algo=mcts,iters=30,cands=3,depth=1", "pilot": "cody-search"},
    {"name": "MATT", "bot": "matt+search:sims=12,cands=3,depth=1", "value": 0.0, "policy": True,
     "pilot": "matt-search"},
]

RARE_SLOT = [("Rare", 0.745), ("Super Rare", 0.17), ("Legendary", 0.085)]
FOIL_SLOT = [("Common", 0.50), ("Uncommon", 0.30), ("Rare", 0.12), ("Super Rare", 0.055), ("Legendary", 0.025)]


def load_cards():
    core = json.load(open(os.path.join(ROOT, "lorcana", "data", "core_cards.json"), encoding="utf-8"))["cards"]
    rust = json.load(open(os.path.join(ROOT, "rust", "data", "cards.json"), encoding="utf-8"))
    by_id = {c["id"]: c for c in rust["cards"]}
    out = {}
    for c in core:
        rid = c["id"]
        for _ in range(4):
            if rid in by_id:
                break
            rid = rust["aliases"].get(rid)
            if rid is None:
                break
        if rid is None or rid not in by_id:
            continue
        r = by_id[rid]
        out[c["id"]] = dict(c, rid=rid, kw=r)
    return out


CARDS = None


def cards():
    global CARDS
    if CARDS is None:
        CARDS = load_cards()
    return CARDS


def by_set_rarity():
    t = collections.defaultdict(list)
    for cid, c in cards().items():
        t[(int(cid.split("-")[0]), c["rarity"])].append(cid)
    for k in t:
        t[k].sort(key=lambda i: int(i.split("-")[1]))
    return t


def pick(rng, table):
    x = rng.random()
    for r, p in table:
        x -= p
        if x < 0:
            return r
    return table[-1][0]


def booster(rng, s, t):
    pack = rng.sample(t[(s, "Common")], 6) + rng.sample(t[(s, "Uncommon")], 3)
    for _ in range(2):
        pack.append(rng.choice(t[(s, pick(rng, RARE_SLOT))]))
    pack.append(rng.choice(t[(s, pick(rng, FOIL_SLOT))]))
    return pack


def pool(rng, s, t, packs=6):
    return [c for _ in range(packs) for c in booster(rng, s, t)]


# ---------------------------------------------------------------- rating

REMOVAL = [
    (r"banish (chosen|all|each|up to)", 3.0),
    (r"deal \d+ damage", 2.0),
    (r"return (chosen|up to|all|each).*to (their|its owner's|your) (player's )?hand", 1.5),
    (r"chosen (opposing )?character gets -\d+ \{S\}", 0.8),
    (r"exert chosen", 0.7),
    (r"draw (a card|\d+ cards)", 1.2),
    (r"gain \d+ lore", 1.0),
    (r"loses? \d+ lore", 1.0),
    (r"put .* into your inkwell", 1.0),
    (r"remove up to \d+ damage", 0.6),
]


def rating(c):
    k = c["kw"]
    text = " ".join(c.get("abilities", [])).lower()
    cost = c["cost"]
    named = [a for a in c.get("abilities", []) if re.match(r"^[A-Z][A-Z' ,!?.\-]{3,} ", a)]
    bonus = sum(w for pat, w in REMOVAL if re.search(pat, text))
    if c["type"] == "character":
        v = 1.6 * c["l"] + 0.55 * c["s"] + 0.5 * c["w"] - 0.95 * cost
        v += 1.4 * k["evasive"] + 0.9 * k["ward"] + 0.6 * k["bodyguard"] + 0.7 * k["rush"] + 0.4 * k["support"]
        v += 0.4 * k["alert"] + 0.4 * (k["challenger"] or 0) + 0.8 * (k["resist"] or 0) - 1.5 * k["reckless"]
        v -= 0.4 * k["cant_challenge"]
        if k.get("singer"):
            v += 0.4
        v += 0.6 * len(named) + 0.6 * bonus
        if "can't quest" in text:
            v -= 1.0
        v += 1.2  # a body on the board
    elif c["type"] == "action":
        v = 0.8 + bonus - 0.25 * cost + (0.3 if c.get("song") else 0.0)
    elif c["type"] == "item":
        v = 0.6 + 0.8 * len(named) + 0.6 * bonus - 0.25 * cost
    else:  # location
        v = 0.6 + 1.0 * c["l"] + 0.15 * c["w"] + 0.5 * len(named) + 0.5 * bonus - 0.35 * cost
    return round(v, 3)


# ---------------------------------------------------------------- candidates

CURVE_CAP = {7: 4, 8: 2, 9: 1, 10: 1}  # cards at cost >= 7 (cumulative-ish caps)


def fits(c, inks):
    return set(c["colors"]) <= set(inks)


STYLES = {
    "best": lambda c: 0.0,
    # cheap threats: lore and low cost
    "aggro": lambda c: (0.8 * c["l"] + (1.0 if c["cost"] <= 3 else 0.0) - (1.0 if c["cost"] >= 6 else 0.0))
    if c["type"] == "character" else -0.5,
    # removal and big bodies
    "control": lambda c: sum(w for pat, w in REMOVAL[:4] if re.search(pat, " ".join(c.get("abilities", [])).lower()))
    + (0.8 if c["cost"] >= 5 and c["type"] == "character" else 0.0),
}


def build_deck(pool_ids, inks, size=40, style="best"):
    cs = cards()
    bias = STYLES[style]
    rated = sorted(pool_ids, key=lambda i: -(rating(cs[i]) + bias(cs[i])))
    deck, big, top = [], 0, 0
    for i in rated:
        c = cs[i]
        if not fits(c, inks):
            continue
        if c["cost"] >= 7:
            if big >= 4:
                continue
            big += 1
        if c["cost"] >= 8:
            if top >= 2:
                continue
            top += 1
        deck.append(i)
        if len(deck) == size:
            break
    return deck


def deck_score(deck):
    cs = cards()
    s = sum(rating(cs[i]) for i in deck)
    ink = sum(cs[i]["inkable"] for i in deck)
    s -= 1.5 * max(0, 28 - ink)
    low = sum(cs[i]["cost"] <= 3 for i in deck)
    s -= 1.0 * max(0, 14 - low)
    return s - (40 - len(deck)) * 5


def candidates(pool_ids, n):
    cs = cards()
    out = []
    for trio in itertools.combinations(INKS, 3):
        d = build_deck(pool_ids, trio)
        inks = list(trio)
        if len(d) < 40:  # top up from the best fourth ink
            best = None
            for x in INKS:
                if x in trio:
                    continue
                d4 = build_deck(pool_ids, inks + [x])
                core = [i for i in d4 if fits(cs[i], trio)]
                if len(d4) >= 40 and (best is None or deck_score(d4) > deck_score(best[1])):
                    best = (x, d4)
                del core
            if best:
                inks, d = inks + [best[0]], best[1]
        if len(d) < 40:
            continue
        used = sorted({x for i in d for x in cs[i]["colors"]})
        out.append({"style": "3-ink", "inks": used, "deck": d, "score": round(deck_score(d), 2)})
    # one per distinct ink set
    seen, uniq = set(), []
    for c in sorted(out, key=lambda c: -c["score"]):
        key = (tuple(c["inks"]), tuple(sorted(c["deck"])))
        if key in seen:
            continue
        seen.add(key)
        uniq.append(c)
    # Lorcana ink is colourless and sealed allows any number of inks, so a deck may also just take the best cards
    piles = []
    for st in STYLES:
        d = build_deck(pool_ids, INKS, style=st)
        used = sorted({x for i in d for x in cs[i]["colors"]})
        piles.append({"style": st, "inks": used, "deck": d, "score": round(deck_score(d), 2)})
    return piles + uniq[:max(0, n - len(piles))]


def run_games(jobs, threads):
    p = subprocess.run([os.path.join(RUST, "games" + EXE), "--threads", str(threads)], input="\n".join(json.dumps(j) for j in jobs),
                       capture_output=True, text=True, check=True)
    return [json.loads(l) for l in p.stdout.splitlines() if l.strip()]


def playtest(cands, pilot, games, seed, threads):
    cs = cards()
    jobs = []
    for a, b in itertools.combinations(range(len(cands)), 2):
        for g in range(games):
            first = g % 2
            jobs.append({"id": [a, b, g], "bots": [pilot, pilot], "pol_seeds": [seed + g * 2, seed + g * 2 + 1],
                         "decks": [[cs[i]["rid"] for i in cands[a]["deck"]], [cs[i]["rid"] for i in cands[b]["deck"]]],
                         "seed": seed * 7 + a * 1000 + b * 50 + g, "first": first})
    res = run_games(jobs, threads)
    wins = [0.0] * len(cands)
    played = [0] * len(cands)
    for r in res:
        if "error" in r:
            raise RuntimeError(r)
        a, b, _ = r["id"]
        played[a] += 1
        played[b] += 1
        if r["winner"] is None:
            wins[a] += 0.5
            wins[b] += 0.5
        else:
            wins[[a, b][r["winner"]]] += 1
    for i, c in enumerate(cands):
        c["test_wr"] = round(wins[i] / max(1, played[i]), 3)
    return max(range(len(cands)), key=lambda i: (cands[i]["test_wr"], cands[i]["score"]))


def ids_spec(deck):
    cs = cards()
    cnt = collections.Counter(cs[i]["rid"] for i in deck)
    return "ids:" + ",".join(f"{k}*{v}" for k, v in sorted(cnt.items()))


# ---------------------------------------------------------------- run

def event(k, s, seed, args, out):
    t = by_set_rarity()
    rng = random.Random(seed)
    entries, log = [], []
    for bi, b in enumerate(ROSTER):
        p = pool(rng, s, t)
        cands = candidates(p, args.cands)
        best = playtest(cands, b["pilot"], args.test_games, seed * 10 + bi, args.threads)
        deck = cands[best]["deck"]
        e = {kk: v for kk, v in b.items() if kk != "pilot"}
        e["deck"] = ids_spec(deck)
        entries.append(e)
        log.append({"event": k, "set": s, "bot": b["name"], "pool": p, "cands": [
            {"style": c["style"], "inks": c["inks"], "score": c["score"], "test_wr": c["test_wr"]} for c in cands],
            "pick": best, "style": cands[best]["style"], "inks": cands[best]["inks"], "deck": deck})
        print(f"  {b['name']:<11} {cands[best]['style']:<7} {'/'.join(cands[best]['inks']):<44} test {cands[best]['test_wr']:.2f} "
              f"(of {len(cands)})", flush=True)
    ef = os.path.join(out, f"entries-e{k:02d}.json")
    json.dump(entries, open(ef, "w"), indent=1)
    with open(os.path.join(out, "pools.jsonl"), "a") as f:
        for l in log:
            f.write(json.dumps(l) + "\n")
    gf = os.path.join(out, f"e{k:02d}.jsonl")
    t0 = time.time()
    with open(os.path.join(out, f"e{k:02d}.txt"), "w") as err:
        subprocess.run([os.path.join(RUST, "bo3_league" + EXE), "--entries", ef, "--seed", str(seed), "--rounds",
                        str(args.rounds), "--threads", str(args.threads), "--out", gf], stderr=err, check=True)
    print(f"  league done in {time.time() - t0:.0f}s", flush=True)


def cmd_run(args):
    os.makedirs(args.out, exist_ok=True)
    sets = [int(x) for x in args.sets.split(",")]
    done = {l.split()[0] for l in open(os.path.join(args.out, "done.txt"))} if os.path.exists(
        os.path.join(args.out, "done.txt")) else set()
    for k in range(args.start, args.start + args.events):
        if f"e{k:02d}" in done:
            continue
        s = sets[k % len(sets)]
        seed = args.seed + k * 1000
        print(f"event {k} set {s} seed {seed}", flush=True)
        # drop a half-written event (a sleep or crash mid-event) before redoing it
        with open(os.path.join(args.out, "pools.jsonl"), "a+") as f:
            f.seek(0)
            keep = [l for l in f if json.loads(l)["event"] != k]
        with open(os.path.join(args.out, "pools.jsonl"), "w") as f:
            f.writelines(keep)
        event(k, s, seed, args, args.out)
        with open(os.path.join(args.out, "done.txt"), "a") as f:
            f.write(f"e{k:02d} set {s} seed {seed}\n")


def cmd_analyze(args):
    cs = cards()
    d = args.dir
    pools = [json.loads(l) for l in open(os.path.join(d, "pools.jsonl"))]
    deck_of = {(p["event"], p["bot"]): p for p in pools}
    games, matches = [], []
    for f in sorted(os.listdir(d)):
        m = re.match(r"e(\d+)\.jsonl$", f)
        if not m:
            continue
        k = int(m.group(1))
        for l in open(os.path.join(d, f)):
            g = json.loads(l)
            g["event"] = k
            games.append(g)
    by_match = collections.defaultdict(list)
    for g in games:
        by_match[(g["event"], g["match"])].append(g)
    out = []
    pr = out.append
    events = sorted({g["event"] for g in games})
    pr(f"# Sealed league: {len(events)} events, {len(by_match)} Bo3 matches, {len(games)} games\n")
    # standings
    st = collections.defaultdict(lambda: [0, 0, 0, 0, 0])  # match W, L, D, game W, game L
    ev_pts = collections.defaultdict(lambda: collections.defaultdict(lambda: [0, 0]))
    for (k, m), gs in by_match.items():
        a, b = gs[0]["players"]
        w = collections.Counter(g["winner"] for g in gs)
        for x in (a, b):
            y = b if x == a else a
            st[x][3] += w[x]
            st[x][4] += w[y]
            ev_pts[k][x][1] += w[x] - w[y]
        if w[a] > w[b]:
            st[a][0] += 1; st[b][1] += 1; ev_pts[k][a][0] += 1
        elif w[b] > w[a]:
            st[b][0] += 1; st[a][1] += 1; ev_pts[k][b][0] += 1
        else:
            st[a][2] += 1; st[b][2] += 1
    place = collections.defaultdict(list)
    wins_ev = collections.Counter()
    for k, t in ev_pts.items():
        order = sorted(t, key=lambda x: (-t[x][0], -t[x][1]))
        wins_ev[order[0]] += 1
        for i, x in enumerate(order):
            place[x].append(i + 1)
    pr("## Standings (all events)\n")
    pr("| Bot | Matches W-L-D | Match % | Games W-L | Game % | Event wins | Avg place |")
    pr("|---|---|---|---|---|---|---|")
    for x in sorted(st, key=lambda x: -(st[x][0] + 0.5 * st[x][2]) / max(1, sum(st[x][:3]))):
        mw, ml, md, gw, gl = st[x]
        pr(f"| {x} | {mw}-{ml}-{md} | {100*(mw+0.5*md)/max(1,mw+ml+md):.0f}% | {gw}-{gl} | {100*gw/max(1,gw+gl):.0f}% | "
           f"{wins_ev[x]} | {sum(place[x])/len(place[x]):.2f} |")
    # game-level facts
    decided = [g for g in games if g["winner"]]
    fw = sum(g["winner"] == g["first"] for g in decided)
    pr(f"\nGoing first won {fw}/{len(decided)} ({100*fw/max(1,len(decided)):.0f}%). Draws: {len(games)-len(decided)}. "
       f"Avg game length {sum(g['turns'] for g in games)/len(games):.1f} turns.")
    # per-seat deck facts
    seat = []  # (event, bot, won(1/0/None), deck entry, moves, lore, opp)
    for g in games:
        for i in (0, 1):
            bot = g["players"][i]
            won = None if g["winner"] is None else int(g["winner"] == bot)
            seat.append((g["event"], bot, won, deck_of[(g["event"], bot)], g["moves"][i], g["lore"][i], g))
    def wr(rows):
        r = [x[2] for x in rows if x[2] is not None]
        return sum(r) / max(1, len(r)), len(r)
    pr("\n## Inks\n")
    pr("Game win rate of decks containing each ink (a deck is usually 3-4 inks), and how often bots picked it.\n")
    pr("| Ink | Decks with it | Game % | Games |")
    pr("|---|---|---|---|")
    ndecks = len(pools)
    for ink in INKS:
        rows = [x for x in seat if ink in x[3]["inks"]]
        w, n = wr(rows)
        cnt = sum(ink in p["inks"] for p in pools)
        pr(f"| {ink} | {cnt}/{ndecks} | {100*w:.1f}% | {n} |")
    # main inks: inks with >= 10 cards
    pr("\nBy the deck's main inks (inks with 10+ cards):\n")
    main = collections.defaultdict(list)
    for x in seat:
        cc = collections.Counter(c for i in x[3]["deck"] for c in cs[i]["colors"])
        key = "/".join(sorted(c for c, n in cc.items() if n >= 10))
        main[key].append(x)
    pr("| Main inks | Decks | Game % | Games |")
    pr("|---|---|---|---|")
    for key, rows in sorted(main.items(), key=lambda kv: -wr(kv[1])[0]):
        w, n = wr(rows)
        nd = len({(x[0], x[1]) for x in rows})
        if nd >= 2:
            pr(f"| {key} | {nd} | {100*w:.0f}% | {n} |")
    nink = collections.defaultdict(list)
    for x in seat:
        nink[len(x[3]["inks"])].append(x)
    pr("\nInks per deck: " + ", ".join(f"{k} inks {100*wr(v)[0]:.0f}% ({len({(x[0],x[1]) for x in v})} decks)"
                                        for k, v in sorted(nink.items())))
    # deck features
    pr("\n## What decks that won had\n")
    def feats(p):
        dk = [cs[i] for i in p["deck"]]
        chars = [c for c in dk if c["type"] == "character"]
        return {
            "avg cost": sum(c["cost"] for c in dk) / len(dk),
            "characters": len(chars),
            "actions+songs": sum(c["type"] == "action" for c in dk),
            "items": sum(c["type"] == "item" for c in dk),
            "locations": sum(c["type"] == "location" for c in dk),
            "inkable": sum(c["inkable"] for c in dk),
            "total lore on characters": sum(c["l"] for c in chars),
            "evasive": sum(c["kw"]["evasive"] for c in chars),
            "cost <= 2": sum(c["cost"] <= 2 for c in dk),
            "cost >= 6": sum(c["cost"] >= 6 for c in dk),
            "rares+": sum(c["rarity"] in ("Rare", "Super Rare", "Legendary") for c in dk),
            "legendaries": sum(c["rarity"] == "Legendary" for c in dk),
            "builder rating": sum(rating(c) for c in dk),
            **{f"{ink} cards": sum(ink in c["colors"] for c in dk) for ink in INKS},
        }
    dw = collections.defaultdict(lambda: [0, 0])
    for x in seat:
        if x[2] is None:
            continue
        dw[(x[0], x[1])][0] += x[2]
        dw[(x[0], x[1])][1] += 1
    rows = [(feats(deck_of[k]), w / n, n) for k, (w, n) in dw.items() if n]
    pr("Top third of decks by game win rate vs bottom third (averages per deck):\n")
    rows.sort(key=lambda r: -r[1])
    third = max(1, len(rows) // 3)
    top, bot = rows[:third], rows[-third:]
    pr("| Feature | Top third | Bottom third | Corr. with win % |")
    pr("|---|---|---|---|")
    import statistics
    for f in rows[0][0]:
        xs = [r[0][f] for r in rows]
        ys = [r[1] for r in rows]
        try:
            c = statistics.correlation(xs, ys)
        except statistics.StatisticsError:
            c = float("nan")
        pr(f"| {f} | {sum(r[0][f] for r in top)/len(top):.1f} | {sum(r[0][f] for r in bot)/len(bot):.1f} | {c:+.2f} |")
    # playtest predicted?
    xs = [next(c["test_wr"] for i, c in enumerate(deck_of[k]["cands"]) if i == deck_of[k]["pick"]) for k in dw]
    ys = [dw[k][0] / dw[k][1] for k in dw]
    try:
        pr(f"\nPlaytest win rate of the picked deck vs its league game win rate: corr {statistics.correlation(xs, ys):+.2f}.")
    except statistics.StatisticsError:
        pass
    sty = collections.defaultdict(list)
    for x in seat:
        sty[x[3].get("style", "?")].append(x)
    pr("\nDeck style the bots kept (after playtesting): " + ", ".join(
        f"{k} {len({(x[0], x[1]) for x in v})} decks, {100*wr(v)[0]:.0f}% games" for k, v in sorted(sty.items())))
    # cards
    pr("\n## Cards\n")
    cw = collections.defaultdict(lambda: [0, 0, set()])
    for x in seat:
        if x[2] is None:
            continue
        for cid in set(x[3]["deck"]):
            n = cs[cid]["name"] + " - " + cs[cid]["version"] if cs[cid]["version"] else cs[cid]["name"]
            cw[cid][0] += x[2]
            cw[cid][1] += 1
            cw[cid][2].add((x[0], x[1]))
    base = wr(seat)[0]
    rowsc = []
    for cid, (w, n, ds) in cw.items():
        if len(ds) < args.min_decks:
            continue
        c = cs[cid]
        # shrink toward 50% (8 pseudo-games) so small samples don't top the list
        adj = (w + 4) / (n + 8)
        rowsc.append((adj, w / n, n, len(ds), c))
    rowsc.sort(key=lambda r: -r[0])
    def card_row(r):
        adj, w, n, nd, c = r
        nm = c["name"] + (" - " + c["version"] if c["version"] else "")
        return f"| {nm} | {cid_set(c)} | {'/'.join(c['colors'])} | {c['rarity']} | {c['cost']} | {nd} | {n} | {100*w:.0f}% |"
    def cid_set(c):
        return c["id"].split("-")[0]
    hdr = "| Card | Set | Ink | Rarity | Cost | Decks | Games | Game % |\n|---|---|---|---|---|---|---|---|"
    pr(f"Cards in at least {args.min_decks} decks; game win rate of the decks that ran them (shrunk toward 50%).\n")
    pr("Best:\n\n" + hdr)
    for r in rowsc[:args.top]:
        pr(card_row(r))
    pr("\nWorst:\n\n" + hdr)
    for r in rowsc[-args.top:][::-1]:
        pr(card_row(r))
    rar = collections.defaultdict(list)
    for x in seat:
        if x[2] is None:
            continue
        for cid in x[3]["deck"]:
            rar[cs[cid]["rarity"]].append(x[2])
    pr("\nBy rarity (card-weighted game win rate): " + ", ".join(
        f"{r} {100*sum(v)/len(v):.1f}%" for r, v in sorted(rar.items(), key=lambda kv: -sum(kv[1])/len(kv[1]))))
    # bot play patterns
    pr("\n## Bot play patterns (per game)\n")
    pr("| Bot | Quests | Challenges | Chars played | Ink | First quest turn | Lore when won | Lore when lost |")
    pr("|---|---|---|---|---|---|---|---|")
    for b in sorted({x[1] for x in seat}):
        rows = [x for x in seat if x[1] == b]
        n = len(rows)
        mv = lambda k: sum(x[4][k] for x in rows) / n
        fq = [x[4]["first_quest"] for x in rows if x[4]["first_quest"]]
        lw = [x[5] for x in rows if x[2] == 1]
        ll = [x[5] for x in rows if x[2] == 0]
        pr(f"| {b} | {mv('quest'):.1f} | {mv('challenge'):.1f} | {mv('chars'):.1f} | {mv('ink'):.1f} | "
           f"{sum(fq)/max(1,len(fq)):.1f} | {sum(lw)/max(1,len(lw)):.1f} | {sum(ll)/max(1,len(ll)):.1f} |")
    pr("\nDeck picks per bot (inks):\n")
    for b in [r["name"] for r in ROSTER]:
        ps = [p for p in pools if p["bot"] == b]
        if ps:
            pr(f"- {b}: " + "; ".join(f"e{p['event']} s{p['set']} {'/'.join(i[:3] for i in p['inks'])}" for p in ps))
    text = "\n".join(out) + "\n"
    open(os.path.join(d, "REPORT.md"), "w").write(text)
    print(text)


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run")
    r.add_argument("--events", type=int, default=12)
    r.add_argument("--start", type=int, default=0)
    r.add_argument("--seed", type=int, default=1_000_000)
    r.add_argument("--sets", default="9,10,11,12,13,14")
    r.add_argument("--cands", type=int, default=6)
    r.add_argument("--test-games", type=int, default=16)
    r.add_argument("--rounds", type=int, default=1)
    r.add_argument("--threads", type=int, default=4)
    r.add_argument("--out", required=True)
    z = sub.add_parser("analyze")
    z.add_argument("dir")
    z.add_argument("--min-decks", type=int, default=3)
    z.add_argument("--top", type=int, default=15)
    a = sub.add_parser("pool")
    a.add_argument("--set", type=int, default=14)
    a.add_argument("--seed", type=int, default=1)
    args = ap.parse_args()
    if args.cmd == "run":
        cmd_run(args)
    elif args.cmd == "analyze":
        cmd_analyze(args)
    elif args.cmd == "pool":
        t = by_set_rarity()
        p = pool(random.Random(args.seed), args.set, t)
        cs = cards()
        for i in sorted(p, key=lambda i: -rating(cs[i])):
            c = cs[i]
            print(f"{rating(c):6.2f} {c['rarity']:<10} {'/'.join(c['colors']):<16} {c['cost']} {c['type']:<9} "
                  f"{c['name']} - {c['version']}")
        for c in candidates(p, 6):
            print(c["inks"], c["score"], len(c["deck"]))


if __name__ == "__main__":
    main()

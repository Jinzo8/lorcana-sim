"""Human-likeness scorecard: the same play-style numbers for people and for the AIs, side by side.

People: tools/human_games.py output (decisions.jsonl[.gz] + games.jsonl, e.g. the S14 replays). AIs: games played
here with every real move recorded (moves the look-ahead tries on copies are not). Mulligans of people come from
duels.ink's opener stats (lorcana/data/duels_openers.json, share of opener cards put back), since the replays
don't say how many cards were bottomed.

Numbers per turn (a "turn" is one player's turn; own turn 1 = that player's first turn):
- ink rate by own turn, plays / quests / challenges / abilities per turn, quest share of quests + challenges
- order: quest before the first play when a turn has both; challenge before the first quest when a turn has both
- ink left unspent when passing, share of turns passed with 2+ ink up, cards in hand when passing
- own turn of the first challenge, game length

python tools/style_card.py --human data/human-s14 --ais optimus megatron --games 48 --out results/human-style
python tools/style_card.py --human data/human-s14 --load results/human-style/ai-turns.jsonl   # re-report only
"""
import argparse
import collections
import gzip
import json
import multiprocessing as mp
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

KIND = {"play": "play", "shift": "play", "sing": "play", "quest": "quest", "challenge": "challenge",
        "ability": "ability", "gen_ability": "ability", "move": "move", "boost": "ability", "ink": "ink", "end": "end"}
POOL = ["porfiry", "amber-steel-worlds", "circle-of-life-worlds", "detectives-worlds", "princess-aggro-worlds",
        "emerald-ruby-worlds", "emerald-amethyst-red"]


def own_turn(t, seat, first):
    """Game turn t counts single turns from 1; the first player takes the odd ones."""
    return (t + 1) // 2 if seat == first else t // 2


# ----------------------------------------------------------------------------------------------- people
def _open(path):
    return gzip.open(path, "rt") if path.endswith(".gz") else open(path)


def human_turns(folder, queue=None):
    from lorcana.cards import CARDS, REPRINTS
    games = {}
    for line in open(os.path.join(folder, "games.jsonl")):
        g = json.loads(line)
        q = g.get("quality") or {}
        if not (q.get("exact_moves") and q.get("from_start")):
            continue
        if queue and queue not in (g.get("queue") or ""):
            continue
        games[g["game_id"]] = g
    path = os.path.join(folder, "decisions.jsonl.gz")
    if not os.path.exists(path):
        path = os.path.join(folder, "decisions.jsonl")
    acts = collections.defaultdict(list)
    for line in _open(path):
        d = json.loads(line)
        if d["game_id"] not in games:
            continue
        a = d["action"]
        k = KIND.get(a["kind"])
        if k is None or d.get("turn") is None:
            continue
        acts[(d["game_id"], d["turn"], a.get("seat", d.get("seat")))].append((d.get("i", 0), k, d))
    # the replays' turn numbers are not one counter (the first player's turns are odd, the second player's
    # even but one behind), so number each player's turns by the order they were played
    order = sorted(acts, key=lambda k: (k[0], min(x[0] for x in acts[k])))
    seen = collections.Counter()
    glen = collections.Counter(gid for gid, _, _ in acts)
    out = []
    for key in order:
        gid, t, seat = key
        xs = sorted(acts[key], key=lambda x: x[0])
        seen[(gid, seat)] += 1
        if xs[-1][1] != "end":
            continue                    # turn not seen to its end
        g = games[gid]
        st = xs[-1][2]["state"]["players"][seat]
        st0 = xs[0][2]["state"]["players"][seat]
        ready = sum(1 for c in st0.get("play") or [] if isinstance(c, dict) and c.get("dry") and not c.get("exerted")
                    and getattr(CARDS.get(REPRINTS.get(c.get("id"), c.get("id"))), "type", "") == "character")
        deck = (g["players"][seat].get("deck_label") or "").rstrip("?") or None
        out.append({"src": "people", "game": gid, "deck": deck, "turn": t, "seat": seat,
                    "own": seen[(gid, seat)], "kinds": [k for _, k, _ in xs[:-1]],
                    "unspent": st.get("ink_ready", 0), "len": glen[gid], "ready": ready,
                    # the replay owner's hand is a list of cards, the other player's only a count
                    "hand": st["hand_count"] if "hand_count" in st else len(st.get("hand") or [])})
    return out


def human_mulligan():
    d = json.load(open(os.path.join(ROOT, "lorcana", "data", "duels_openers.json")))
    out = {}
    for deck, cards in d["decks"].items():
        seen = sum(v[1] + v[7] for v in cards.values())
        tossed = sum(v[4] + v[10] for v in cards.values())
        out[deck] = 7.0 * tossed / seen if seen else None
    return out


# ----------------------------------------------------------------------------------------------- AIs
def make_policy(name, seed):
    from lorcana.ai import LookaheadPolicy, GreedyPolicy, HumanPolicy
    from lorcana.mcts import MCTSPolicy
    if name == "optimus":
        return LookaheadPolicy(seed)
    if name == "megatron":
        return MCTSPolicy(seed)
    if name.startswith("megatron-hp"):      # megatron-hp<weight>, e.g. megatron-hp2: human prior on
        return MCTSPolicy(seed, human_prior=float(name[len("megatron-hp"):] or 2))
    if name == "megatron-human":           # human mulligan
        return MCTSPolicy(seed, mull="human")
    if name.startswith("optimus-hl"):      # optimus-hl[<ink_when>[-<cap>]]: human ink timing + play before challenging
        parts = name[len("optimus-hl"):].split("-") if name != "optimus-hl" else []
        iw = float(parts[0]) if parts and parts[0] else 2.0
        cap = float(parts[1]) if len(parts) > 1 else 2.0
        return LookaheadPolicy(seed, ink_when=iw, ink_when_cap=cap, play_first=True)
    if name.startswith("optimus-q"):        # optimus-q<ink_when>: human ink timing, play first, quest-or-home nudge (4)
        iw = float(name[len("optimus-q"):] or 4)
        return LookaheadPolicy(seed, ink_when=iw, ink_when_cap=iw, play_first=True, quest_home=4.0)
    if name == "megatron-q":               # megatron-hl + quest-or-home nudge (4)
        return MCTSPolicy(seed, human_prior=4, human_cap=2, mull="human", play_first=True, quest_home=4.0)
    if name == "megatron-hl":              # every Megatron human option + play before challenging
        return MCTSPolicy(seed, human_prior=4, human_cap=2, mull="human", play_first=True)
    if name == "human":
        return HumanPolicy(seed)
    if name == "greedy":
        return GreedyPolicy(seed)
    if name.startswith("optimus-"):     # optimus-<mull mode>, e.g. optimus-human
        return LookaheadPolicy(seed, mull=name.split("-", 1)[1])
    raise ValueError(name)


def _patch():
    from lorcana.engine import Game
    if getattr(Game, "_style_patched", False):
        return
    _do, _end = Game.do, Game.end_turn

    def ready(self, p):
        if getattr(self, "_style_seen", None) == (self.turn, p):
            return None
        self._style_seen = (self.turn, p)
        return sum(1 for u in self.chars(p) if not self.c(u).exerted and self.c(u).entered_turn < self.turn)

    def do(self, act):
        rec = getattr(self, "_style_rec", None)
        if rec is not None and getattr(self, "_style_owner", None) is self:
            k = KIND.get(act[0])
            if k and k != "end":
                r = ready(self, self.active)
                if r is not None:
                    rec.append((self.turn, self.active, "ready", r, None))
                rec.append((self.turn, self.active, k, None, None))
        return _do(self, act)

    def end_turn(self):     # the engine ends a turn here, not through do(("end",))
        rec = getattr(self, "_style_rec", None)
        if rec is not None and getattr(self, "_style_owner", None) is self:
            p = self.active
            r = ready(self, p)
            if r is not None:
                rec.append((self.turn, p, "ready", r, None))
            rec.append((self.turn, p, "end", self.ink_available(p), len(self.players[p].hand)))
        return _end(self)
    Game.do, Game.end_turn = do, end_turn
    Game._style_patched = True


def one_game(args):
    i, names, decks, seed, first = args
    _patch()
    from lorcana.engine import Game
    from lorcana.decks import DECKS
    pols = [make_policy(names[0], seed * 7 + 1), make_policy(names[1], seed * 7 + 2)]
    g = Game([DECKS[decks[0]], DECKS[decks[1]]], pols, seed=seed, first=first)
    g._style_rec, g._style_owner = [], g
    w = g.play_game()
    by = collections.defaultdict(list)
    ends = {}
    rdy = {}
    for t, p, k, ink, hand in g._style_rec:
        if k == "ready":
            rdy[(t, p)] = ink
        elif k == "end":
            ends[(t, p)] = (ink, hand)
        else:
            by[(t, p)].append(k)
    turns = []
    for (t, p), (ink, hand) in ends.items():
        turns.append({"src": names[p], "game": i, "deck": decks[p], "turn": t, "seat": p, "own": own_turn(t, p, first),
                      "kinds": by.get((t, p), []), "unspent": ink, "hand": hand, "len": g.turn,
                      "ready": rdy.get((t, p), 0)})
    mull = [{"src": names[p], "deck": decks[p], "n": len((g.opening[p] or {}).get("bottomed", []))}
            for p in (0, 1)]
    return turns, mull, w


def ai_games(names, n, jobs=4, seed0=880000):
    """Each AI plays the others and itself? No: names[0] vs names[1] (or a mirror when one name), every deck
    pairing of the pool in turn, both seats and both play orders."""
    a, b = (names + names)[:2]
    pairs = [(x, y) for x in POOL for y in POOL if x < y]
    tasks = []
    for i in range(n):
        da, db = pairs[(i // 4) % len(pairs)]
        swap, first = i % 2, (i // 2) % 2
        nm = [b, a] if swap else [a, b]
        tasks.append((i, nm, [da, db], seed0 + i // 4, first))
    turns, mull = [], []
    with mp.Pool(jobs) as pool:
        for k, (t, m, w) in enumerate(pool.imap_unordered(one_game, tasks)):
            turns += t
            mull += m
            print(f"  game {k + 1}/{n}", flush=True) if (k + 1) % 8 == 0 else None
    return turns, mull


def _mull_one(args):
    name, deck, opp, seed, on_play = args
    from lorcana.engine import Game
    from lorcana.decks import DECKS
    pol = make_policy(name, seed)
    p = 0 if on_play else 1
    pols = [pol, make_policy("greedy", seed + 1)] if p == 0 else [make_policy("greedy", seed + 1), pol]
    decks = [DECKS[deck], DECKS[opp]] if p == 0 else [DECKS[opp], DECKS[deck]]
    g = Game(decks, pols, seed=seed, first=0)
    for q in (0, 1):
        g.draw(q, 7)
    hand = list(g.players[p].hand)
    back = set(pol.mulligan(g, p, list(hand)) or [])
    return name, deck, on_play, [(g.c(u).def_id, u not in back) for u in hand]


def mull_probe(names, n, jobs=4):
    """Deal n opening hands per deck (half on the play) to each AI and record which cards it keeps.
    Opponents rotate over the pool. Only decks with duels.ink per-card data are dealt."""
    have = set(json.load(open(os.path.join(ROOT, "lorcana", "data", "duels_openers.json")))["decks"])
    tasks = []
    for name in names:
        for deck in [d for d in POOL if d in have]:
            opps = [o for o in POOL if o != deck]
            for i in range(n):
                tasks.append((name, deck, opps[i % len(opps)], 990000 + 7919 * i + hash(deck) % 1000, i % 2 == 0))
    with mp.Pool(jobs) as pool:
        return pool.map(_mull_one, tasks, chunksize=4)


def mull_report(rows):
    """Per AI and deck: cards put back per hand, and how far its per-card keep rates are from people's
    (mean |AI keep rate - people's keep rate| over the cards, weighted by how often the card was dealt)."""
    d = json.load(open(os.path.join(ROOT, "lorcana", "data", "duels_openers.json")))["decks"]

    def people_keep(deck, cid, on_play):
        v = d.get(deck, {}).get(cid)
        if not v:
            return None
        n, kept = (v[1], v[2]) if on_play else (v[7], v[8])
        return kept / n if n >= 100 else None
    hm = human_mulligan()
    names = sorted({r[0] for r in rows})
    decks = [x for x in POOL if any(r[1] == x for r in rows)]
    lines = ["| Deck | people: put back | " + " | ".join(f"{a}: put back | {a}: keep-rate gap" for a in names) + " |",
             "| --- | --- |" + " --- | --- |" * len(names)]
    worst = []
    for deck in decks:
        row = [deck, f"{hm.get(deck):.2f}"]
        for a in names:
            rs = [r for r in rows if r[0] == a and r[1] == deck]
            back = sum(sum(1 for _, k in r[3] if not k) for r in rs) / len(rs)
            seen = collections.defaultdict(lambda: [0, 0])
            for _, _, on_play, cards in rs:
                for cid, k in cards:
                    seen[(cid, on_play)][0] += k
                    seen[(cid, on_play)][1] += 1
            num = den = 0.0
            for (cid, on_play), (k, m) in seen.items():
                h = people_keep(deck, cid, on_play)
                if h is None:
                    continue
                num += m * abs(k / m - h)
                den += m
                if m >= 20:
                    worst.append((abs(k / m - h), a, deck, cid, on_play, k / m, h))
            row += [f"{back:.2f}", f"{100 * num / den:.0f} pts" if den else "-"]
        lines.append("| " + " | ".join(row) + " |")
    out = ["## Mulligans: dealt hands", "", "Keep-rate gap: mean |AI keep rate - people's keep rate| per card "
           "(play and draw apart), weighted by how often the card was dealt. People's numbers: duels.ink.", ""]
    out += lines + [""]
    from lorcana.cards import CARDS
    worst.sort(reverse=True)
    out += ["Biggest per-card gaps:", "", "| AI | Deck | Card | Play/draw | AI keeps | People keep |",
            "| --- | --- | --- | --- | --- | --- |"]
    for gap, a, deck, cid, on_play, k, h in worst[:15]:
        nm = CARDS[cid].full_name if cid in CARDS else cid
        out.append(f"| {a} | {deck} | {nm} | {'play' if on_play else 'draw'} | {100 * k:.0f}% | {100 * h:.0f}% |")
    return "\n".join(out) + "\n"


# ----------------------------------------------------------------------------------------------- report
def summarize(turns):
    s = collections.Counter()
    ink_by = collections.defaultdict(lambda: [0, 0])
    first_ch = {}
    lens = {}
    for t in turns:
        ks = t["kinds"]
        s["turns"] += 1
        for k in ("play", "quest", "challenge", "ability"):
            s[k] += ks.count(k)
        b = min(t["own"], 7)
        ink_by[b][0] += "ink" in ks
        ink_by[b][1] += 1
        if "quest" in ks and "play" in ks:
            s["qp"] += 1
            s["q_first"] += ks.index("quest") < ks.index("play")
        if "quest" in ks and "challenge" in ks:
            s["cq"] += 1
            s["c_first"] += ks.index("challenge") < ks.index("quest")
        if "play" in ks and "challenge" in ks:
            s["pc"] += 1
            s["c_before_play"] += ks.index("challenge") < ks.index("play")
        s["unspent"] += t["unspent"] or 0
        s["up2"] += (t["unspent"] or 0) >= 2
        s["hand"] += t["hand"] or 0
        if t.get("ready") is not None:
            s["ready"] += t["ready"]
            s["rq"] += min(ks.count("quest"), t["ready"])
            s["rc"] += min(ks.count("challenge"), t["ready"])
            s["rhome"] += max(0, t["ready"] - ks.count("quest") - ks.count("challenge"))
        g = (t["src"], t["game"])
        lens[g] = t["len"]
        if "challenge" in ks:
            gk = (t["src"], t["game"], t["seat"])
            first_ch[gk] = min(first_ch.get(gk, 99), t["own"])
    n = max(1, s["turns"])
    r = {"turns": s["turns"], "games": len(lens)}
    for k in ("play", "quest", "challenge", "ability"):
        r[k + "/turn"] = s[k] / n
    r["quest share"] = s["quest"] / max(1, s["quest"] + s["challenge"])
    r["quest before play"] = s["q_first"] / max(1, s["qp"])
    r["challenge before quest"] = s["c_first"] / max(1, s["cq"])
    r["challenge before play"] = s["c_before_play"] / max(1, s["pc"])
    r["ink left when passing"] = s["unspent"] / n
    r["passed with 2+ ink"] = s["up2"] / n
    r["hand when passing"] = s["hand"] / n
    r["ready characters at turn start"] = s["ready"] / n
    r["of those: quested"] = s["rq"] / max(1, s["ready"])
    r["of those: challenged"] = s["rc"] / max(1, s["ready"])
    r["of those: stayed home"] = s["rhome"] / max(1, s["ready"])
    for b in range(1, 8):
        x, m = ink_by[b]
        r[f"ink rate turn {b}{'+' if b == 7 else ''}"] = x / m if m else None
    r["first challenge (own turn)"] = (sum(first_ch.values()) / len(first_ch)) if first_ch else None
    r["game length (turns)"] = sum(lens.values()) / max(1, len(lens))
    return r


PCT = {"of those: quested", "of those: challenged", "of those: stayed home", "quest share", "quest before play", "challenge before quest", "challenge before play", "passed with 2+ ink"}


def fmt(k, v):
    if v is None:
        return "-"
    if k in PCT or k.startswith("ink rate"):
        return f"{100 * v:.0f}%"
    if k in ("turns", "games"):
        return f"{v:,}"
    return f"{v:.2f}"


def table(cols, keys):
    names = list(cols)
    lines = ["| | " + " | ".join(names) + " |", "| --- |" + " --- |" * len(names)]
    for k in keys:
        lines.append(f"| {k} | " + " | ".join(fmt(k, cols[c].get(k)) for c in names) + " |")
    return "\n".join(lines)


def report(turns, mull, human_mull, decks_for_people=None):
    cols = collections.OrderedDict()
    srcs = ["people"] + sorted({t["src"] for t in turns if t["src"] != "people"})
    for s in srcs:
        cols[s] = summarize([t for t in turns if t["src"] == s])
    keys = list(next(iter(cols.values())).keys())
    out = ["## Play style per turn (all decks)", "", table(cols, keys), ""]
    # per deck, for decks people's games are labelled with
    for deck in POOL:
        sub = collections.OrderedDict()
        for s in srcs:
            ts = [t for t in turns if t["src"] == s and t["deck"] == deck]
            if len(ts) >= 60:
                sub[s] = summarize(ts)
        if "people" in sub and len(sub) > 1:
            out += [f"### {deck}", "", table(sub, ["turns", "play/turn", "quest/turn", "challenge/turn",
                                                    "quest share", "quest before play", "ink left when passing",
                                                    "ink rate turn 5", "ink rate turn 7+"]), ""]
    # mulligans
    if mull:
        out += ["## Cards put back per opening hand", ""]
        ais = sorted({m["src"] for m in mull})
        lines = ["| Deck | people (duels.ink) | " + " | ".join(ais) + " |", "| --- | --- |" + " --- |" * len(ais)]
        for deck in POOL:
            row = [deck, fmt("x", human_mull.get(deck))]
            for a in ais:
                xs = [m["n"] for m in mull if m["src"] == a and m["deck"] == deck]
                row.append(f"{sum(xs) / len(xs):.2f} ({len(xs)})" if xs else "-")
            lines.append("| " + " | ".join(row) + " |")
        out += lines + [""]
        dist = ["| AI | " + " | ".join(str(i) for i in range(8)) + " |", "| --- |" + " --- |" * 8]
        for a in ais:
            c = collections.Counter(m["n"] for m in mull if m["src"] == a)
            tot = sum(c.values())
            dist.append(f"| {a} | " + " | ".join(f"{100 * c[i] / tot:.0f}%" for i in range(8)) + " |")
        out += ["Put-back count, share of hands:", ""] + dist + [""]
    return "\n".join(out)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--human", default="data/human-s14")
    ap.add_argument("--queue", default=None)
    ap.add_argument("--ais", nargs="*", default=["optimus", "megatron"])
    ap.add_argument("--games", type=int, default=48)
    ap.add_argument("--jobs", type=int, default=4)
    ap.add_argument("--load", nargs="*", default=[], help="ai-turns.jsonl files from earlier runs")
    ap.add_argument("--out", default=None)
    ap.add_argument("--mull", type=int, default=0, help="also deal this many opening hands per deck to each of --mull-ais")
    ap.add_argument("--mull-ais", nargs="*", default=["optimus", "megatron"])
    a = ap.parse_args()
    if a.mull:
        rep = mull_report(mull_probe(a.mull_ais, a.mull, a.jobs))
        print(rep)
        if a.out:
            os.makedirs(a.out, exist_ok=True)
            open(os.path.join(a.out, "mulligan.md"), "w").write(rep)
    turns = human_turns(a.human, a.queue)
    print(f"people: {len(turns)} turns", flush=True)
    ai_t, mull = [], []
    for path in a.load:
        for line in open(path):
            x = json.loads(line)
            (mull if "n" in x else ai_t).append(x)
    if a.games and a.ais:
        t, m = ai_games(a.ais, a.games, a.jobs)
        ai_t += t
        mull += m
        if a.out:
            os.makedirs(a.out, exist_ok=True)
            with open(os.path.join(a.out, f"ai-turns-{'-vs-'.join(a.ais)}.jsonl"), "w") as f:
                for x in t + m:
                    f.write(json.dumps(x) + "\n")
    rep = report(turns + ai_t, mull, human_mulligan())
    print(rep)
    if a.out:
        os.makedirs(a.out, exist_ok=True)
        open(os.path.join(a.out, "scorecard.md"), "w").write(rep + "\n")


if __name__ == "__main__":
    main()

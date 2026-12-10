"""Run a deck_league.py league with full game logs and per-action rule/bot checks, for bug hunting.

    python tools/league_audit.py --games 504 --seed 60000 --out results/bots/audit-60000

Writes <out>/games.jsonl (deck_league row + issues + crash) and <out>/logs/gNNNN.log.gz.
Rule checks come from tools/rules_audit.py (imported for its Game.do patch); bot checks are added here by wrapping
each bot's choose_action: missed lethal, ending the turn with ink + a playable card, skipping ink with inkables.
"""
import argparse, collections, gzip, json, multiprocessing as mp, os, sys, traceback
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
os.chdir(ROOT)
from tools import rules_audit as RA  # noqa: E402  (patches Game.do / Game.clone with invariant checks)
from tools import deck_league as DL  # noqa: E402
import h2h_all as H  # noqa: E402
from lorcana.engine import Game  # noqa: E402
from lorcana.abilities import lore_value  # noqa: E402

OUT = None


class Watch:
    def __init__(self, pol, name):
        self.pol, self.name = pol, name

    def __getattr__(self, k):
        return getattr(self.pol, k)

    def choose_action(self, g, p, actions):
        act = self.pol.choose_action(g, p, actions)
        if getattr(g, "_audit", False):
            if act not in actions:
                RA.flag(g, f"{self.name}: chose an action not in legal_actions", (g.turn, str(act)[:80]))
            if act[0] == "end":
                pl = g.players[p]
                qs = [a[1] for a in actions if a[0] == "quest"]
                tot = pl.lore + sum(max(0, lore_value(g, u)) for u in qs)
                if qs and tot >= 20:
                    RA.flag(g, f"{self.name}: ended turn with lethal quests available", (g.turn, pl.lore, tot))
                plays = [a for a in actions if a[0] in ("play", "shift")]
                if plays and g.ink_available(p) >= 2:
                    RA.flag(g, f"{self.name}: ended turn with 2+ ink and a playable card",
                            (g.turn, g.ink_available(p), g.name(plays[0][1])))
                if any(a[0] == "ink" for a in actions):
                    RA.flag(g, f"{self.name}: ended turn without inking (had inkable)", (g.turn, len(pl.inkwell)))
                if qs:
                    RA.flag(g, f"{self.name}: ended turn with characters able to quest", (g.turn, len(qs)))
        return act


def play(job):
    i, (a, b, da, db, block, first, s) = job
    W = lambda n, sd: type(n.upper(), (Watch,), {})(H.make(H.config(n), sd), n.upper())   # class name = bot (rules_audit labels)
    pols = [W(a, s * 13 + 1), W(b, s * 13 + 2)]
    g = Game([DL.DECKS[da], DL.DECKS[db]], pols, seed=s, first=first, log=True)
    g._audit = True
    RA.ISSUES.clear(); RA.EX.clear()
    err = None
    w = None
    try:
        w = g.play_game()
    except Exception as e:
        err = repr(e)[:300] + " | " + " / ".join(traceback.format_exc().splitlines()[-4:])[:400]
        g.log_lines.append("CRASH: " + err)
    with gzip.open(os.path.join(OUT, "logs", f"g{i:04d}.log.gz"), "wt") as lf:
        lf.write("\n".join(g.log_lines))
    return {"i": i, "bots": [a, b], "decks": [da, db], "first": first, "winner": w, "block": block, "seed": s,
            "turns": sum(len(p.turn_stats) for p in g.players), "lore": [p.lore for p in g.players],
            "turn_stats": [[list(t) for t in p.turn_stats] for p in g.players],
            "issues": dict(RA.ISSUES), "ex": {k: [str(x) for x in v] for k, v in RA.EX.items()}, "crash": err,
            "deck_left": [len(p.deck) for p in g.players]}


def _init(o):
    global OUT
    OUT = o


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--games", type=int, default=504)
    ap.add_argument("--seed", type=int, default=60000)
    ap.add_argument("--procs", type=int, default=os.cpu_count())
    ap.add_argument("--out", required=True)
    ap.add_argument("--assign", default="", help="bot=deck,... (default: deck_league.ASSIGN)")
    A = ap.parse_args()
    assign = dict(x.split("=") for x in A.assign.split(",")) if A.assign else DL.ASSIGN
    os.makedirs(os.path.join(A.out, "logs"), exist_ok=True)
    js = list(enumerate(DL.jobs(assign, A.games, A.seed)))
    js.sort(key=lambda j: -("zach" in j[1][:2]))
    with mp.Pool(A.procs, initializer=_init, initargs=(A.out,)) as pool, open(os.path.join(A.out, "games.jsonl"), "w") as f:
        for n, r in enumerate(pool.imap_unordered(play, js, chunksize=1)):
            f.write(json.dumps(r) + "\n"); f.flush()
            if (n + 1) % 25 == 0:
                print(f"{n + 1}/{len(js)}", file=sys.stderr, flush=True)

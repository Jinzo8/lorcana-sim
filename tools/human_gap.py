"""Where Megatron and Optimus play unlike people: per-turn habits of both AIs in one pairing.

At the end of every turn the active player's position is read before the turn passes:
  inked        did it put a card in the inkwell this turn (hand not empty)
  ink, hand    inkwell and hand size after the turn
  idle_quest   ready characters that could still quest for lore and didn't challenge either (left home)
  castable     a character/item/action it could still pay for, left in hand
  ink_left     ink unspent
Pilots are swapped every other game (same deals), so deck and pilot effects can be told apart.

python tools/human_gap.py 200 out.jsonl [--megatron k=v ...] [--optimus k=v ...]
python tools/human_gap.py --report out.jsonl
"""
import argparse, json, multiprocessing as mp, os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from lorcana.ai import LookaheadPolicy
from lorcana.mcts import MCTSPolicy
from lorcana.decks import EXTRA_DECKS, DECKS
from lorcana.engine import Game

ALL = dict(DECKS, **EXTRA_DECKS)
_end = Game.end_turn
A = None
TL = {}   # id(real game) -> its snapshots (search clones are not in here)


def _snap(self):
    tl = TL.get(id(self))
    if tl is not None:
        p = self.active
        pl = self.players[p]
        acts = self.legal_actions()
        lv = self.lore_value
        quests = {a[1] for a in acts if a[0] == "quest" and lv(a[1]) > 0}
        from lorcana.humanlike import free_quests, ink_target
        tl.append({"p": p, "t": pl.turns_taken, "inked": pl.inked, "hand": len(pl.hand), "ink": len(pl.inkwell),
                   "idle_quest": len(quests), "idle_lore": sum(lv(u) for u in quests),
                   "idle_names": sorted(self.cr(u).d.name for u in quests),
                   "free_idle": len(free_quests(self, p, acts)), "target": ink_target(self, p),
                   "could_ink": any(a[0] == "ink" for a in acts),
                   "castable": len([a for a in acts if a[0] in ("play", "shift", "sing")]),
                   "ink_left": self.ink_available(p), "lore": [self.players[p].lore, self.players[1 - p].lore],
                   "q": pl.quested_turn, "c": pl.challenged_turn, "cp": pl.chars_played})
    return _end(self)


Game.end_turn = _snap


def _kv(items):
    out = {}
    for s in items or []:
        k, v = s.split("=", 1)
        try:
            v = json.loads(v)
        except ValueError:
            pass
        out[k] = v
    return out


def one(i):
    seed = A.seed + i // 2
    swap = i % 2   # 0: Megatron pilots deck A; 1: Megatron pilots deck B (same seed/shuffles)
    da, db = A.deck_a, A.deck_b
    decks = [ALL[da], ALL[db]]
    pols = [MCTSPolicy(seed * 31 + 1, **_kv(A.megatron)), LookaheadPolicy(seed * 31 + 2, **_kv(A.optimus))]
    names = ["Megatron", "Optimus"]
    if swap:
        pols, names = pols[::-1], names[::-1]
    g = Game(decks, pols, seed=seed, first=(i // 4) % 2, log=False)   # seat 0 has deck A
    TL[id(g)] = tl = []
    w = g.play_game()
    TL.pop(id(g), None)
    return {"i": i, "seed": seed, "pilot": names, "deck": [da, db], "first": g.first if hasattr(g, "first") else None,
            "winner": None if w is None else names[w], "turns": g.turn, "tl": tl}


def report(path):
    rows = [json.loads(l) for l in open(path)]
    print(f"{len(rows)} games")
    wins = {}
    for r in rows:
        key = (r["pilot"][0], r["deck"][0])
        wins.setdefault(key, [0, 0])
        wins[key][1] += 1
        wins[key][0] += r["winner"] == r["pilot"][0]
    for (pil, d), (w, n) in sorted(wins.items()):
        print(f"  {pil} on {d} (seat 0) vs the other: {w}/{n} = {w / n:.0%}")
    for who in ("Megatron", "Optimus"):
        per = {}
        for r in rows:
            seat = r["pilot"].index(who)
            for s in r["tl"]:
                if s["p"] != seat or s["t"] > 9:
                    continue
                per.setdefault(s["t"], []).append(s)
        print(f"\n{who}: by own turn  (n, ink, hand, skipped an ink it could make, idle questers, of them unpunishable, castable left, ink left)")
        for t in sorted(per):
            xs = per[t]
            n = len(xs)
            sk = sum(1 for s in xs if s.get("could_ink", not s["inked"] and s["hand"] > 0)) / n
            print(f"  t{t}: {n:4d}  ink {sum(s['ink'] for s in xs) / n:4.2f}  hand {sum(s['hand'] for s in xs) / n:4.2f}"
                  f"  skip {sk:4.0%}  idle {sum(s['idle_quest'] for s in xs) / n:4.2f}"
                  f"  free {sum(s.get('free_idle', 0) for s in xs) / n:4.2f}  cast {sum(s['castable'] > 0 for s in xs) / n:4.0%}  left {sum(s['ink_left'] for s in xs) / n:4.2f}")
        allx = [s for t in per for s in per[t]]
        n = len(allx)
        q = sum(s["q"] for s in allx); c = sum(s["c"] for s in allx)
        print(f"  quest share {q / max(1, q + c):.3f}  ink left/turn {sum(s['ink_left'] for s in allx) / n:.2f}"
              f"  chars/turn {sum(s['cp'] for s in allx) / n:.2f}  idle lore/turn {sum(s['idle_lore'] for s in allx) / n:.2f}")
        idle = {}
        for s in allx:
            for nm in s["idle_names"]:
                idle[nm] = idle.get(nm, 0) + 1
        print("  most often left home:", sorted(idle.items(), key=lambda x: -x[1])[:6])
    print("\nhumans (S14, lorcana/data/human_style.json): quest share 0.664, ink left/turn 0.87, chars/turn 0.94")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("n", nargs="?", type=int)
    ap.add_argument("out", nargs="?")
    ap.add_argument("--report")
    ap.add_argument("--seed", type=int, default=50000)
    ap.add_argument("--deck-a", default="amethyst-steel-ccq")
    ap.add_argument("--deck-b", default="amethyst-ruby-glasgow")
    ap.add_argument("--megatron", nargs="*")
    ap.add_argument("--optimus", nargs="*")
    A = ap.parse_args()
    if A.report:
        report(A.report)
        sys.exit()
    with mp.Pool(initializer=globals().update, initargs=({"A": A},)) as pool, open(A.out, "w") as f:
        for r in pool.imap_unordered(one, range(A.n)):
            f.write(json.dumps(r) + "\n")
            f.flush()
    report(A.out)

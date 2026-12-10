"""Read a folder of game logs (batch.py --logs) and print the numbers behind Lorcana fundamentals for one matchup:
the lore race turn by turn, quest vs challenge, trades, which cards make the lore, and when each side starts questing.

python tools/fundamentals_report.py results/fundamentals/as-vs-princess-logs results/fundamentals/as-vs-princess-zach-200.jsonl

Player 0 is --deck-a in the batch run. "Own turn N" counts a player's own turns (1 = their first turn).
"""
import json, os, re, sys
from collections import Counter, defaultdict

LINE = re.compile(r"^T(\d+) P(\d): (.*)$")
QUEST = re.compile(r"quests with (.+?) \(\+(\d+), now (\d+)\)")
CHAL = re.compile(r"^(.+?) challenges (.+?): deals (\d+), takes (\d+)")
BAN = re.compile(r"^(.+?) is banished")
PLAY = re.compile(r"^plays (.+?) for (\d+)")


def parse(path):
    turns = []          # [(game turn, player, [events])]
    winner = None
    for raw in open(path):
        m = LINE.match(raw.rstrip("\n"))
        if not m:
            continue
        t, p, msg = int(m.group(1)), int(m.group(2)), m.group(3)
        if t == 0:
            continue
        if msg.startswith("GAME OVER"):
            w = re.search(r"P(\d) wins", msg)
            winner = int(w.group(1)) if w else None
            continue
        if not turns or turns[-1][0] != t:
            turns.append((t, p, []))
        turns[-1][2].append(msg.strip())
    return turns, winner


def main(log_dir, results=None):
    first = {}
    if results:
        for line in open(results):
            r = json.loads(line)
            first[r["seed"]] = r["first"]
    games = []
    for fn in sorted(os.listdir(log_dir)):
        if fn.endswith(".txt"):
            turns, w = parse(os.path.join(log_dir, fn))
            games.append((int(fn[:-4]), turns, w))
    n = len(games)
    wins = sum(1 for _, _, w in games if w == 0)
    print(f"{n} games, player 0 won {wins} ({100 * wins / max(1, n):.1f}%)\n")

    # lore after each of a player's own turns, split by win/loss of player 0
    lore_curve = {s: defaultdict(lambda: [[], []]) for s in ("won", "lost")}
    first_quest = [[], []]
    acts = [Counter(), Counter()]           # quests / challenges / plays per player
    lore_by_card = [Counter(), Counter()]
    killed_by = [Counter(), Counter()]      # cards player p banished in challenges (opponent's cards)
    trades = [Counter(), Counter()]         # challenge outcomes for attacker p
    early = [[], []]                        # lore after own turn 3
    for seed, turns, w in games:
        key = "won" if w == 0 else "lost"
        lore, own, fq = [0, 0], [0, 0], [None, None]
        for t, p, ev in turns:
            own[p] += 1
            for i, e in enumerate(ev):
                if (m := QUEST.search(e)):
                    acts[p]["quest"] += 1
                    lore[p] = int(m.group(3))
                    lore_by_card[p][m.group(1)] += int(m.group(2))
                    fq[p] = fq[p] or own[p]
                elif (m := CHAL.match(e)):
                    acts[p]["challenge"] += 1
                    att, dfn = m.group(1), m.group(2)
                    nxt = ev[i + 1:i + 3]
                    att_dead = any(x == f"{att} is banished" for x in nxt)
                    dfn_dead = any(x == f"{dfn} is banished" for x in nxt)
                    trades[p][{(False, True): "clean kill", (True, True): "trade", (True, False): "lost attacker",
                               (False, False): "no kill"}[(att_dead, dfn_dead)]] += 1
                    if dfn_dead:
                        killed_by[p][dfn] += 1
                elif PLAY.match(e):
                    acts[p]["play"] += 1
            lore_curve[key][own[p]][p].append(lore[p])
            if own[p] == 3:
                early[p].append(lore[p])
        for p in (0, 1):
            first_quest[p].append(fq[p] or 99)

    avg = lambda xs: sum(xs) / len(xs) if xs else float("nan")
    print("Lore after each player's own turn N (average), split by whether player 0 won")
    print("| Own turn | P0 lore (P0 won) | P1 lore (P0 won) | P0 lore (P0 lost) | P1 lore (P0 lost) |")
    print("| --- | --- | --- | --- | --- |")
    for k in range(1, 11):
        wv, lv = lore_curve["won"][k], lore_curve["lost"][k]
        print(f"| {k} | {avg(wv[0]):.1f} | {avg(wv[1]):.1f} | {avg(lv[0]):.1f} | {avg(lv[1]):.1f} |")
    print()
    for p in (0, 1):
        fq = first_quest[p]
        print(f"P{p}: first quest on own turn {avg([x for x in fq if x < 99]):.1f} on average "
              f"(never quested in {sum(x == 99 for x in fq)} games); lore after own turn 3: {avg(early[p]):.1f}")
        q, c = acts[p]["quest"], acts[p]["challenge"]
        print(f"    quests {q}, challenges {c}, quest share {q / max(1, q + c):.2f}; plays {acts[p]['play']}")
        tot = sum(trades[p].values())
        print("    challenge outcomes: " + ", ".join(f"{k} {v} ({100 * v / max(1, tot):.0f}%)" for k, v in trades[p].most_common()))
        print("    most lore from: " + ", ".join(f"{k.split(' - ')[0]}/{k.split(' - ')[-1]} {v}" for k, v in lore_by_card[p].most_common(6)))
        print("    most banished (opponent's cards): " + ", ".join(f"{k.split(' - ')[0]}/{k.split(' - ')[-1]} {v}" for k, v in killed_by[p].most_common(6)))
        print()
    # does quest timing decide games?
    print("Player 0 win rate by when player 0 first quested")
    by = defaultdict(lambda: [0, 0])
    for (seed, turns, w), fq in zip(games, first_quest[0]):
        b = "turn 1-2" if fq <= 2 else "turn 3-4" if fq <= 4 else "turn 5+"
        by[b][0] += w == 0
        by[b][1] += 1
    for b in ("turn 1-2", "turn 3-4", "turn 5+"):
        x = by[b]
        print(f"  {b}: {x[0]}/{x[1]} ({100 * x[0] / max(1, x[1]):.0f}%)")


if __name__ == "__main__":
    main(*sys.argv[1:3])

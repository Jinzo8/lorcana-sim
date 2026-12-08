"""Rule and decision audit over series game logs.
python analysis/log_audit.py results/series3000 results/series-v2"""
import gzip, glob, json, os, re, sys
from collections import Counter, defaultdict
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from lorcana.cards import CARDS

BY = {}
for c in CARDS.values():
    BY[f"{c.name} - {c.version}" if c.version else c.name] = c
L = re.compile(r"^T(\d+) P([01]): (.*)$")
flags = defaultdict(list)


def audit(path):
    lines = gzip.open(path, "rt").read().splitlines()
    tag = os.path.basename(path)[:-7]
    ink = [0, 0]; inked_t = {}; spent = Counter(); played_t = defaultdict(list)  # name -> turns played (by player)
    lore = [0, 0]; acted = defaultdict(Counter); prev_t = 0
    for ln in lines:
        if "GAME OVER" in ln:
            ln = ln.split("GAME OVER")[0]
        m = L.match(ln)
        if not m:
            continue
        t, p, s = int(m.group(1)), int(m.group(2)), m.group(3)
        if t != prev_t:
            prev_t = t
        sub = s.startswith("  ")
        st = s.strip()
        if st.startswith("inks ") and not sub:
            nm = st[5:]
            if (t, p) in inked_t:
                flags["two inks in one turn"].append((tag, t, nm))
            inked_t[(t, p)] = 1; ink[p] += 1
            c = BY.get(nm)
            if c and not c.inkable:
                flags["inked an uninkable card"].append((tag, t, nm))
        elif st.startswith("plays ") and " for " in st and not sub:
            nm, cost = st[6:].rsplit(" for ", 1); cost = int(cost)
            spent[(t, p)] += cost
            c = BY.get(nm)
            if c and cost > c.cost:
                flags["paid more than printed cost"].append((tag, t, nm, cost, c.cost))
            played_t[(p, nm)].append(t)
        elif st.startswith("shifts ") and not sub:
            nm = st[7:].split(" onto ")[0]; cost = int(st.rsplit(" for ", 1)[1]); spent[(t, p)] += cost
            played_t[(p, nm)].append(t)
        elif st.startswith("quests with ") and not sub:
            mm = re.match(r"quests with (.+) \(\+(\d+), now (\d+)\)$", st)
            nm, n, now = mm.group(1), int(mm.group(2)), int(mm.group(3))
            if now != lore[p] + n:
                flags["lore total jumps (non-quest lore or bug)"].append((tag, t, nm, lore[p], n, now))
            lore[p] = now
            c = BY.get(nm)
            if c and n == 0:
                flags["quested for 0 lore"].append((tag, t, nm, "P%d" % p))
            if c and n > c.lore + 2:
                flags["quest lore far above printed"].append((tag, t, nm, n, c.lore))
            if played_t.get((p, nm)) and played_t[(p, nm)][-1] == t and c and not c.rush:
                # same name played this turn: only a bug if no other copy was ready
                flags["quest same turn as a copy was played (check drying)"].append((tag, t, nm))
        elif " challenges " in st and ": deals " in st and not sub:
            a, rest = st.split(" challenges ", 1)
            d, nums = rest.split(": deals ")
            da, dd = [int(x) for x in re.findall(r"\d+", nums)[:2]]
            ca, cd = BY.get(a), BY.get(d)
            if played_t.get((p, a)) and played_t[(p, a)][-1] == t and ca and not ca.rush:
                flags["challenged same turn as a copy was played (check drying)"].append((tag, t, a))
            if ca and cd and dd >= ca.willpower and da < cd.willpower:
                flags["AI: suicide challenge (attacker dies, defender lives, printed stats)"].append((tag, t, a, d, da, dd, "P%d" % p))
    for (t, p), v in spent.items():
        avail = ink[p] if True else 0
    return lines


def ink_check(path):
    lines = gzip.open(path, "rt").read().splitlines()
    tag = os.path.basename(path)[:-7]
    ink = [0, 0]; spent = Counter(); cur = None
    for ln in lines:
        m = L.match(ln.split("GAME OVER")[0])
        if not m:
            continue
        t, p, s = int(m.group(1)), int(m.group(2)), m.group(3)
        if s.startswith("inks "):
            ink[p] += 1
        if (s.startswith("plays ") or s.startswith("shifts ")) and " for " in s:
            spent[(t, p)] += int(s.rsplit(" for ", 1)[1])
            if spent[(t, p)] > ink[p]:
                flags["spent more ink than inkwell (ramp/discount or bug)"].append((tag, t, s[:60], spent[(t, p)], ink[p]))


for d in sys.argv[1:]:
    for f in sorted(glob.glob(os.path.join(d, "logs", "*.log.gz"))):
        audit(f); ink_check(f)
for k, v in sorted(flags.items(), key=lambda x: -len(x[1])):
    print(f"\n## {k}: {len(v)}")
    for x in v[:12]:
        print("   ", x)

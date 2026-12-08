"""Rule checks over saved game logs (*.log.gz): a character questing or challenging the turn it was played
(no Rush in these decks), more than one card inked from hand per turn, lore that doesn't add up.
Names that are in both decks are skipped for the drying check (the log doesn't say whose card was banished).

python tools/log_audit.py results/mega-vs-opt-3000/logs
"""
import glob, gzip, os, re, sys
from collections import Counter, defaultdict

LINE = re.compile(r"^T(\d+) P(\d): (.*)$")


def audit(path):
    issues = []
    played = defaultdict(lambda: defaultdict(list))   # player -> name -> [turns played]
    owners = defaultdict(set)
    lines = gzip.open(path, "rt").read().splitlines()
    for l in lines:
        m = LINE.match(l)
        if m and (x := re.match(r"(?:plays|shifts) (.+?) (?:for|onto) ", m.group(3))):
            owners[x.group(1)].add(int(m.group(2)))
    shared = {n for n, o in owners.items() if len(o) > 1}
    inks = Counter()
    lore = {0: 0, 1: 0}
    for l in lines:
        m = LINE.match(l)
        if not m:
            continue
        t, p, msg = int(m.group(1)), int(m.group(2)), m.group(3)
        if msg.startswith("inks "):
            inks[(t, p)] += 1
            if inks[(t, p)] > 1:
                issues.append(f"T{t} P{p} inked twice")
        if x := re.match(r"shifts (.+?) onto (.+?) for ", msg):   # a shifted character keeps the base's dryness
            base = played[p][x.group(2)]
            played[p][x.group(1)].append(base.pop(0) if base else 0)
        elif x := re.match(r"plays (.+?) for ", msg):
            played[p][x.group(1)].append(t)
        if x := re.match(r"(.+?) is banished$", msg):
            n = x.group(1)
            if n not in shared:
                for q in (0, 1):
                    if played[q][n]:
                        played[q][n].pop(0)   # oldest copy (approximation)
                        break
        x = re.match(r"quests with (.+?) \(\+(\d+), now (\d+)\)$", msg) or re.match(r"(.+?) challenges ", msg)
        if x:
            n = x.group(1)
            if n not in shared and played[p][n] and all(tt == t for tt in played[p][n]):
                issues.append(f"T{t} P{p} {n} acts the turn it was played: {msg}")
        if x := re.match(r"quests with (.+?) \(\+(\d+), now (\d+)\)$", msg):
            lore[p] += int(x.group(2))
            if lore[p] != int(x.group(3)):
                lore[p] = int(x.group(3))   # other lore sources (none expected in these decks)
                issues.append(f"T{t} P{p} lore jumped to {x.group(3)}")
    return issues


if __name__ == "__main__":
    files = sorted(glob.glob(os.path.join(sys.argv[1], "*.log.gz")))
    bad = 0
    kinds = Counter()
    for f in files:
        iss = audit(f)
        if iss:
            bad += 1
            for i in iss:
                kinds[re.sub(r"T\d+ P\d ", "", i).split(":")[0][:60]] += 1
            if bad <= 5:
                print(os.path.basename(f), iss[:3])
    print(f"{len(files)} logs, {bad} with issues")
    for k, v in kinds.most_common(15):
        print(f"  {v:4d}  {k}")

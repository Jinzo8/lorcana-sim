"""How a circle run's Emerald/Ruby hero used the Rivera Family Photo -> The Torn Corner line (games with --events).

    python tools/photo_line_stats.py RUN/games.jsonl [RUN2/games.jsonl ...]

Per run: Photo down on own turn 1 / by own turn 2, Photo uses a game, The Torn Corner cast from hand, games where
the Corner drew cards but was never cast (it came into play free off the Photo's mill; the engine logs no event),
Corner draws a game, Corner inked, Corner sent back in the mulligan, and the win rate.
"""
import json
import sys

PHOTO, TORN = "14-132", "14-133"


def stats(path):
    n = wins = 0
    t1 = t2 = photo_use = torn_cast = torn_free = torn_use = torn_ink = torn_mull = 0
    for line in open(path):
        g = json.loads(line)
        h = g["hero"]
        ev = [e for e in g.get("events", []) if e[0] == h]
        if not g.get("events"):
            continue
        n += 1
        wins += g["winner"] == h
        first = g["first"] == h
        own = lambda t: (t + 1) // 2 if first else t // 2  # noqa: E731
        photo_turns = [own(e[1]) for e in ev if e[2] == "play" and e[3] == PHOTO]
        if photo_turns and min(photo_turns) <= 1:
            t1 += 1
        if photo_turns and min(photo_turns) <= 2:
            t2 += 1
        photo_use += sum(1 for e in ev if e[2] == "gen_ability" and e[3] == PHOTO)
        torn_cast += sum(1 for e in ev if e[2] == "play" and e[3] == TORN)
        uses = sum(1 for e in ev if e[2] == "gen_ability" and e[3] == TORN)
        casts = sum(1 for e in ev if e[2] == "play" and e[3] == TORN)
        torn_free += uses > 0 and casts == 0  # the Corner drew, never cast: it came off the Photo's mill
        torn_use += uses
        torn_ink += sum(1 for e in ev if e[2] == "ink" and e[3] == TORN)
        torn_mull += sum(e[4].count(TORN) for e in ev if e[2] == "mull")
    if not n:
        return f"{path}: no games with events"
    f = lambda x: f"{x / n:.2f}"  # noqa: E731
    return (f"{path}\n  games {n}  win {100 * wins / n:.1f}%  Photo turn 1 {100 * t1 / n:.0f}%  by turn 2 {100 * t2 / n:.0f}%"
            f"  Photo uses/g {f(photo_use)}\n  Corner: cast from hand/g {f(torn_cast)}  games with a Corner never cast but used {100 * torn_free / n:.0f}%"
            f"  draws/g {f(torn_use)}  inked/g {f(torn_ink)}  sent back in mulligan/g {f(torn_mull)}")


if __name__ == "__main__":
    for p in sys.argv[1:]:
        print(stats(p))

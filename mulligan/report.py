"""Readable mulligan guidance from the fitted hand models (lorcana/mulligan_weights.json).

python -m mulligan.report [--hands 3000] [--out results/mulligan/keep-values.md]
Keep value of a card = win chance of a hand holding it minus the average win chance after swapping
that one card for a random card from the deck, averaged over random hands that hold it (points).
"""
import argparse, random
from collections import Counter, defaultdict
from lorcana.cards import CARDS
from lorcana.decks import DECKS
from lorcana.mulligan import HandModel, choose_bottom

SHORT = {"porfiry": "Porfiry", "porfiry-v1": "Porfiry v1", "amber-steel-worlds": "Amber/Steel",
         "lilo-stitch-songs": "Lilo & Stitch", "circle-of-life-worlds": "Circle of Life"}


def keep_values(deck, opp, first, hands, rng):
    m = HandModel(deck, opp)
    ids = DECKS[deck]
    tot, n = defaultdict(float), Counter()
    for _ in range(hands):
        lib = list(ids); rng.shuffle(lib)
        hand, rest = lib[:7], lib[7:]
        base = m.win_prob(hand, first)
        for i, c in enumerate(hand):
            if c in hand[:i]:
                continue
            reps = rng.sample(rest, 8)
            alt = sum(m.win_prob(hand[:i] + hand[i + 1:] + [r], first) for r in reps) / len(reps)
            tot[c] += base - alt; n[c] += 1
    return {c: 100 * tot[c] / n[c] for c in n}


def mull_stats(deck, opp, first, hands, rng):
    sent = Counter(); bottomed = Counter(); seen = Counter(); gain = 0.0
    for _ in range(hands):
        lib = list(DECKS[deck]); rng.shuffle(lib)
        hand, rest = lib[:7], lib[7:]
        back, v = choose_bottom(hand, rest, first, deck, opp, samples=32, rng=rng)
        sent[len(back)] += 1
        gain += v - HandModel(deck, opp).win_prob(hand, first)
        for c in set(hand):
            seen[c] += 1
        for c in {hand[i] for i in back}:
            bottomed[c] += 1
    return sent, {c: 100 * bottomed[c] / seen[c] for c in seen}, 100 * gain / hands


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--hands", type=int, default=3000)
    ap.add_argument("--mull-hands", type=int, default=300)
    ap.add_argument("--out", default="results/mulligan/keep-values.md")
    a = ap.parse_args()
    rng = random.Random(1)
    L = []
    for deck in DECKS:
        L.append(f"\n## {SHORT[deck]}\n")
        kv = {f: keep_values(deck, None, f, a.hands, rng) for f in (1, 0)}
        L.append("Opponent unknown (game 1). Keep value in win-rate points; negative = send it back.\n")
        L.append("| Card | Cost | Ink | On the play | On the draw | Sent back (play/draw) |")
        L.append("| --- | --- | --- | --- | --- | --- |")
        st = {f: mull_stats(deck, None, f, a.mull_hands, rng) for f in (1, 0)}
        for c in sorted(kv[1], key=lambda c: -(kv[1][c] + kv[0].get(c, 0))):
            d = CARDS[c]
            L.append(f"| {d.full_name} | {d.cost} | {'yes' if d.inkable else 'no'} | {kv[1][c]:+.1f} | {kv[0].get(c, 0):+.1f} | "
                     f"{st[1][1].get(c, 0):.0f}% / {st[0][1].get(c, 0):.0f}% |")
        for f in (1, 0):
            s, _, g = st[f]
            tot = sum(s.values())
            L.append(f"\n{'On the play' if f else 'On the draw'}: keeps 7 in {100*s[0]/tot:.0f}% of hands; "
                     + ", ".join(f"sends back {k}: {100*v/tot:.0f}%" for k, v in sorted(s.items()) if k)
                     + f". Predicted gain over keeping every hand: {g:+.1f} pts.")
        L.append("\nBy opponent (average of play and draw; cards whose keep value moves 2+ points from game 1):\n")
        for opp in DECKS:
            kvo = {f: keep_values(deck, opp, f, a.hands // 2, rng) for f in (1, 0)}
            diffs = []
            for c in kvo[1]:
                if c not in kvo[0] or c not in kv[0] or c not in kv[1]:
                    continue
                o = (kvo[1][c] + kvo[0][c]) / 2
                b = (kv[1][c] + kv[0][c]) / 2
                if abs(o - b) >= 2:
                    diffs.append((o - b, c, o))
            diffs.sort()
            txt = "; ".join(f"{CARDS[c].full_name} {o:+.1f} ({dd:+.1f})" for dd, c, o in diffs) or "same as game 1"
            L.append(f"- vs {SHORT[opp]}: {txt}")
        print("\n".join(L[-40:]), flush=True)
    open(a.out, "w").write("# Learned mulligan: keep values per card\n" + "\n".join(L) + "\n")


if __name__ == "__main__":
    main()

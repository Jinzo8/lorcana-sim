"""AI players.

GreedyPolicy: for every decision in the main phase it tries each legal action on a
copy of the game, scores the result with a heuristic evaluation, and takes the best
action until ending the turn scores highest. Choices inside effects use simple rules.
"""
import math
import random

from .engine import WIN_LORE, GameOver, Game
from .abilities import challenge_damage, shielded


# --------------------------------------------------------------- evaluation
# Evaluation weights live in eval_weights.json (tuned by self-play, see tune_spsa.py) so other AI work
# can read and extend them without touching this file. A policy can carry its own set (GreedyPolicy.w).
import json as _json
import os as _os

WEIGHTS_FILE = _os.path.join(_os.path.dirname(__file__), "eval_weights.json")
# PR #2 hand-picked values; used for any key the JSON file does not set.
BASE_W = {"lore_h": 2.0, "race": 6.0, "opp_mult": 1.0, "threat_ahead": 0.65, "threat_behind": 0.45,
          "hand": 0.8, "shield": 0.0, "ink": 0.7, "opp_threat": 0.5,
          "lore_lin": 3.0, "lore_sq": 0.08, "race_cap": 4.0, "race_future": 0.6,
          "c_lore": 1.6, "c_str": 0.35, "c_wp": 0.3, "c_cost": 0.25, "ink_drop": 0.4, "ink_over7": 0.15, "combo": 0.0,
          "combo14": 1.0, "retro": 0.0, "retro_keep": 0.0,
          "combo_value": 0.5, "c_abil": 0.0, "tag_keep": 0.0}


def load_weights(path=WEIGHTS_FILE):
    w = dict(BASE_W)
    if path and _os.path.exists(path):
        with open(path) as f:
            w.update({k: v for k, v in _json.load(f).items() if not k.startswith("_")})
    return w


DEFAULT_W = load_weights()
W = dict(DEFAULT_W)


# Circle of Life (Emerald/Amber) combo pieces
MMS, WITHER, CIRCLE, PHILLIP, CHART_TOPPER = "10-97", "13-101", "9-26", "9-73", "9-77"
COMBO_SETUP = {MMS, WITHER, CIRCLE}
COMBO_PAYOFF = {WITHER, CIRCLE, PHILLIP, MMS}


def _act_card(g, a):
    if a[0] in ("play", "sing", "shift"):
        return g.c(a[1]).def_id
    return None


def is_combo_setup(g, a):
    """Actions whose payoff usually comes from the next action this turn:
    Malicious, Mean, and Scary (damage everything) -> To Wither a Flower / Prince Phillip,
    To Wither a Flower -> Prince Phillip, Circle of Life -> reanimated Phillip,
    Max Goof Chart Topper quest -> replayed song from discard."""
    if _act_card(g, a) in COMBO_SETUP:
        return True
    return a[0] == "quest" and g.c(a[1]).def_id == CHART_TOPPER


# --------------------------------------------------------------- set 14 (Hyperia City) combos
# Two-play lines from the set 14 meta whose set-up play looks poor on its own, so the one-step ranking
# misses it. combo14_payoff(set-up) returns a test for the payoff actions; the AI then scores the set-up
# by its best payoff this turn. Cards by full name (alt-art ids share it). Sources: docs/set14-combos.md.
AFTER_CHAR = {"Judy Hopps - Always Vigilant", "Judy Hopps - Day Camp Instructor", "Clawhauser - Safety Officer",
              "Nick Wilde - Toy Drive Officer"}       # need another character played this turn
RAGING_FIRE = "Strength of a Raging Fire"              # damage = number of your characters
PINGERS = {"Don Karnage - Debonair Pirate", "Berlioz - Tiny Rascal", "Pirate Plane", "Malicious, Mean, and Scary",
           "Horace - Clumsy Clod"}
DAMAGED_PAYOFF = {"Prince Phillip - Vanquisher of Foes", "To Wither a Flower", "Horace - Clumsy Clod", "Air Drop",
                  "Mim's Malice", "Shere Khan - Fearsome Tiger"}
FINISHERS = {"Air Drop", "Horace - Clumsy Clod", "Berlioz - Tiny Rascal", "Pirate Plane", "Mim's Malice",
             "Jousting Match", "Angel - Experiment 624"}   # finish a character a challenge left damaged
# ink the only playable card when the hand holds a card above our ink + 1 (Rust BotConfig ink_reach)
INK_REACH = True

REDUCERS = {"Pluto - Friendly Pooch", "Grandmother Willow - Ancient Advisor", "Aurora - Holding Court"}
DROP_MAKERS = {"Shere Khan - Opportunistic Tycoon", "Merlin - Ink Drop Tinkerer", "Baymax - Lab Assistant",
               "Fred - Awesome Boss", "Meilin Lee - Ecstatic Fan", "Mickey Mouse - Best in Town"}
DROP_PAYOFF = {"Jousting Match", "Wasabi - Future Thinker", "Madam Mim - Resourceful Trickster",
               "Madam Mim - Bauble Chaser", "Sir Kay - Determined to Win", "Wasabi - Called into Battle"}
MILLERS = {"Rivera Family Photo", "Héctor Rivera - Street Musician", "Though I Have to Say Goodbye"}
DISCARD10 = {"Dante - Loyal Alebrije", "Dante - Strange and Endearing", "Pepita - Imelda's Right Hand",
             "Everyone Knows Juanita", "Rivera Family Photo"}
SONG_PAYOFF = {"Aurora - Delightful Musician"}           # returns a song (cost <= 3) played this turn
SONG_SINGERS = {"Miguel Rivera - Street Musician", "Héctor Rivera - Gone to Pieces", "Powerline - Megastar",
                "Meilin Lee - Ecstatic Fan"}            # in play: want a song played / in discard
GARGOYLE_ENABLERS = {"Demona - Imperious Spellcaster", "Goliath - Transformed Warrior",
                     "Demona - Scourge of the Wyvern Clan", "Shere Khan - Khan Industries CEO"}


def _nm(g, u):
    return g.cr(u).d.full_name   # read-only: cr() skips the copy-on-write copy


def _act_name(g, a):
    """Full name of the card an action uses (played, sung, shifted, activated, questing or challenging)."""
    if a[0] in ("play", "sing", "shift", "ability", "gen_ability", "quest", "challenge") and len(a) > 1:
        return _nm(g, a[1])
    return None


def combo14_payoff(g, p, a):
    """If `a` sets up a set 14 combo that a card we hold or have in play can cash in this turn, return a
    test (h, b) -> bool for the payoff actions; otherwise None."""
    name = _act_name(g, a)
    if name is None:
        return None
    pl = g.players[p]
    d = g.c(a[1]).d
    hand = {_nm(g, u) for u in pl.hand if u != a[1]}
    board = {_nm(g, u) for u in pl.play}
    is_play = a[0] in ("play", "shift")
    tests = []
    is_ = lambda names: (lambda h, b: _act_name(h, b) in names and b[0] in ("play", "shift", "sing"))
    # 1. any character first, then a "played another character this turn" card (Judy, Clawhauser, Nick)
    if is_play and d.type == "character" and name not in AFTER_CHAR and pl.chars_played == 0 and hand & AFTER_CHAR:
        tests.append(is_(AFTER_CHAR))
    # 2. go wide, then Strength of a Raging Fire (damage = number of your characters)
    if is_play and d.type == "character" and RAGING_FIRE in hand:
        tests.append(is_({RAGING_FIRE}))
    # 3. damage everything / ping, then the "damaged" payoffs or a challenge into the softened character
    if is_play and name in PINGERS or a[0] == "sing" and name in PINGERS:
        tests.append(lambda h, b: _act_name(h, b) in DAMAGED_PAYOFF and b[0] != "challenge" or b[0] == "challenge")
    # 4. challenge first, then finish the survivor (Air Drop, Horace, Berlioz, Jousting Match, ...)
    if a[0] == "challenge" and hand & FINISHERS:
        tests.append(is_(FINISHERS))
    # 5. Don Karnage - Khan's Courier, then shift Don Karnage - Debonair Pirate onto it for 4
    if is_play and name == "Don Karnage - Khan's Courier" and "Don Karnage - Debonair Pirate" in hand:
        tests.append(lambda h, b: b[0] == "shift" and _act_name(h, b) == "Don Karnage - Debonair Pirate")
    # 6. cost reducers (Pluto, Grandmother Willow, Aurora quest), then a bigger character (Elinor turn 3)
    if name in REDUCERS and (a[0] in ("ability", "gen_ability") or is_play or a[0] == "quest"):
        tests.append(lambda h, b: b[0] in ("play", "shift") and h.c(b[1]).d.type == "character" and h.c(b[1]).d.cost >= 2)
    # 7. songs: a cheap song, then Aurora returns it; any song with Miguel / Héctor / Powerline / Meilin out,
    #    then quest or sing again
    if d.song and (a[0] == "sing" or is_play):
        if d.cost <= 3 and hand & SONG_PAYOFF:
            tests.append(is_(SONG_PAYOFF))
        if board & SONG_SINGERS:
            tests.append(lambda h, b: b[0] in ("quest", "sing") or _act_name(h, b) in DROP_PAYOFF)
    # 8. Max Goof - Karaoke Star discards a song, then Max Goof - Chart Topper quests and replays it
    if is_play and name == "Max Goof - Karaoke Star" and "Max Goof - Chart Topper" in board:
        tests.append(lambda h, b: b[0] == "quest" and _act_name(h, b) == "Max Goof - Chart Topper")
    # 9. ink drop makers, then the cards that want a drop removed / held
    if name in DROP_MAKERS and is_play and hand & DROP_PAYOFF:
        tests.append(is_(DROP_PAYOFF))
    # 10. Coco discard: mill toward 10 cards, then the 10+ discard payoffs
    if name in MILLERS and len(pl.discard) >= 6 and (hand | board) & DISCARD10:
        tests.append(lambda h, b: _act_name(h, b) in DISCARD10)
    # 11. Gargoyles / CEO: give Rush+Evasive, exert their board, or let a character hit ready ones -> challenge
    if name in GARGOYLE_ENABLERS:
        tests.append(lambda h, b: b[0] in ("challenge", "quest"))
    if not tests:
        return None
    return lambda h, b: any(t(h, b) for t in tests)


def toulouse_lock_value(g, p):
    """Toulouse - Rough and Tumble: opponents can't play actions until our next turn. Worth more the more
    actions the opponent has shown (public discard), e.g. Circle of Life's Malicious / Wither / Circle."""
    o = g.opp(p)
    if g.players[o].no_actions_until != p:
        return 0.0
    seen = sum(1 for u in g.players[o].discard if g.c(u).d.type == "action")
    return min(4, seen) * 0.5


def stone_by_day_penalty(g, p):
    """Gargoyles with Stone by Day can't ready while their owner holds 3+ cards."""
    if len(g.players[p].hand) < 3 or any(_nm(g, u) == "Angela - Night Warrior" for u in g.chars(p)):
        return 0.0
    return sum(0.5 * char_value(g, u) for u in g.chars(p)
               if g.cr(u).exerted and "STONE BY DAY" in g.c(u).d.text.upper())


def char_value(g, u, h=0.0):
    c = g.cr(u)
    d = c.d
    remaining = max(0, g.willpower(u) - c.damage)
    v = ((W["c_lore"] + W["lore_h"] * h) * g.lore_value(u) + W["c_str"] * d.strength
         + W["c_wp"] * remaining + W["c_cost"] * d.cost)
    if W.get("c_abil"):
        v += W["c_abil"] * ability_value(d.id)
    return v


# Ability-aware value (roadmap step 7): what a character keeps doing while it stays in play, read from its typed
# effect IR (lorcana/ir.py tags). One-shot effects (play triggers, actions) are already spent once it is on the
# board, so only repeating effects and keywords count. Off while W["c_abil"] is 0.
ABIL_W = {"engine": 0.8, "aura": 0.5, "ready": 0.3, "ward": 0.6, "bodyguard": 0.3, "support": 0.3,
          "challenger": 0.1, "resist": 0.4, "evasive": 0.5, "singer": 0.1}
_ABIL_CACHE = {}
_KEEP_CACHE = {}


def _tags(def_id):
    from . import ir
    try:
        return ir.tags(ir.card_ir(def_id))
    except Exception:   # a card the IR can't build (unknown id in a test deck): no ability value
        return {}


def ability_value(def_id):
    """Board value of a character's repeating abilities and keywords, from its IR tags (cached per card)."""
    v = _ABIL_CACHE.get(def_id)
    if v is None:
        t = _tags(def_id)
        v = _ABIL_CACHE[def_id] = sum(ABIL_W[k] * min(x, 4.0) for k, x in t.items() if k in ABIL_W)
    return v


def tag_keep_value(def_id):
    """Keep value (not inking) for a card whose text removes, draws or cheats out cards, from its IR tags: the
    generic form of the hand-written KEY_CARDS list, for the cards that list doesn't name."""
    v = _KEEP_CACHE.get(def_id)
    if v is None:
        t = _tags(def_id)
        v = _KEEP_CACHE[def_id] = min(3.0, t.get("removal", 0) / 3 + 0.5 * t.get("draw", 0) + t.get("cheat", 0)
                                      + 0.5 * t.get("bounce", 0) / 2 + 0.5 * t.get("card_advantage", 0))
    return v


RETRO_DEVICE = "11-100"


def retro_potential(g, p):
    """Retro Evolution Device in play (ready next turn): the best upgrade it could make from our board and
    hand (banish a character, play one costing up to 2 more for free, e.g. Olaf -> Leviathan,
    Milo -> Phillip), so the look-ahead sees why the device and the upgrade targets are worth holding."""
    pl = g.players[p]
    if not any(g.cr(u).def_id == RETRO_DEVICE for u in pl.play):
        return 0.0
    hand = [g.cr(h).d for h in pl.hand if g.cr(h).d.type == "character"]
    best = 0.0
    for u in g.chars(p):
        cap = g.cr(u).d.cost + 2
        lost = char_value(g, u)
        for d in hand:
            if d.cost <= cap:
                best = max(best, char_value_static(d) - lost)
    return min(best, 6.0)


def char_value_static(d):
    """Value of a card definition independent of board state (for hand decisions)."""
    if d.type == "character":
        v = 1.6 * d.lore + 0.35 * d.strength + 0.35 * d.willpower + 0.2 * d.cost
        if W.get("c_abil"):
            v += W["c_abil"] * ability_value(d.id)
        return v
    return 1.0 + 0.3 * d.cost


# Cards a deck is built around: keep them out of the inkwell (guides: "don't ink key removal or
# combo pieces you'll need"). Bonus is added to the card's keep value when choosing what to ink.
KEY_CARDS = {
    "9-26": 5.0,    # Circle of Life: reanimates Prince Phillip / Milo for free
    "10-97": 3.5,   # Malicious, Mean, and Scary: damages every opposing character (Phillip / Wither set-up)
    "13-101": 2.0,  # To Wither a Flower
    "9-73": 2.5,    # Prince Phillip: banishes every damaged opposing character
    "10-197": 2.0,  # He Hurled His Thunderbolt
    "2-201": 1.5, "9-P3-8": 1.5,   # Strength of a Raging Fire
    "2-31": 1.5,    # World's Greatest Criminal Mind
    "13-15": 1.0, "14-206": 1.0,   # Gaston / Judy Always Vigilant: banish a 5+ strength character
    "14-88": 2.0,   # Don Karnage Debonair Pirate: 1 damage to every opposing character (Phillip / Wither set-up)
    "14-94": 1.0,   # Air Drop: 5 damage to a damaged character
}


# Combo pieces and the cards that make them pay off (ink_v2): a piece is worth more in hand while a partner is
# in hand or in play. Only the first copy gets the full bonus; spare copies are good ink.
COMBO_PARTNERS = {
    CIRCLE: {PHILLIP, "12-82", "11-122", "12-125"},          # Circle of Life -> free Phillip / Milo / big character
    PHILLIP: {MMS, WITHER, CIRCLE, "14-88"},                 # Phillip banishes what MMS / Wither / Karnage damaged
    MMS: {PHILLIP, WITHER, "12-125"},                        # MMS damages everything -> Phillip / Wither
    WITHER: {MMS, "14-88"},                                  # Wither finishes damaged characters
    "14-88": {PHILLIP, WITHER},                              # Don Karnage pings every opposing character
    "11-100": {"11-122", "12-125", "12-82", PHILLIP},        # Retro Evolution Device upgrades into a big character
    "12-125": {"11-100", "11-122"},                          # Leviathan from Olaf + Retro Device
    "11-122": {"11-100", "12-125"},
    CHART_TOPPER: {MMS, WITHER, "11-94", "14-96", "12-95"},  # Chart Topper replays songs from the discard
}


def ink_card_value(d, w=None):
    """Static keep value of a card when choosing what to ink (ink_v2). Characters keep their stat-based value; an
    action, song, item or location is valued like an average character of the same cost (in our decks characters
    run about 1.6 + 1.0 x cost). The old 1.0 + 0.3 x cost made every non-character look like the cheapest card
    in hand, so removal, card draw, songs and combo pieces were inked first (results/action-ink/)."""
    if d.type == "character":
        return char_value_static(d)
    w = W if w is None else w
    return w.get("act_a", 1.6) + w.get("act_b", 1.0) * d.cost


def combo_keep_bonus(g, p, u, hand):
    """Extra keep value for a combo piece or key card (KEY_CARDS weights): full while a partner is in hand or in
    play, half while the partners are only in the deck, split across copies so a spare copy is still fine to ink.
    A soft bonus, not a ban: when every other card is worth keeping more, the piece is still inked."""
    d = g.cr(u).d
    base = KEY_CARDS.get(d.id, 0.0)
    partners = COMBO_PARTNERS.get(d.id)
    if not base and not partners and W.get("tag_keep"):
        base = W["tag_keep"] * tag_keep_value(d.id)
    if not base and not partners:
        return 0.0
    if partners:
        base = base or 2.0
        seen = {g.cr(x).def_id for x in hand if x != u} | {g.cr(x).def_id for x in g.players[p].play}
        base *= 1.0 if seen & partners else 0.5
    dup = sum(1 for x in hand if g.cr(x).def_id == d.id)
    return base * (1.0 if dup <= 1 else 1.0 / (2 * dup - 1))   # 2 copies: each 1/3, so inking one keeps the other


def card_value_in_hand(g, u):
    d = g.cr(u).d
    return 0.6 + 0.1 * d.cost


def _attackers(g, o):
    """Opposing characters that could challenge next turn, as (uid, evasive-or-alert, damage dealt,
    willpower left, resist). Computed once per evaluation instead of once per exerted defender."""
    out = []
    for a in g.chars(o):
        ac = g.cr(a)
        if ac.d.cant_challenge:
            continue
        out.append((a, g.has_evasive(a) or ac.d.alert, challenge_damage(g, a) + ac.d.challenger,
                    g.willpower(a) - ac.damage, ac.d.resist))
    return out


def threatened(g, u, remaining=None, attackers=None, old=False):
    """Would the opponent banish this exerted character on their next turn because it pays for them?
    That is: an opposing character can deal it lethal damage in a challenge and either survives the
    challenge (a free kill) or is worth less than this character (a trade up). An even or worse trade
    doesn't count: players quest into those, since the trade costs the opponent a character too.
    An exerted Bodyguard on our side protects it (opposing challengers must pick the Bodyguard if able);
    w={"bg_aware": 0} switches that off.
    old=True: the first version (any character that can deal lethal damage, no Bodyguard), kept for the
    learned model's features (lorcana/learned.py), which were fitted with it.
    remaining / attackers: precomputed by evaluate (same answer, less work)."""
    c = g.cr(u)
    if not c.exerted:
        return False
    if c.def_id == "11-195":   # Lilo Bundled Up ignores the first damage on opponent's turn
        return False
    if remaining is None:
        remaining = g.willpower(u) - c.damage
    if attackers is None:
        attackers = _attackers(g, g.opp(c.owner))
    if not attackers:
        return False
    # resist granted only during owner's turn (e.g. Lead Detective) does not apply on opponent's turn
    base_resist = c.d.resist + (2 if c.def_id == "11-191" and not g.players[c.owner].hand else 0)
    guards = []
    if not old and W.get("bg_aware", 1) and not c.d.bodyguard:
        # an opposing character that challenges must pick an exerted Bodyguard if it can
        guards = [b for b in g.chars(c.owner) if b != u and g.cr(b).exerted and g.cr(b).d.bodyguard]
    evasive = g.has_evasive(u)
    back = None    # damage u deals back as the defender
    mine = None    # u's value, for the trade test
    for a, reach, dmg, a_left, a_resist in attackers:
        if evasive and not reach:
            continue
        if guards and any(not g.has_evasive(b) or reach for b in guards):
            continue
        if dmg - base_resist >= remaining:
            if old:
                return True
            if back is None:
                back = challenge_damage(g, u)
            if back - a_resist < a_left:
                return True        # free kill: the attacker survives
            if mine is None:
                mine = char_value(g, u)
            if char_value(g, a) < mine:
                return True        # the attacker dies too, but they trade up
    return False


def board_lore(g, p):
    return sum(g.lore_value(u) for u in g.chars(p))


def turns_to_win(g, p):
    """Rough lore-race clock: turns until p reaches 20 questing with the current board."""
    need = max(0, WIN_LORE - g.players[p].lore)
    if need == 0:
        return 0
    rate = board_lore(g, p) + W["race_future"]  # lore/turn expected from future plays
    return need / rate


def evaluate(g, p, mover=None):
    """Score the position for p. mover: the player who acts next with freshly readied characters
    (None = the opponent of p, i.e. we are mid-turn and our exerted characters face their reply).
    Exerted characters of the player who does NOT move next are the ones at risk."""
    if W.get("learned"):   # learned win-probability model (lorcana/learned.py), enabled with w={"learned": 1}
        from .learned import evaluate_learned
        return evaluate_learned(g, p)
    if g.ended:
        if g.winner == p:
            return 1e6
        if g.winner is None:
            return 0
        return -1e6
    o = g.opp(p)
    me, op = g.players[p], g.players[o]

    def lore_score(l):
        return l * W["lore_lin"] + (l ** 2) * W["lore_sq"]

    s = lore_score(me.lore) - lore_score(op.lore)
    # MTG-strategy context for p (lorcana/strategy.py), set once per decision by LookaheadPolicy; None = off
    cx = W.get("_ctx")
    cx = cx.get(p) if cx else None
    opp_mult, w_hand, w_race = W["opp_mult"], W["hand"], W["race"]
    if cx and "edge" in cx:
        # Who's the beatdown? With inevitability (edge > 0) weigh their board and our cards more and the
        # race less (play control); as the beatdown (edge < 0) the reverse (race)
        e = cx["edge"]
        opp_mult *= 1.0 + W.get("role_opp", 0.3) * e
        w_hand *= 1.0 + W.get("role_hand", 0.5) * e
        w_race *= 1.0 - W.get("role_race", 0.4) * e
    kc_me = cx.get("kc_me") if cx else None
    kc_op = cx.get("kc_op") if cx else None
    hwm = W.get("hwm", 0.3)
    wipe_p = cx.get("wipe_p", 0.0) if cx else 0.0
    my_vals = [] if wipe_p > 0.05 else None
    # characters with more willpower left than any wipe they might hold can clear aren't overextending into it
    reach = cx.get("wipe_reach", 99) if cx else 99
    # per-character numbers used several times below: computed once here
    mine, theirs = g.chars(p), g.chars(o)
    lv_me = [g.lore_value(u) for u in mine]
    lv_op = [g.lore_value(u) for u in theirs]
    # lore-race clock (guides: count turns to 20 for both players): same as turns_to_win()
    need = max(0, WIN_LORE - me.lore)
    t_me = 0 if need == 0 else need / (sum(lv_me) + W["race_future"])
    if W.get("clock_int") and t_me:   # lore mapping: count whole turns to 20, not fractions
        t_me = -(-t_me // 1)
    need = max(0, WIN_LORE - op.lore)
    t_op = 0 if need == 0 else need / (sum(lv_op) + W["race_future"])
    if W.get("clock_int") and t_op:
        t_op = -(-t_op // 1)
    cap = W["race_cap"]
    s += w_race * max(-cap, min(cap, t_op - t_me))
    ahead = t_me < t_op - 1
    h = max(0.0, min(4.0, min(t_me, t_op) - 1.0))
    we_move = mover == p
    k_lore = W["c_lore"] + W["lore_h"] * h
    c_str, c_wp, c_cost = W["c_str"], W["c_wp"], W["c_cost"]
    c_abil = W.get("c_abil", 0.0)
    cards = g.cards
    # numbers the learned model's features need again (learned_blend): computed once, shared through `cache`
    wps = {}
    atks = {}
    if not we_move:
        atk = None
        threat_mult = W["threat_ahead"] if ahead else W["threat_behind"]
        for u, lv in zip(mine, lv_me):
            c = cards[u]
            d = c.d
            wp = wps[u] = g.willpower(u)
            remaining = wp - c.damage
            kl = k_lore * lv
            if kc_me:   # high-water mark: lore from a character most of their deck can banish is less certain
                kl *= 1.0 - hwm * kc_me[min(max(remaining, 0), len(kc_me) - 1)]
            v = kl + c_str * d.strength + c_wp * max(0, remaining) + c_cost * d.cost
            if c_abil:
                v += c_abil * ability_value(d.id)
            if c.exerted:
                if atk is None:
                    atk = atks[o] = _attackers(g, o)
                if threatened(g, u, remaining, atk):
                    v *= threat_mult
            s += v
            if my_vals is not None and remaining <= reach:
                my_vals.append(v)
    else:
        for u, lv in zip(mine, lv_me):
            c = cards[u]
            d = c.d
            wp = wps[u] = g.willpower(u)
            remaining = wp - c.damage
            kl = k_lore * lv
            if kc_me:
                kl *= 1.0 - hwm * kc_me[min(max(remaining, 0), len(kc_me) - 1)]
            v = kl + c_str * d.strength + c_wp * max(0, remaining) + c_cost * d.cost
            if c_abil:
                v += c_abil * ability_value(d.id)
            s += v
            if my_vals is not None and remaining <= reach:
                my_vals.append(v)
    if W.get("initiative"):
        # initiative: a quester nothing on the other side can banish in one challenge forces them to react
        iw = W["initiative"] * k_lore
        for q, sign in ((p, 1.0), (o, -opp_mult)):
            atk_q = _attackers(g, g.opp(q))
            for u in g.chars(q):
                lv = g.lore_value(u)
                if not lv:
                    continue
                rem = g.willpower(u) - cards[u].damage + cards[u].d.resist
                ev = g.has_evasive(u)
                if all(x[2] < rem or (ev and not x[1]) for x in atk_q):
                    s += sign * iw * lv
    if my_vals and len(my_vals) > W.get("wipe_keep", 3):
        # playing around a board wipe: characters beyond the first few the wipe would clear add little lore but are
        # lost too (characters that survive every wipe they might hold aren't counted, 2026-12-09 audit)
        my_vals.sort(reverse=True)
        s -= W.get("wipe", 0.5) * wipe_p * sum(my_vals[int(W.get("wipe_keep", 3)):])
    opp_threat = W.get("opp_threat", 0) if we_move else 0
    shield = W["shield"]
    atk = None
    for u, lv in zip(theirs, lv_op):
        c = cards[u]
        d = c.d
        wp = wps[u] = g.willpower(u)
        remaining = wp - c.damage
        kl = k_lore * lv
        if kc_op:
            kl *= 1.0 - hwm * kc_op[min(max(remaining, 0), len(kc_op) - 1)]
        v = kl + c_str * d.strength + c_wp * max(0, remaining) + c_cost * d.cost
        if c_abil:
            v += c_abil * ability_value(d.id)
        if opp_threat and c.exerted:
            if atk is None:
                atk = atks[p] = _attackers(g, p)
            if threatened(g, u, remaining, atk):
                v *= opp_threat
        if c.def_id == "11-195" and "extra_layers" not in c.used:   # Lilo Bundled Up shield still up
            v += shield
        s -= opp_mult * v
    # locations (lore every turn) and items: valued from their printed numbers
    for q, sign in ((p, 1.0), (o, -opp_mult)):
        for u in g.players[q].play:
            d = g.cr(u).d
            if d.type == "location":
                s += sign * (W["c_lore"] * g.lore_value(u) + 0.15 * (g.willpower(u) - g.cr(u).damage) + 0.2 * d.cost)
            elif d.type == "item":
                s += sign * (0.5 + 0.25 * d.cost)
    s += W["ink_drop"] * (me.ink_drops - op.ink_drops)
    if W.get("stage"):
        # tempo early, cards late: ink is worth a lot up to `stage_ink` (5) and little after; cards in hand
        # are worth less while ink is still short and more once everything is castable
        si, ie, il = W.get("stage_ink", 5), W.get("ink_early", 1.0), W.get("ink_late", 0.15)
        he, hl = W.get("hand_early", 0.6), W.get("hand_late", 1.2)
        for q, sign, wh in ((me, 1.0, w_hand), (op, -1.0, W["hand"])):
            n = len(q.inkwell)
            s += sign * (ie * min(n, si) + il * max(0, n - si))
            s += sign * wh * (he if n < si else hl) * len(q.hand)
    else:
        s += w_hand * len(me.hand) - W["hand"] * len(op.hand)
        s += W["ink"] * min(len(me.inkwell), 7) + W["ink_over7"] * max(0, len(me.inkwell) - 7)
        s -= W["ink"] * min(len(op.inkwell), 7) + W["ink_over7"] * max(0, len(op.inkwell) - 7)
    if W.get("combo"):
        s += W["combo"] * combo_potential(g, p)
    if W.get("retro"):
        s += W["retro"] * retro_potential(g, p)
    if W.get("combo_value"):
        # soft multi-card combo value (lorcana/combo_value.py): chance to assemble x what it would do now
        from .combo_value import potential
        s += W["combo_value"] * potential(g, p, char_value)
    if W.get("er_plan") and W.get("er_seat") in (p, o):
        # Emerald/Ruby Leviathan plan: the discard pile is the engine's fuel (lorcana/leviathan.py)
        from .leviathan import fuel, clock_scale
        seat = W["er_seat"]
        f = fuel(g, seat)
        if W.get("er_clock", 3.0):
            # the plan only counts while there is time for it (er_clock=0 turns this off)
            f *= clock_scale(g, seat, W.get("er_clock", 3.0))
        s += (1.0 if seat == p else -opp_mult) * W["er_plan"] * f
    if W.get("fund"):
        # the six fundamentals as a position score (lorcana/fundamentals.py), in lore-equivalents
        from .fundamentals import position as fund_position
        s += W["fund"] * fund_position(g, p, mover)
    if W.get("combo14"):
        s += W["combo14"] * (toulouse_lock_value(g, p) - toulouse_lock_value(g, o)
                             - stone_by_day_penalty(g, p) + opp_mult * stone_by_day_penalty(g, o))
    if W.get("value_blend"):
        # phase 3 value net with card features (lorcana/nets.py, tools/train_nets.py), added like the learned model
        from .nets import load as load_net
        s += W["value_blend"] * 10.0 * load_net(_net_path(W.get("value_file", "value_net_cards.json"))).logit(g, p)
    if W.get("vnet_blend"):
        # Megatron's MLP value net (lorcana/valuenet.py, 52 inputs, 82% held-out vs the learned model's 76%),
        # logit scaled like the learned model; vnet_file picks another net in the same format (e.g. AZ gen 4)
        from . import valuenet
        z = float(valuenet.get(W.get("vnet_file")).logit_batch([valuenet.features(g, p)])[0])
        s += W["vnet_blend"] * 10.0 * max(-30.0, min(30.0, z))
    if W.get("cnet_blend"):
        # shared card-level value net (lorcana/cardnet.py), logit scaled like the learned model
        from . import cardnet
        z = cardnet.get(W.get("cnet_file")).logit(g, p)
        s += W["cnet_blend"] * 10.0 * max(-30.0, min(30.0, z))
    if W.get("learned_blend"):
        # add the learned win-chance model (lorcana/learned.py, logit scaled like evaluate_learned) as one more term
        from .learned import win_logit
        lvs = dict(zip(mine, lv_me))
        lvs.update(zip(theirs, lv_op))
        s += W["learned_blend"] * 10.0 * win_logit(g, p, W.get("learned_file"),
                                                   cache={"lv": lvs, "wp": wps, "atk": atks})
    return s


def _net_path(name):
    """A net file name: absolute, relative to the working directory, or next to this module (lorcana/)."""
    if _os.path.isabs(name) or _os.path.exists(name):
        return name
    here = _os.path.join(_os.path.dirname(__file__), name)
    root = _os.path.join(_os.path.dirname(_os.path.dirname(__file__)), name)   # repo-relative, e.g. results/baseline/
    return here if _os.path.exists(here) or not _os.path.exists(root) else root


def _load_human_net(path):
    """The human move model at path: v1 (lorcana/nets.PolicyNet, "kind": "policy") or v2 (lorcana/humannet.py)."""
    net = _HUMAN_NETS.get(path)
    if net is None:
        import json as _json
        with open(path) as f:
            kind = _json.load(f).get("kind")
        if kind == "human2":
            from .humannet import load_human
            net = load_human(path)
        else:
            from .nets import load as load_net
            net = load_net(path)
        _HUMAN_NETS[path] = net
    return net


_HUMAN_NETS = {}


def human_logp(pol, path, g, p, acts, gains=None):
    """log P_human(move) over acts (normalised over acts). pol supplies the one-step greedy gains.
    The v2 model's move features are relative to every legal move (best gain, biggest castable card, ...), as in
    training, so it scores all legal non-ink moves and then renormalises over acts."""
    import numpy as np
    from . import encode as E
    net = _load_human_net(path)
    base = None

    def gain_of(a):
        nonlocal base
        if a[0] == "end":
            return 0.0
        if base is None:
            base = evaluate(g, p)
        return GreedyPolicy.score_action(pol, g, p, a) - base
    if getattr(net, "P", None) is not None:   # v2
        full = [a for a in g.legal_actions() if a[0] != "ink"] if g.active == p else []
        if not full or any(a not in full for a in acts):
            full = list(acts)
        pos = [full.index(a) for a in acts]
        if net.no_gain:
            gs = None
        else:
            given = dict(zip(pos, gains)) if gains is not None else {}
            gs = [given[j] if j in given else gain_of(a) for j, a in enumerate(full)]
        z = net.scores(g, p, full, gs)
        z = np.asarray([z[j] for j in pos])
    else:
        gs = list(gains) if gains is not None else [gain_of(a) for a in acts]
        x = (np.asarray(E.dense(g, p)) - net.mean) / net.std
        z = net.logits(x, [(E.action_kind(a), *_net_cards(net, g, a), gv) for a, gv in zip(acts, gs)])
    z = z - z.max()
    return z - np.log(np.exp(z).sum())


# --------------------------------------------------------------- combo planning
# Multi-turn combos the evaluation should "see coming": a combo's value is what it would destroy if it
# went off next turn, times how close we are to having every piece. Only our own cards are used
# (the opponent's hand is hidden), so this never peeks.
CIRCLE, PHILLIP, MALICIOUS, WITHER, KARNAGE = "9-26", "9-73", "10-97", "13-101", "14-88"


def _next_turn_ink(g, p):
    pl = g.players[p]
    return len(pl.inkwell) + (0 if pl.inked and g.active == p else 1 if any(g.c(u).d.inkable for u in pl.hand) else 0)


def combo_potential(g, p):
    """Circle of Life / Prince Phillip wipe: Phillip entering play banishes every damaged opposing
    character. Pieces: Phillip reachable (in discard + Circle of Life to sing/cast, or in hand with 9 ink,
    or shift 6 onto a Phillip in play) and a damaged opposing board (already damaged, or Malicious, Mean,
    and Scary / Don Karnage to damage everything first)."""
    pl = g.players[p]
    o = g.opp(p)
    opp = g.chars(o)
    if not opp:
        return 0.0
    hand_ids = [g.c(u).def_id for u in pl.hand]
    if CIRCLE not in hand_ids and PHILLIP not in hand_ids:
        return 0.0
    ink = _next_turn_ink(g, p)
    phillip_disc = any(g.c(u).def_id == PHILLIP for u in pl.discard)
    sing_power = sum(g.c(u).d.cost for u in g.chars(p))
    reach = 0.0
    if CIRCLE in hand_ids and (ink >= 8 or sing_power >= 8):
        if phillip_disc:
            reach = 1.0
        elif PHILLIP in hand_ids:
            reach = 0.35   # still has to discard it (Tod, Strike a Good Match, Milo)
    if PHILLIP in hand_ids:
        if ink >= 9:
            reach = max(reach, 0.9)
        elif ink >= 6 and any(g.c(u).def_id == PHILLIP for u in g.chars(p)):
            reach = max(reach, 0.9)
        elif ink >= 7:
            reach = max(reach, 0.3)
    if not reach:
        return 0.0
    spread = MALICIOUS in hand_ids or KARNAGE in hand_ids
    payoff = 0.0
    for u in opp:
        if g.c(u).damage > 0:
            payoff += char_value(g, u)
        elif spread:
            payoff += 0.5 * char_value(g, u)
    return reach * payoff


# --------------------------------------------------------------- policies
def _opp_speed(g, p, prior=None):
    """Fast, normal or slow, from what a real player knows: the opponent's cards seen so far, matched
    against the known meta decks, plus what earlier games of the match showed (prior).
    Nothing known yet (game 1 mulligan) -> "normal"."""
    from .decks import DECKS
    from .opponent import deck_posterior, seen_cards
    seen = seen_cards(g, g.opp(p))
    if not seen and not prior:
        return "normal"
    post = deck_posterior(seen, DECKS, prior)
    from .cards import card as _cdef
    avg = sum(w * sum(_cdef(c).cost for c in DECKS[k]) / len(DECKS[k]) for k, w in post.items())
    return "fast" if avg < 2.7 else "slow" if avg >= 3.8 else "normal"


def _net_cards(net, g, a):
    """(acting card, challenged card) as indexes into the net's own training vocabulary (0 = a card it never saw).
    encode.action_cards indexes the current deck list, which breaks a saved net once decks are added."""
    c = net.card(g, a[1]) if len(a) > 1 else 0
    t = net.card(g, a[2]) if a[0] == "challenge" and len(a) > 2 else 0
    return c, t


class GreedyPolicy:
    name = "greedy"
    typed_decisions = True   # answers choices hoisted out of hand-written cards (Decision.has_default) itself

    # Optional AI upgrades (see README "AI features"); empty = original AI.
    ALL_FEATURES = ("song_ink", "circle_discard", "combo", "combo_ink")
    # combo14: look one play past the set-up half of the set 14 (Hyperia City) combos (combo14_payoff)
    ROUND2_FEATURES = ALL_FEATURES + ("ink_more", "mull_fix")

    # Fixes that are on unless switched off with "no_<name>" (each tested head-to-head vs the old play):
    #   ink_far  value cards in hand by how soon they can be cast when choosing what to ink, so the AI
    #            stops inking its only early play while holding 6-9 cost cards it can't cast for turns
    #   choice_v2  discard (Tod, Strike a Good Match, Milo, Angel 624) the card we least want to keep, and
    #            pitch Phillip/Milo when Circle of Life is in hand; pick Circle of Life's reanimation target
    #            by simulating each one instead of by printed stats
    #   combo14  set 14 (Hyperia City) combos: score a set-up play by its best payoff play this turn
    #            (combo14_payoff), plus Toulouse's action lock and Stone by Day in the evaluation
    #   ink_v2   value actions, songs and items like a card of their cost (not 1 + 0.3 x cost), keep combo pieces
    #            next to their partners (soft bonus, split across copies), add the value net's view of each ink
    #            (w["ink_vnet"]), and use the same values for Tod / Strike a Good Match discards (results/action-ink/)
    #   search_targets  (roadmap step 8) replay the resolving effect on a copy once per candidate target (best 4 by
    #            the polarity prior) and keep the best position, instead of the hand-written target rules
    #   may_rollout     (roadmap step 8) inside look-ahead copies, try "you may" effects both ways (one level deep)
    #            instead of always taking them when the ink is free
    DEFAULT_ON = ("ink_far", "choice_v2", "combo14", "ink_v2", "keep_play")

    def __init__(self, seed=None, w=None, feat=()):
        feat = (set(self.ALL_FEATURES) if feat == "all" else
                set(self.ROUND2_FEATURES) if feat == "round2" else set(feat))
        off = {f[3:] for f in feat if f.startswith("no_")}
        self.feat = (feat | set(self.DEFAULT_ON)) - off
        self.feat |= {"no_" + f for f in off}   # keep the switches so rollout policies inherit them
        self.rng = random.Random(seed)
        self.simulating = False
        self.simulating_support = False
        self._support_plan = None   # committed Support-for-removal line (_support_for_removal)
        self.w = dict(DEFAULT_W, **(w or {}))
        self.deck_prior = None   # P(opponent deck) from earlier games of a Bo3 (match.py sets it)

    def _with_w(self, fn, *args):
        old = dict(W)
        W.clear(); W.update(self.w)
        try:
            return fn(*args)
        finally:
            W.clear(); W.update(old)

    # ---- mulligan (guides: can I ink every turn? do I have a play by turn 3?)
    def mulligan(self, g, p, hand):
        if getattr(self, "mull_human", None) is not None:   # named bots (lorcana/bots.py MULL_HUMAN)
            back = human_mulligan(self, g, p, hand, self.mull_human)
            style = getattr(self, "mull_style", None)
            if style in ("casual", "steady", "racer"):
                from .matchup import adjust
                back = adjust(self, g, p, hand, back, style)
            return back
        on_play = (g.first == p)
        D = lambda u: g.c(u).d
        back = set()
        # more than 2 uninkables: bottom the most expensive extras
        unink = sorted([u for u in hand if not D(u).inkable], key=lambda u: D(u).cost)
        for u in unink[2:]:
            back.add(u)
        # expensive cards: keep at most one 5+ (the cheapest); on the play none if no early plays
        exp = sorted([u for u in hand if D(u).cost >= 5 and u not in back], key=lambda u: D(u).cost)
        for u in exp[1:]:
            back.add(u)
        # duplicate copies of 4+ cost cards are excess
        seen = set()
        for u in sorted(hand, key=lambda u: D(u).cost):
            if u in back:
                continue
            if D(u).id in seen and D(u).cost >= 4 and not D(u).shift:
                back.add(u)
            seen.add(D(u).id)
        if "mull_matchup" in self.feat:
            speed = _opp_speed(g, p, self.deck_prior)
            if speed == "fast":
                # vs a fast deck: keep cheap sturdy characters, ship every 5+ card
                for u in hand:
                    if D(u).cost >= 5:
                        back.add(u)
            elif speed == "slow":
                # vs a slow deck: a second expensive card is fine to keep
                exp2 = sorted([u for u in hand if D(u).cost >= 5 and D(u).inkable], key=lambda u: D(u).cost)
                for u in exp2[1:2]:
                    back.discard(u)
        kept = [u for u in hand if u not in back]
        inkables = [u for u in kept if D(u).inkable]
        early = [u for u in kept if D(u).cost <= 3 and (D(u).type == "character" or "mull_fix" in self.feat)]
        if len(inkables) < 3:
            for u in kept:
                if not D(u).inkable and D(u).cost >= 2:
                    back.add(u)
        if not early or (on_play and len(early) < 2 and not any(D(u).cost <= 2 for u in early)):
            big = [u for u in kept if D(u).cost >= 4]
            if "mull_fix" in self.feat and big:
                big.remove(min(big, key=lambda u: D(u).cost))   # keep the cheapest 4+ card
            for u in big:
                back.add(u)
        if "mull_matchup" in self.feat and _opp_speed(g, p, self.deck_prior) == "fast":
            kept = [u for u in hand if u not in back]
            if not any(D(u).type == "character" and D(u).cost <= 3 and D(u).willpower >= 3 for u in kept):
                for u in kept:
                    if D(u).cost >= 4:
                        back.add(u)   # no early blocker: dig for one
        back = [u for u in hand if u in back]  # hand order: set order differs between Python builds
        style = getattr(self, "mull_style", None)
        if style in ("casual", "steady", "racer"):   # named bots, opponent's colours shown (lorcana/matchup.py)
            from .matchup import adjust
            back = adjust(self, g, p, hand, back, style)
        return back

    # ---- main phase
    def choose_action(self, g, p, actions):
        if len(actions) > 1 and "no_sanity" not in self.feat:
            # never quest for 0 lore; outside search, never lose a character in a challenge for nothing
            from .sanity import prune
            actions = prune(g, p, actions, challenges=not self.simulating,
                            futile="futile" in self.feat)   # opt-in hard ban on suicide chips (default: soft, _futile_pens)
        a = self._with_w(self._choose_action, g, p, actions)
        if not self.simulating and len(actions) > 1:
            a = self._follow_support_plan(g, p, actions) or a
            if "no_order" not in self.feat:
                # an action that banishes more after a challenge (To Wither a Flower): challenge first
                from .sanity import challenge_first
                a = challenge_first(g, p, a, actions) or a
        return a

    def _choose_action(self, g, p, actions):
        inks = [a for a in actions if a[0] == "ink"]
        if inks:
            return self.choose_ink(g, p, inks, actions)
        best, best_score = ("end",), evaluate(g, p)
        for a in actions:
            if a[0] == "end":
                continue
            sc = self.score_action(g, p, a)
            if sc > best_score + 1e-6:
                best, best_score = a, sc
        return best

    def score_action(self, g, p, a):
        sc = self._score_single(g, p, a)
        if "combo" in self.feat and is_combo_setup(g, a):
            sc = max(sc, self._score_combo(g, p, a))
        if "combo14" in self.feat:
            pay = combo14_payoff(g, p, a)
            if pay is not None:
                sc = max(sc, self._score_combo(g, p, a, pay))
        return sc

    def _score_combo(self, g, p, a, payoff=None):
        """Best score of `a` followed by one combo payoff action this turn."""
        h = g.clone()
        h.policies = [self if i == p else _QuickPolicy() for i in range(2)]
        prev = self.simulating
        self.simulating = True
        try:
            try:
                h.do(a)
            except GameOver:
                return evaluate(h, p)
            best = -1e18
            for b in h.legal_actions():
                if not (payoff(h, b) if payoff else _act_card(h, b) in COMBO_PAYOFF):
                    continue
                k = h.clone()
                k.policies = h.policies
                try:
                    k.do(b)
                except GameOver:
                    pass
                best = max(best, evaluate(k, p))
            return best
        finally:
            self.simulating = prev

    def _score_single(self, g, p, a):
        h = g.clone()
        h.policies = [self if i == p else _QuickPolicy() for i in range(2)]
        prev = self.simulating
        self.simulating = True
        try:
            h.do(a)
        except GameOver:
            pass
        finally:
            self.simulating = prev
        return evaluate(h, p)

    def ink_stop(self, g, p):
        """True when the inking heuristic would skip inking this turn (inkwell at the cap, or nothing left to
        ink toward). Same checks as choose_ink."""
        hand = g.players[p].hand
        ink_now = len(g.players[p].inkwell)
        max_cost = max((g.c(u).d.cost for u in hand), default=0)
        stop_early = (ink_now >= W.get("ink_soft", 5) and max_cost <= ink_now and len(hand) <= W.get("ink_hand", 3)
                      and not W.get("ink_to7", 0))
        cap = W.get("ink_cap", 7)
        if W.get("ink_big", 0):
            # keep inking toward a big card we hold (e.g. a 9-cost Prince Phillip) as long as the hand
            # still has something else to ink
            big = [g.c(u).d.cost for u in hand if not g.c(u).d.song and g.c(u).d.cost > ink_now]
            if big and len(hand) >= 2:
                cap = max(cap, min(max(big), 9))
        if "ink_more" in self.feat and max_cost > ink_now and len(hand) >= 2:
            stop_early = False   # keep inking toward an expensive card in hand (Phillip 9, Circle of Life 8)
            cap = max(cap, min(max_cost, 9))
        return ink_now >= cap or stop_early

    def choose_ink(self, g, p, inks, actions, force=False):
        """The card to ink (force=True: always a card, skipping the 'stop inking' checks in ink_stop)."""
        hand = g.players[p].hand
        ink_now = len(g.players[p].inkwell)
        if not force and self.ink_stop(g, p):
            rest = [a for a in actions if a[0] != "ink"]
            if rest:
                return self.choose_action(g, p, rest)
        if not force:
            # don't ink the one card we can cast this turn when inking it leaves nothing else to cast
            # (2026-12-09 playtest: inked Alma Madrigal with 5 ink and passed; inked Paradise Falls at 0-15)
            avail = g.ink_available(p)
            playable = {a[1] for a in actions if a[0] in ("play", "shift")}
            def only_play(u):
                return u in playable and not any(v != u and g.c(v).d.cost <= avail + 1 for v in hand)
            keep = [a for a in inks if not only_play(a[1])]
            if not keep and INK_REACH and any(g.c(v).d.cost > ink_now + 1 for v in hand):
                # ink it anyway when the hand also holds a card we can't reach yet: a small hand can otherwise sit
                # on 2-3 ink for the rest of the game (Rust BotConfig ink_reach, on by default)
                keep = list(inks)
            if not keep:
                rest = [a for a in actions if a[0] != "ink"]
                if rest:
                    return self.choose_action(g, p, rest)
            elif len(keep) < len(inks):
                inks = keep
        keep_value = self.keep_values(g, p, hand, ink_now, v2=True)
        hide = getattr(self, "hide_info", 0.0)
        cv = W.get("card_values", 0.0)
        vn = W.get("ink_vnet", 0.0) if "ink_v2" in self.feat else 0.0
        if (hide or cv or vn or W.get("planner")) and not self.simulating:
            # P6: inking reveals the card; P11: matchup value of the card; P14: combo pieces we are assembling
            extra = {}
            if cv:
                from .card_values import card_value
                for a in inks:
                    extra[a] = extra.get(a, 0.0) + cv * card_value(g, p, g.c(a[1]).def_id, self.deck_prior)
            if hide:
                for a in inks:
                    extra[a] = extra.get(a, 0.0) + hide * info_cost(g, p, a)
            if vn and len(inks) > 1:
                # value net (human-trained baseline, results/baseline/value.json): how much our chance to win drops
                # when this card leaves the hand for the inkwell, on the same scale as learned_blend (10 x logit)
                from .nets import load as load_net
                net = load_net(_net_path(W.get("ink_vnet_file", "results/baseline/value.json")))
                z0 = net.logit(g, p)
                for a in inks:
                    h = g.clone()
                    h.move(a[1], "inkwell")
                    extra[a] = extra.get(a, 0.0) + vn * 10.0 * (z0 - net.logit(h, p))
            if W.get("planner"):
                from .planner import keep_bonus
                for a in inks:
                    extra[a] = extra.get(a, 0.0) + W["planner"] * keep_bonus(g, p, a[1])
            return min(inks, key=lambda a: keep_value(a[1]) + extra.get(a, 0.0))
        return min(inks, key=lambda a: keep_value(a[1]))


    def keep_values(self, g, p, hand, ink_now, v2=False):
        """How much we want to keep each card in hand (lowest = best to ink or discard).
        v2: with the ink_v2 feature, value actions, songs and items like a card of their cost and keep combo pieces
        next to their partners (used for ink and discard choices)."""
        v2 = v2 and "ink_v2" in self.feat
        D = lambda u: g.c(u).d
        # plan a curve for the next turns: for ink levels ink_now+1 .. ink_now+4, the best card
        # that costs exactly that (or shift into what we have) is "needed"
        needed = set()
        for t in range(1, 5):
            level = ink_now + t
            cands = [u for u in hand if u not in needed and (D(u).cost == level or
                     (D(u).shift and D(u).shift == level))]
            if cands:
                needed.add(max(cands, key=lambda u: char_value_static(D(u))))
        if "keep_play" in self.feat and not any(D(u).cost <= ink_now + 1 for u in needed):
            # the curve plan above only counts cards costing exactly 1, 2, 3, 4 more than our ink, so a cheaper
            # character we could play this turn looked spare and got inked (e.g. turn 3 with 2 ink: ink the 1-drop,
            # play nothing). Keep the best character castable this turn when nothing else is planned for it.
            now = [u for u in hand if u not in needed and D(u).type == "character" and D(u).cost <= ink_now + 1]
            if now and len(hand) >= 2:
                needed.add(max(now, key=lambda u: (D(u).cost, char_value_static(D(u)))))

        def keep_value(u):
            d = D(u)
            v = ink_card_value(d) if v2 else char_value_static(d)
            if v2 and not (W.get("er_plan") and W.get("er_seat") == p):   # the Leviathan plan has its own keep_bonus
                v += combo_keep_bonus(g, p, u, hand) * W.get("combo_ink_w", 1.0)
            elif d.song and "song_ink" in self.feat:
                v = 2.4 + 0.3 * d.cost   # songs are usually played for free by a singer
            if u in needed:
                v += 4
            if d.evasive or d.bodyguard:
                v += 1.0
            if "ink_far" in self.feat:
                # a card we can't cast for several turns is worth less than a play for this turn or the next
                # (songs are often sung for free, so only count their ink cost for big songs)
                ink_after = ink_now + 1
                if not (d.song and (d.cost <= 4 or (v2 and d.sing_together))):   # v2: Sing Together songs too
                    v -= W.get("ink_far", 0.8) * min(6, max(0, d.cost - ink_after - 1))
                dup = sum(1 for h in hand if D(h).id == d.id)
                v -= 0.6 * (dup - 1)
            ids = {D(h).id for h in hand if h != u}
            if d.id == RETRO_DEVICE and W.get("retro_keep", 0):
                # the Retro Evolution Device decks' engine: keep one out of the inkwell
                v += W["retro_keep"] / max(1, sum(1 for h in hand if D(h).id == d.id))
            if W.get("er_plan") and W.get("er_seat") == p:
                # Emerald/Ruby Leviathan plan (lorcana/leviathan.py): keep the engine and combo pieces
                from .leviathan import keep_bonus
                v += W["er_plan"] * keep_bonus(g, p, u, hand)
            if "combo_ink" not in self.feat:
                return v
            if d.id in (PHILLIP, CIRCLE):
                v += 4.0
            if d.id == MMS:
                v += 3.0 if (ids & {WITHER, PHILLIP, CIRCLE}) else 2.0
            if d.id == WITHER and (ids & {MMS}):
                v += 1.5
            dup = sum(1 for h in hand if D(h).id == d.id)
            v -= 0.8 * (dup - 1)
            if d.cost > ink_now + 4:
                v -= 1.5
            if W.get("combo_keep", 0) and d.id in (CIRCLE, PHILLIP, MALICIOUS):
                v += W["combo_keep"] / max(1, dup)
            if W.get("key_keep", 0):
                v += W["key_keep"] * KEY_CARDS.get(d.id, 0.0) / max(1, dup)
            return v

        hi = W.get("human_ink", 0.0)
        if hi:
            # how readily real S14 players ink each card (tools/human_ink.py -> lorcana/data/human_ink.json)
            from .human_ink import ink_score
            base = keep_value
            ids = [D(h).id for h in hand]
            return lambda u: base(u) - hi * ink_score(D(u).id, D(u).cost, ids.count(D(u).id), ink_now)
        return keep_value

    # ---- choices inside effects
    def choose(self, g, p, kind, options, info):
        return self._with_w(self._choose, g, p, kind, options, info)

    def _choose(self, g, p, kind, options, info):
        d = info.get("decision")
        if d is not None and d.has_default:
            return self._hoisted(g, p, kind, options, info, d)
        if d is not None and "search_targets" in self.feat and not self.simulating:
            r = self._search_decision(g, p, options, d)
            if r is not _NO_SEARCH:
                return r
        o = g.opp(p)
        may = info.get("may", True)
        if kind in ("may_draw", "may_ink_top"):
            return True
        if kind == "bodyguard_exert":
            if not W.get("bg_aware", 1):
                return False
            # a character played this turn can't quest anyway: enter exerted (so opposing challenges must
            # go into it) whenever it survives any challenge they can make
            u = info.get("uid")
            g.c(u).exerted = True
            safe = not threatened(g, u)
            g.c(u).exerted = False
            return safe
        if kind == "may_take_revealed":
            return True
        if kind == "enter_exerted":
            # enter exerted only if nothing on their side can kill it
            u = info.get("uid")
            g.c(u).exerted = True
            safe = not threatened(g, u)
            g.c(u).exerted = False
            return safe
        if kind == "debuff_strength":
            return max(options, key=lambda u: (not g.c(u).exerted, g.strength(u)))
        if kind == "banish":
            theirs = [u for u in options if g.c(u).owner == o]
            if theirs:
                return max(theirs, key=lambda u: char_value(g, u))
            return None if may else min(options, key=lambda u: char_value(g, u))
        if kind == "damage":
            amt = info.get("amount", 0)
            theirs = [u for u in options if g.c(u).owner == o]
            if theirs:
                open_ = [u for u in theirs if not shielded(g, u)]
                kills = [u for u in open_ if amt - g.resist(u) >= g.willpower(u) - g.c(u).damage]
                # no kill: at least hit something the damage lands on (Resist can soak all of it, and
                # Lilo - Bundled Up ignores the first damage each opposing turn)
                pool = kills or [u for u in open_ if amt > g.resist(u)] or theirs
                return max(pool, key=lambda u: char_value(g, u))
            return max(options, key=lambda u: g.willpower(u) - g.c(u).damage)
        if kind == "heal":
            mine = [u for u in options if g.c(u).owner == p]
            if mine:
                return max(mine, key=lambda u: g.c(u).damage)
            return min(options, key=lambda u: g.c(u).damage)
        if kind == "discard_from_opponent":
            return max(options, key=lambda u: g.c(u).d.cost)
        if kind == "dino_banish":
            # Retro Evolution Device: the biggest upgrade we can get (Olaf -> Leviathan, Milo -> Phillip), giving up
            # the least for it (the rule the effect itself used to apply)
            pairs = [x for x in info.get("pairs") or () if x[0] in options]
            if pairs:
                return max(pairs, key=lambda x: (char_value_static(g.c(x[1]).d) - char_value(g, x[0]),
                                                 g.c(x[1]).d.cost))[0]
            return min(options, key=lambda u: char_value(g, u))
        if kind == "dino_play":
            return max(options, key=lambda u: (char_value_static(g.c(u).d), g.c(u).d.cost))
        if kind == "cauldron":
            # Taran - Magically Armed: the opponent's discard (their recursion fuel), biggest characters first
            theirs = [u for u in options if g.c(u).owner == o]
            if not theirs:
                return None
            chars = [u for u in theirs if g.c(u).d.type == "character"]
            return max(chars or theirs, key=lambda u: g.c(u).d.cost)
        if kind == "discard_own" and "choice_v2" in self.feat:
            hand = g.players[p].hand
            # ink_v2 values (actions and songs worth a card of their cost, combo pieces kept with their partners),
            # except for the Leviathan plan, which wants actions in the discard (leviathan.discard_bonus)
            er = W.get("er_plan") and W.get("er_seat") == p
            kv = self.keep_values(g, p, list(hand), len(g.players[p].inkwell), v2=not er)
            circle = any(g.c(u).def_id == CIRCLE for u in hand)

            def disc_val(u):
                d = g.c(u).d
                v = kv(u)
                if circle and d.type == "character" and d.cost >= 7 and d.id != CIRCLE:
                    v -= 8.0   # a free Circle of Life target
                if W.get("er_plan") and W.get("er_seat") == p:
                    from .leviathan import discard_bonus
                    v += W["er_plan"] * discard_bonus(g, p, u)   # actions / songs fuel Olaf
                return v
            return min(options, key=disc_val)
        if kind == "discard_own":
            # with Circle of Life in hand, a big character in the discard is a free reanimation target
            hand = g.players[p].hand
            if "circle_discard" in self.feat and any(g.c(u).def_id == "9-26" for u in hand):
                big = [u for u in options if g.c(u).d.type == "character" and g.c(u).d.cost >= 7]
                if big:
                    return max(big, key=lambda u: g.c(u).d.cost)
            return min(options, key=lambda u: (g.c(u).d.cost if g.c(u).d.inkable else g.c(u).d.cost - 2))
        if kind == "keep_card":
            return max(options, key=lambda u: g.c(u).d.cost)
        if kind in ("return_to_hand", "look_take"):
            ink = len(g.players[p].inkwell)

            def val(u):
                d = g.c(u).d
                return d.cost + d.lore * 2 - (3 if d.cost > ink + 2 else 0)
            return max(options, key=val)
        if kind == "support":
            amount = info.get("amount", 0)
            setup = self._support_for_removal(g, p, options, amount)
            if setup is not None:
                return setup
            best = None
            for u in options:
                if g.c(u).owner != p:
                    continue
                c = g.c(u)
                if c.exerted or not g.can_challenge_now(u) or c.d.cant_challenge:
                    continue
                for t in g.challenge_targets(u):
                    need = g.willpower(t) - g.c(t).damage + g.resist(t)
                    have = g.strength(u, challenging=True)
                    if have < need <= have + amount:
                        return u
            return best
        if kind == "discard_song_draw2":
            return min(options, key=lambda u: g.c(u).d.cost)
        if kind == "return_song":
            opp_chars = g.chars(o)
            def song_val(u):
                d = g.c(u).d
                if d.id == "10-97":   # Malicious, Mean, and Scary
                    return 1 + 2 * sum(1 for x in opp_chars if g.willpower(x) - g.c(x).damage <= 1) + 0.5 * len(opp_chars)
                return 1 + 0.1 * d.cost
            return max(options, key=song_val)
        if kind == "play_from_discard" and "choice_v2" in self.feat and not self.simulating:
            return self._sim_pick(g, p, options, lambda h, u: h.enter_play(u))
        if kind == "play_from_discard":
            return max(options, key=lambda u: char_value_static(g.c(u).d))
        if kind == "bounce":
            theirs = [u for u in options if g.c(u).owner == o]
            if not theirs:
                # forced with only our own characters left: give up the least valuable one
                return None if may else min(options, key=lambda u: char_value(g, u))
            best = max(theirs, key=lambda u: char_value(g, u) + 0.3 * g.c(u).d.cost + 0.5 * len(g.c(u).under))
            return best if (not may or (char_value(g, best) + 0.3 * g.c(best).d.cost) >= 3.0) else None
        if kind == "bounce_own":
            doomed = self._doomed_this_turn(g, p, options)
            if doomed:
                return max(doomed, key=lambda u: char_value(g, u) + 0.3 * g.c(u).d.cost)
            # forced: the cheapest character to replay
            return None if may else min(options, key=lambda u: (g.c(u).d.cost, char_value(g, u)))
        if kind == "shuffle_away":
            # they get to play their best character from discard for free afterwards
            back = [u for u in g.players[o].discard if g.c(u).d.type == "character"]
            back_v = max((char_value_static(g.c(u).d) for u in back), default=0.0)
            best = max(options, key=lambda u: char_value(g, u) + 0.3 * g.c(u).d.cost + 0.5 * len(g.c(u).under))
            v = char_value(g, best) + 0.3 * g.c(best).d.cost + 0.5 * len(g.c(best).under)
            return best if v > back_v + 1.0 else None
        if kind == "song_from_discard":
            return self._best_replayed_song(g, p, options)
        if kind == "pump_alien":
            ready = [u for u in options if not g.c(u).exerted]
            return ready[0] if ready else None
        return self._choose_generic(g, p, kind, options, info)

    def _choose_generic(self, g, p, kind, options, info):
        """Choices asked by abilities parsed from card text (generic.py)."""
        o = g.opp(p)
        may = info.get("may", True)
        if kind in ("may_effect", "may_pay", "may_discard_for"):
            return self._may_choice(g, p, kind, info)
        if kind == "choose_mode":
            # try each mode on a copy of the game and keep the best one
            from . import generic
            best, best_v = options[0], -1e18
            for i in options:
                h = g.clone()
                h.policies = [self if q == p else _QuickPolicy() for q in range(2)]
                prev = self.simulating
                self.simulating = True
                try:
                    generic.run_effects(h, info["src"], p, info["modes"][i], {"prev": []})
                except GameOver:
                    pass
                finally:
                    self.simulating = prev
                v = evaluate(h, p)
                if v > best_v:
                    best, best_v = i, v
            return best
        if not options:
            return None
        val = lambda u: (char_value(g, u) if g.cr(u).d.type == "character" else 1.0 + 0.4 * g.cr(u).d.cost)
        if kind in ("debuff", "banish_target"):
            theirs = [u for u in options if g.cr(u).owner == o]
            cant = info.get("cant") or ()
            if theirs and "ready" in cant:
                # "can't ready at the start of their next turn" only bites on an exerted character
                theirs = [u for u in theirs if g.cr(u).exerted] or theirs
            elif theirs and (info.get("exert") or any(w in cant for w in ("quest", "challenge", "quest or challenge"))):
                # exerting an already exerted character does nothing (2026-12-09 audit)
                theirs = [u for u in theirs if not g.cr(u).exerted] or theirs
            if theirs:
                return max(theirs, key=val)
            return None if may else min(options, key=val)
        if kind == "buff":
            mine = [u for u in options if g.cr(u).owner == p]
            if mine:
                return self._buff_target(g, p, mine, info, val)
            return None if may else min(options, key=val)
        if kind == "ready_target":
            mine = [u for u in options if g.cr(u).owner == p and g.cr(u).exerted]
            if mine:
                return max(mine, key=lambda u: g.lore_value(u))
            return None if may else options[0]
        if kind in ("banish_own", "exert_own", "ink_own"):
            return min(options, key=val)
        if kind == "scry_top":
            # keep on top the card we'd most want to draw: the keep values the ink choice uses (curve, combo pieces)
            hand = list(g.players[p].hand)
            kv = self.keep_values(g, p, hand + list(options), len(g.players[p].inkwell))
            return max(options, key=kv)
        if kind in ("play_free",):
            return max(options, key=lambda u: g.cr(u).d.cost)
        if kind == "ink_from_hand":
            # the card we least want to keep, as in the normal ink choice (was: the cheapest card)
            kv = self.keep_values(g, p, list(g.players[p].hand), len(g.players[p].inkwell))
            return min(options, key=kv)
        return self._choose_by_polarity(g, p, kind, options, info, val)

    def _hoisted(self, g, p, kind, options, info, d):
        """Choices that hand-written cards used to make by a fixed rule (roadmap step 2). The rule's answer is the
        default; kinds with a better answer than the rule get it here."""
        if d.effect == "exert_inkwell":
            # Sulley - Protective Monster: exerting the inkwell gives him Rush (RILED UP). Worth it when the ink left
            # can't play anything in hand and Rush lets him banish a character now and survive the challenge.
            u = d.source
            ink = g.ink_available(p)
            if u is None or any(g.cr(x).d.cost <= ink for x in g.players[p].hand):
                return False
            att = g.strength(u, challenging=True)
            left = g.willpower(u) - g.cr(u).damage
            for t in g.chars(g.opp(p)):
                if not g.cr(t).exerted:
                    continue
                if att - g.resist(t) >= g.willpower(t) - g.cr(t).damage and g.strength(t) - g.resist(u) < left:
                    return True
            return False
        return d.default

    def _buff_target(self, g, p, mine, info, val):
        """Who gets a helpful "mods" effect, by what the effect changes (Decision.effect = ("mods", changes, dur)):
        +lore on a character that can still quest this turn, +strength / Challenger on one that can still challenge,
        +willpower / Resist / Ward on the one the opponent would banish, Evasive / Rush on a ready one.
        Anything else: the most valuable ready character, as before."""
        d = info.get("decision")
        eff = d.effect if d is not None else None
        ready = [u for u in mine if not g.cr(u).exerted] or mine
        if not (isinstance(eff, tuple) and eff and eff[0] == "mods"):
            return max(ready, key=val)
        changes = eff[1]
        keys = {(ch[1] if ch[0] == "mod" else "kw:" + ch[1]) for ch in changes}
        our_turn = g.active == p
        if "lore" in keys and our_turn:
            questers = [u for u in ready if not g.cr(u).exerted and g.is_dry(u) and g.can_quest(u)]
            if questers:
                return max(questers, key=lambda u: (g.lore_value(u), val(u)))
        if ("str" in keys or "kw:challenger" in keys) and our_turn:
            att = [u for u in ready if not g.cr(u).exerted and g.can_challenge_now(u)
                   and not g.cr(u).d.cant_challenge and g.can_challenge(u)]
            if att:
                return max(att, key=val)
        if keys & {"wp", "kw:resist", "kw:ward", "kw:bodyguard"}:
            danger = [u for u in mine if threatened(g, u)]
            if danger:
                return max(danger, key=val)
        return max(ready, key=val)

    def _search_decision(self, g, p, options, d, top=4):
        """Search over an effect's choice (roadmap step 8, feature "search_targets"): replay the effect being
        resolved on a copy of the game once per candidate answer and keep the answer whose position evaluates
        best for the chooser. Candidates are ordered by the polarity prior (harmful effects: the opponent's most
        valuable cards first; helpful ones: ours) and only the first `top` are tried. Only single-card picks of an
        effect the copy can replay are searched; anything else falls through to the normal handlers."""
        call = g.cur_call
        # boost targets are left out: searching them matched people less often (replay check: boost first-try
        # 82.4% -> 71.1%), the static evaluation can't see what the card under the character will do later
        if d.legacy_kind in ("boost_target",) or d.effect in ("boost", "boost_free"):
            return _NO_SEARCH
        if call is None or d.kind != "target" or d.max != 1 or not 2 <= len(options) <= 12 or d.polarity == 0 \
                or not all(isinstance(u, int) and not isinstance(u, bool) and u in g.cards for u in options):
            return _NO_SEARCH
        src, owner, e, ctx = call
        mine = lambda u: g.cr(u).owner == p
        val = lambda u: char_value(g, u) if g.cr(u).d.type == "character" else 1.0 + 0.4 * g.cr(u).d.cost
        # polarity prior: where the effect most likely belongs, best first
        good = (lambda u: not mine(u)) if d.hurts else mine
        cands = sorted(options, key=lambda u: (not good(u), -val(u)))[:top]
        from . import generic
        best, best_v = _NO_SEARCH, -1e18
        for u in cands:
            h = g.clone()
            h.cur_call = None
            h.policies = [_Answer(u) for _ in range(2)]
            prev = self.simulating
            self.simulating = True
            try:
                generic._effect1(h, src, owner, e, dict(ctx, prev=list(ctx.get("prev", []))))
                h.state_check()
            except GameOver:
                pass
            except Exception:
                return _NO_SEARCH
            finally:
                self.simulating = prev
            v = evaluate(h, p)
            if v > best_v:
                best, best_v = u, v
        return best

    def _choose_by_polarity(self, g, p, kind, options, info, val):
        """A choice no handler above knows: answer from the typed decision instead of taking options[0].
        Harmful effects go to the opponent's most valuable card (else our least valuable), helpful ones to our
        most valuable card (else the opponent's least valuable). Strict mode reports the kind instead."""
        d = info.get("decision")
        if g.strict_decisions and not self.simulating:
            from .decision import UnknownDecision
            raise UnknownDecision(f"no bot handler for choice {kind!r}")
        if d is None or not options or not all(isinstance(u, int) and not isinstance(u, bool) and u in g.cards
                                                for u in options):
            return None if (d is not None and d.optional) else (options[0] if options else None)
        theirs = [u for u in options if g.cr(u).owner != p]
        mine = [u for u in options if g.cr(u).owner == p]
        if d.hurts:
            if theirs:
                return max(theirs, key=val)
            return None if d.optional else min(mine, key=val)
        if d.helps:
            if mine:
                return max(mine, key=val)
            return None if d.optional else min(theirs, key=val)
        return None if d.optional else options[0]


    def _doomed_this_turn(self, g, p, options):
        """Our characters among options that the opponent, on their turn, can still banish with a challenge by a
        ready character (returning one to hand saves the card; anything else only costs its ink again)."""
        o = g.opp(p)
        if g.active != o:
            return []
        atts = [a for a in g.chars(o) if not g.cr(a).exerted and g.can_challenge_now(a)
                and not g.cr(a).d.cant_challenge and g.can_challenge(a)]
        out = []
        for u in options:
            if g.cr(u).owner != p or g.cr(u).zone != "play":
                continue
            left = g.willpower(u) - g.cr(u).damage
            if any(u in g.challenge_targets(a) and g.strength(a, challenging=True) - g.resist(u) >= left
                   for a in atts):
                out.append(u)
        return out

    def _may_choice(self, g, p, kind, info):
        """Optional effects and costs ("you may ...", "you may pay N ink to ...", "you may discard a card to ..."):
        players decline these when the effect isn't worth it or the ink is needed for a better play this turn.
        Try the effect on a copy of the game (paying the cost first) and take it only if the position is better
        than without it, counting ink as the best card in hand it would stop us casting this turn. In rollouts, or
        when the effect can't be tried (no effect list), pay only if the ink doesn't cost us a play."""
        effects = info.get("effects")
        if kind == "may_effect" and effects and effects[0][0] == "bounce" and effects[0][1].get("side") == "own":
            # "you may return chosen character of yours to your hand" (Olaf - Helping Hand): the static evaluation
            # always prefers the board, so decide by whether a character of ours is about to be banished
            return bool(self._doomed_this_turn(g, p, g.chars(p)))
        amount = info.get("amount", 0) if kind == "may_pay" else 0
        blocked = self._blocked_play_value(g, p, amount) if amount else 0.0
        effects = info.get("effects")
        src = info.get("uid")
        nested = self.simulating
        if nested and ("may_rollout" not in self.feat or getattr(self, "_in_may", False)):
            return blocked <= 0.0
        if not effects or src is None:
            return blocked <= 0.0
        from . import generic

        def trial(yes):
            h = g.clone()
            h.policies = [self if q == p else _QuickPolicy() for q in range(2)]
            prev = self.simulating
            self.simulating = True
            try:
                if yes:
                    if amount:
                        h.pay_ink(p, amount)
                    if kind == "may_discard_for":
                        hand = h.players[p].hand
                        x = self.choose(h, p, "discard_own", list(hand), {"may": False}) or hand[0]
                        h.move(x, "discard")
                    ctx = dict(info.get("ctx") or {})
                    ctx["prev"] = list(ctx.get("prev", []))
                    generic.run_effects(h, src, p, effects, ctx)
                h.state_check()
            except GameOver:
                pass
            finally:
                self.simulating = prev
            return evaluate(h, p)

        # roadmap step 8, feature "may_rollout": inside a look-ahead copy, try the "may" both ways too (one level
        # deep: a "may" asked inside that trial falls back to the ink rule)
        self._in_may = nested
        try:
            return trial(True) - blocked >= trial(False)
        except Exception:
            return blocked <= 0.0
        finally:
            self._in_may = False

    def _blocked_play_value(self, g, p, amount):
        """Value of the best card in hand we could cast this turn now but not after spending `amount` ink."""
        ink = g.ink_available(p)
        best = 0.0
        for u in g.players[p].hand:
            d = g.c(u).d
            if d.song:
                continue    # usually sung for free
            cost = g.char_cost(p, u, d.cost) if d.type == "character" else g.other_cost(p, u)
            if ink - amount < cost <= ink:
                best = max(best, char_value_static(d))
        return best

    def _support_for_removal(self, g, p, options, amount):
        """An opposing character to give Support's strength to, so that a "banish a character with
        5+ strength" effect we can still play this turn removes it; None if there is no such line."""
        if "no_opp_support" in self.feat or self.simulating_support or amount <= 0:
            return None
        o = g.opp(p)
        hand = g.players[p].hand
        if not any(g.c(u).def_id in STRENGTH_REMOVAL for u in hand):
            return None
        # a removal effect would already take the best of these, so a target must be worth more
        already = max((char_value(g, u) for u in g.chars(o) if g.strength(u) >= STRENGTH_REMOVAL_MIN),
                      default=-1e9)
        cands = [u for u in options if g.c(u).owner == o
                 and g.strength(u) < STRENGTH_REMOVAL_MIN <= g.strength(u) + amount
                 and char_value(g, u) > already]
        for t in sorted(cands, key=lambda u: -char_value(g, u)):
            h = g.clone()
            h.c(t).tmp["str"] = h.c(t).tmp.get("str", 0) + amount
            line = self._can_banish_this_turn(h, p, t)
            if line:
                if not self.simulating:
                    # commit to the line that justified the buff (2026-12-09 sim: Support went on an opposing
                    # Aladdin for Judy Always Vigilant, then the search played other cards and never banished it)
                    self._support_plan = {"turn": g.turn, "p": p, "target": t, "line": list(line)}
                return t
        return None

    def _follow_support_plan(self, g, p, actions):
        """The next step of the committed Support-for-removal line, or None (and drop the plan) once the target
        is gone, the turn is over or a step is no longer legal."""
        plan = getattr(self, "_support_plan", None)
        if not plan:
            return None
        t = plan["target"]
        if plan["turn"] != g.turn or plan["p"] != p or not plan["line"] or g.c(t).zone != "play" \
                or g.strength(t) < STRENGTH_REMOVAL_MIN:
            self._support_plan = None
            return None
        step = plan["line"].pop(0)
        if step[0] == "ink":
            inks = [a for a in actions if a[0] == "ink"]
            nxt = step if step in inks else (min(inks, key=lambda a: g.c(a[1]).d.cost) if inks else None)
        else:
            nxt = step if step in actions else None
        if nxt is None:
            self._support_plan = None
        return nxt

    def _can_banish_this_turn(self, h, p, t, depth=3):
        """Short search over our remaining plays this turn (ink a card, a cheap character to switch
        on 'if you've played 2+ characters', the removal card itself): can we banish t?"""
        h.policies = [self if i == p else _QuickPolicy() for i in range(2)]
        prev, prev_s = self.simulating, self.simulating_support
        self.simulating = self.simulating_support = True
        try:
            return self._banish_dfs(h, p, t, depth)   # the line (a list of actions), or None
        finally:
            self.simulating, self.simulating_support = prev, prev_s

    def _banish_dfs(self, h, p, t, depth):
        """The actions (at most depth) that banish t this turn, or None."""
        if depth == 0 or h.ended:
            return None
        acts, inked = [], False
        for a in h.legal_actions():
            if a[0] == "ink":
                if not inked and h.c(a[1]).def_id not in STRENGTH_REMOVAL:
                    acts.append(a)
                    inked = True   # which card we ink doesn't matter here
            elif a[0] in ("play", "shift", "sing"):
                d = h.c(a[1]).d
                if d.id in STRENGTH_REMOVAL or (d.type == "character" and d.cost <= 3):
                    acts.append(a)
        for a in acts:
            k = h.clone()
            k.policies = h.policies
            try:
                k.do(a)
            except GameOver:
                return None
            if t not in k.chars(k.opp(p)):
                return [a]
            rest = self._banish_dfs(k, p, t, depth - 1)
            if rest:
                return [a] + rest
        return None


# cards whose effect banishes a chosen character with this much strength or more
STRENGTH_REMOVAL = {"13-15", "14-206", "2-31"}   # Gaston, Judy Always Vigilant, World's Greatest Criminal Mind
STRENGTH_REMOVAL_MIN = 5


def _sim_pick(self, g, p, options, apply):
    """Pick the option whose result evaluates best for p (one clone per distinct card)."""
    best, best_v, seen = options[0], -1e18, set()
    for u in options:
        if g.c(u).def_id in seen:
            continue
        seen.add(g.c(u).def_id)
        h = g.clone()
        h.policies = [_QuickPolicy(), _QuickPolicy()]
        for pol in h.policies:
            pol.simulating = True
        try:
            apply(h, u)
            h.state_check()
        except GameOver:
            pass
        v = evaluate(h, p)
        if v > best_v:
            best, best_v = u, v
    return best


GreedyPolicy._sim_pick = _sim_pick


def _sim_song(g, p, u):
    from .abilities import replay_song_from_discard
    h = g.clone()
    h.policies = [_QuickPolicy(), _QuickPolicy()]
    for pol in h.policies:
        pol.simulating = True
    try:
        replay_song_from_discard(h, p, u)
        h.state_check()
    except GameOver:
        pass
    return evaluate(h, p)


def _best_replayed_song(self, g, p, options):
    base = evaluate(g, p)
    best, best_v = None, base + 0.3
    seen = set()
    for u in options:
        if g.c(u).def_id in seen:
            continue
        seen.add(g.c(u).def_id)
        v = _sim_song(g, p, u)
        if v > best_v:
            best, best_v = u, v
    return best


GreedyPolicy._best_replayed_song = _best_replayed_song


_NO_SEARCH = object()


class _QuickPolicy(GreedyPolicy):
    """Opponent stand-in during one-ply lookahead: never asked for actions.
    Built hundreds of thousands of times per game, so it skips GreedyPolicy.__init__ (seeding a Random
    from os.urandom and copying the weights). It never uses its rng, and its weights and features are
    the defaults, which are shared read-only."""
    _proto = None

    def __new__(cls, *args, **kw):
        if cls is not _QuickPolicy or args or kw:
            return super().__new__(cls)
        proto = cls._proto
        if proto is None:
            proto = cls._proto = object.__new__(cls)
            GreedyPolicy.__init__(proto)
        q = object.__new__(cls)
        q.__dict__.update(proto.__dict__)
        q._fresh = True
        return q

    def __init__(self, *args, **kw):
        if self.__dict__.pop("_fresh", False):
            return
        GreedyPolicy.__init__(self, *args, **kw)
    def choose_action(self, g, p, actions):
        return ("end",)


class RandomPolicy(GreedyPolicy):
    name = "random"

    def choose_action(self, g, p, actions):
        return self.rng.choice(actions)


# --------------------------------------------------------------- lookahead search
def _hand_likelihood(g, o, hand):
    """How well a guessed hand fits what the opponent did: a character they could have afforded
    last turn but didn't play is less likely to be in their hand."""
    ink = g.players[o].unspent_last
    w = 1.0
    for u in hand:
        d = g.c(u).d
        if d.type == "character" and d.cost <= ink:
            w *= 0.35
    return w


def determinize(g, p, rng, read_hand=False, infer_deck=False, prior=None):
    """Hide information player p can't know: shuffle opponent's hand+deck together and our own deck.
    read_hand: keep cards we've seen go back to their hand, and prefer hands that explain the ink
    they left unspent last turn (rejection sampling).
    infer_deck: don't peek at the opponent's real cards; refill them from the inferred decklist."""
    o = g.opp(p)
    op = g.players[o]
    n = len(op.hand)
    if infer_deck:
        from .decks import DECKS
        from .opponent import infer_hidden
        infer_hidden(g, p, rng, DECKS, prior)
    if read_hand:
        known = [u for u in op.hand if u in op.known_hand]
        pool = [u for u in op.hand + op.deck if u not in op.known_hand]
        k = n - len(known)
        best, best_w = None, -1.0
        for _ in range(20):
            rng.shuffle(pool)
            guess = pool[:k]
            w = _hand_likelihood(g, o, guess)
            if rng.random() < w:
                best = list(pool)
                break
            if w > best_w:
                best, best_w = list(pool), w
        op.hand, op.deck = known + best[:k], best[k:]
        rng.shuffle(op.deck)
    else:
        pool = op.hand + op.deck
        rng.shuffle(pool)
        op.hand, op.deck = pool[:n], pool[n:]
    for u in op.hand:
        g.c(u).zone = "hand"
    for u in op.deck:
        g.c(u).zone = "deck"
    rng.shuffle(g.players[p].deck)



from .opponent import hand_weight  # noqa: E402  (Bayesian hand read, shared with Megatron)


def determinize_model(g, p, rng, prior=None, peek=False):
    """Like determinize, but sample the opponent's hand from an opponent model: cards they are known
    to hold (bounced, returned from discard, revealed) stay in hand, and the other hand slots are
    filled by weighted sampling (hand_weight) from the cards we haven't seen. Unless peek, the unseen cards
    are first rewritten from the inferred decklist (lorcana/opponent.py), as in determinize(infer_deck=True)."""
    o = g.opp(p)
    op = g.players[o]
    if not peek:
        from .decks import DECKS
        from .opponent import infer_hidden
        infer_hidden(g, p, rng, DECKS, prior)
    n = len(op.hand)
    known = [u for u in op.hand if u in op.known_hand]
    pool = [u for u in op.hand + op.deck if u not in op.known_hand]
    k = n - len(known)
    from .opponent import weighted_hand
    hand, deck = weighted_hand(g, o, pool, k, rng)
    op.hand, op.deck = known + hand, deck
    for u in op.hand:
        g.c(u).zone = "hand"
    for u in op.deck:
        g.c(u).zone = "deck"
    rng.shuffle(g.players[p].deck)


def win_prob(e, T=25.0, b=0.6):
    """Evaluation -> chance to win, fitted on 7,000 self-play positions (analysis/calibrate_eval.py)."""
    import math
    if e >= 1e5:
        return 1.0
    if e <= -1e5:
        return 0.0
    return 1.0 / (1.0 + math.exp(-max(-50.0, min(50.0, e / T + b))))


class ReplyPolicy(GreedyPolicy):
    """P7, the opponent's reply in a rollout: a small best-response search instead of a single greedy line.
    At a main-phase decision it scores every action one step deep (as greedy does) and, only when the call is
    close (the best few are within `margin` of the top), finishes the turn greedily after each of those (at most
    `depth` more actions) and plays the one whose position is best for this player. Clear calls play the greedy
    move at greedy cost, and at most `per_turn` decisions per turn are searched (the early ones, which shape the
    turn). Defaults (margin 1.5, one search per turn, 3 actions deep) put tcg=True at about 1.3x the default
    AI's time per decision; the first version searched every decision to the end of the turn (2.2x)."""

    def __init__(self, seed=None, w=None, feat=(), k=3, margin=1.5, per_turn=1, depth=3):
        super().__init__(seed, w, feat)
        self.k, self.margin, self.per_turn, self.depth = k, margin, per_turn, depth
        self._inner = None
        self._turn, self._used = None, 0

    def _choose_action(self, g, p, actions):
        inks = [a for a in actions if a[0] == "ink"]
        if inks or self._inner is not None:
            return GreedyPolicy._choose_action(self, g, p, actions)
        cands = [a for a in actions if a[0] != "end"]
        if not cands:
            return ("end",)
        base = evaluate(g, p)
        scored = sorted(((self.score_action(g, p, a), i, a) for i, a in enumerate(cands)), key=lambda x: (-x[0], x[1]))
        greedy_pick = scored[0][2] if scored[0][0] > base + 1e-6 else ("end",)
        if (g.turn, p) != self._turn:
            self._turn, self._used = (g.turn, p), 0
        close = [a for sc, _, a in scored[:self.k] if sc >= scored[0][0] - self.margin]
        if len(close) < 2 or self._used >= self.per_turn:
            return greedy_pick
        self._used += 1
        best, best_v = ("end",), base
        inner = GreedyPolicy(self.rng.random(), self.w, tuple(self.feat))
        inner.simulating = True
        for a in close:
            h = g.clone()
            h.rng = random.Random(self.rng.random())
            h.policies = [inner, inner]
            self._inner = True
            try:
                h.do(a)
                for _ in range(self.depth):
                    if h.ended or h.active != p:
                        break
                    nxt = inner._choose_action(h, p, h.legal_actions())
                    if nxt[0] == "end":
                        break
                    h.do(nxt)
            except GameOver:
                pass
            finally:
                self._inner = None
            v = 1e6 if h.winner == p else evaluate(h, p)
            if v > best_v:
                best, best_v = a, v
        return best


class HumanGreedy(GreedyPolicy):
    """Greedy rollout player nudged toward the moves real players make: picks the move with the best
    one-step gain + c * log P_human(move) (human policy net, tools/human_policy.py). Used as the opponent
    (or both sides) inside the look-ahead's rollouts (LookaheadPolicy(human_roll=c)), so the search plans
    against the replies people actually make instead of the eval's own greedy reply."""
    def __init__(self, seed=None, w=None, feat=(), c=3.0, net_file="data/human_policy.json"):
        super().__init__(seed, w, feat)
        self.c = c
        self.net_file = _net_path(net_file)

    def _choose_action(self, g, p, actions):
        import numpy as np
        from . import encode as E
        inks = [a for a in actions if a[0] == "ink"]
        if inks:
            return self.choose_ink(g, p, inks, actions)
        if len(actions) == 1:
            return actions[0]
        base = evaluate(g, p)
        gains = [0.0 if a[0] == "end" else self.score_action(g, p, a) - base for a in actions]
        lp = human_logp(self, self.net_file, g, p, actions, gains)
        best = max(range(len(actions)), key=lambda j: gains[j] + self.c * lp[j])
        return actions[best]


class HumanPolicy(GreedyPolicy):
    """Plays the move the human move model rates most likely (behaviour cloning, no search): the AlphaGo "SL policy"
    step. Inking and mulligans are GreedyPolicy's (which use the human ink model). temp > 0 samples from
    P_human ** (1 / temp) instead of taking the top move, for varied self-play games. bias: {move kind: logit}
    added to log P_human before choosing (e.g. {"quest": 0.8} leans toward questing), for play-style personas
    (lorcana/bots.py).
    Optional skill on top of the human model (off by default):
    gain: weight on the move's one-step evaluation gain, added to log P_human, so among moves people make about
        equally often the one that looks better on the board wins (a nudge, not a search).
    guard: the checks every decent player makes, the same hard rules Optimus and Megatron use (lorcana/hardrules.py):
        quest for the win when the ready characters reach 20, and when the opponent's board quests to 20 next turn,
        play the cheapest challenges or removal that keep them below 20.
    trade: logit for reading a challenge's outcome the way players count damage: + trade for a challenge that banishes
        the target and keeps the attacker, - 2 * trade for one that loses the attacker and leaves the target alive
        (the real players' data rarely shows those; the model alone under-rates free banishes).
    fund: weight on the six fundamentals from the 2026-12-09 study (lorcana/fundamentals.py); fund_parts: which of
        them (1-6, default all).
    floor: with temp > 0, moves the human model gives under this share of its top move's odds are never sampled:
        the bot still makes the small slips people make, not the rare blunders.
    h2h_all.py: '{"ai": "human"}' or '{"ai": "human", "kw": {"temp": 1.0}}'."""
    def __init__(self, seed=None, w=None, feat=(), net_file="data/human_policy3.json", temp=0.0, bias=None,
                 gain=0.0, guard=False, floor=0.0, trade=0.0, fund=0.0, fund_parts=None, **kw):
        super().__init__(seed, w, feat)
        # fund: weight on the six fundamentals (lorcana/fundamentals.py: initiative, clocks, threat value, challenge
        # exchanges, earning the quest, the defender's flip), added to log P_human in lore-equivalents
        self.fund, self.fund_parts = fund, fund_parts
        self.net_file = _net_path(net_file)
        self.temp = temp
        self.bias = dict(bias or {})
        self.gain, self.guard, self.floor, self.trade = gain, guard, floor, trade
        self.agree = [0, 0]   # [moves that were the human model's top pick, moves chosen among 2+ options]

    def _guard_move(self, g, p, actions):
        from .hardrules import hard_rule
        return hard_rule(g, p, actions)

    def _choose_action(self, g, p, actions):
        import numpy as np
        inks = [a for a in actions if a[0] == "ink"]
        if inks:
            return self.choose_ink(g, p, inks, actions)
        if len(actions) == 1:
            return actions[0]
        return self._pick(g, p, actions)

    def _pick(self, g, p, actions):
        import numpy as np
        if self.guard:
            a = self._guard_move(g, p, actions)
            if a is not None:
                self._tally(g, p, actions, a)
                return a
        gains = None
        if self.gain:
            base = evaluate(g, p)
            gains = [0.0 if a[0] == "end" else self.score_action(g, p, a) - base for a in actions]
        lp = human_logp(self, self.net_file, g, p, actions, gains)
        top = actions[int(np.argmax(lp))]
        self.agree[1] += 1
        if self.bias:
            lp = lp + np.array([self.bias.get(a[0], 0.0) for a in actions])
        if self.gain:
            lp = lp + self.gain * np.asarray(gains)
        if self.trade:
            lp = lp + np.array([self._trade_logit(g, a) for a in actions])
        if self.fund:
            from .fundamentals import logits as fund_logits
            lp = lp + np.array(fund_logits(g, p, actions, self.fund, self.fund_parts))
        if self.temp > 0:
            z = lp / self.temp
            if self.floor > 0:
                z = np.where(lp >= lp.max() + np.log(self.floor), z, -np.inf)
            pr = np.exp(z - z.max())
            pr /= pr.sum()
            r, acc = self.rng.random(), 0.0
            for j, q in enumerate(pr):
                acc += q
                if r <= acc:
                    self.agree[0] += actions[j] == top
                    return actions[j]
        a = actions[int(np.argmax(lp))]
        self.agree[0] += a == top
        return a

    def _trade_logit(self, g, a):
        if a[0] != "challenge":
            return 0.0
        att, tgt = a[1], a[2]
        ca, ct = g.cr(att), g.cr(tgt)
        kills = max(0, challenge_damage(g, att, challenging=True) - g.resist(tgt)) >= g.willpower(tgt) - ct.damage
        dies = max(0, challenge_damage(g, tgt) - g.resist(att)) >= g.willpower(att) - ca.damage
        if ct.tmp.get("shield"):
            kills = False
        if kills and not dies:
            return self.trade
        if dies and not kills:
            return -2.0 * self.trade
        return 0.0

    def _tally(self, g, p, actions, a):
        """Agreement bookkeeping for a guard move: was it also the human model's top pick?"""
        import numpy as np
        lp = human_logp(self, self.net_file, g, p, actions)
        self.agree[1] += 1
        self.agree[0] += actions[int(np.argmax(lp))] == a


class NoisyGreedy(GreedyPolicy):
    """Greedy with softmax noise over the one-step scores: used to sample alternative turn plans."""
    def __init__(self, seed=None, w=None, temp=3.0, feat=()):
        super().__init__(seed, w, feat)
        self.temp = temp

    def _choose_action(self, g, p, actions):
        import math
        inks = [a for a in actions if a[0] == "ink"]
        if inks:
            return self.choose_ink(g, p, inks, actions)
        sc = [(evaluate(g, p) if a[0] == "end" else self.score_action(g, p, a), a) for a in actions]
        top = max(x for x, _ in sc)
        ws = [math.exp(max(-30.0, (x - top) / self.temp)) for x, _ in sc]
        r = self.rng.random() * sum(ws)
        for wgt, (_, a) in zip(ws, sc):
            r -= wgt
            if r <= 0:
                return a
        return sc[-1][1]


def lethal_defense_challenge(g, p, actions):
    """If the opponent can quest to 20 next turn with the characters already in play, and we can't win this
    turn by questing, return the first challenge of the cheapest plan (least of our questing lore spent) that brings
    them below 20. One killing challenge per attacker; targets with a damage shield are skipped.
    The look-ahead rarely finds these lines itself: after one challenge every sampled future is still a loss,
    so all moves look equally lost and it develops instead (seen in the post-merge 50-game sim)."""
    o = g.opp(p)
    opot = sum(g.lore_value(u) for u in g.chars(o))
    olore = g.players[o].lore
    if olore + opot < WIN_LORE:
        return None
    mine = sum(g.lore_value(u) for u in g.chars(p) if not g.cr(u).exerted and g.is_dry(u))
    if g.players[p].lore + mine >= WIN_LORE:
        return None            # we win first: let the normal search find it
    kills = {}
    for a in actions:
        if a[0] != "challenge":
            continue
        t = a[2]
        c = g.cr(t)
        if g.lore_value(t) <= 0 or c.tmp.get("shield") or (c.def_id == "11-195" and "extra_layers" not in c.used):
            continue
        dmg = max(0, challenge_damage(g, a[1], challenging=True) - g.resist(t))
        if dmg >= g.willpower(t) - c.damage:
            kills.setdefault(a[1], []).append((t, a))
    if not kills:
        return None
    att = list(kills)
    need = olore + opot - WIN_LORE + 1   # lore we must banish

    memo = {}   # (attacker index, targets used, lore still to remove): without it a wide board took minutes

    def best(i, used, rem):
        """(works, -lore of our attackers spent, lore removed) of the best assignment from attacker i on that must
        still remove rem lore, and its first challenge. Like a player, use as little as is enough instead of the
        biggest overkill."""
        if i == len(att) or rem <= 0:   # enough removed: sending more attackers only spends lore
            return (rem <= 0, 0, 0), None
        key = (i, used, rem)
        if key in memo:
            return memo[key]
        r, ra = best(i + 1, used, rem)
        cost = g.lore_value(att[i])
        for t, a in kills[att[i]]:
            if t not in used:
                lt = g.lore_value(t)
                (ok2, c2, v2), _ = best(i + 1, used | {t}, rem - lt)
                sc = (ok2, c2 - cost, v2 + lt)
                if sc > r:
                    r, ra = sc, a
        memo[key] = (r, ra)
        return r, ra

    (ok, _, _), first = best(0, frozenset(), need)
    if first is None or not ok:
        return None
    return first


def match_mode(ctx):
    """How a match situation should change risk (P4/P10). ctx: {"my_wins", "opp_wins", "need" (2 for Bo3),
    "time_left" (turns left in the round, None = no clock), "swiss" (an unfinished game is a draw)}.
    "behind": losing the match unless this game is won, and won fast if the clock is short -> play for variance;
    "safe": ahead in games with the round ending (Swiss: an unfinished game keeps the lead) -> avoid risk;
    "normal" otherwise."""
    me, op, need = ctx.get("my_wins", 0), ctx.get("opp_wins", 0), ctx.get("need", 2)
    t = ctx.get("time_left")
    if t is not None and t <= 6:
        if me > op and ctx.get("swiss", True):
            return "safe"
        if me <= op:
            return "behind"
    if op == need - 1 and me < op:
        return "behind"
    return "normal"


def info_cost(g, p, a):
    """P6, information cost of an action: inking reveals a card (CR 4.2.1.1). Revealing a card that pins down
    our deck, or a copy of a card we still hold (key pieces), tells a reading opponent more. In score units."""
    if a[0] != "ink":
        return 0.0
    from .decks import DECKS
    from .opponent import deck_posterior, seen_cards
    did = g.c(a[1]).def_id
    seen = seen_cards(g, p)
    before = deck_posterior(seen, DECKS)
    after = deck_posterior(seen + [did], DECKS)
    import math
    ent = lambda d: -sum(v * math.log(v) for v in d.values() if v > 1e-12)
    gain = max(0.0, ent(before) - ent(after))          # nats of deck identity given away
    held = sum(1 for u in g.players[p].hand if u != a[1] and g.c(u).def_id == did)
    return 1.5 * gain + 0.5 * held


class LookaheadPolicy(GreedyPolicy):
    """For the top-K greedy candidates, play out the rest of our turn and the opponent's whole
    next turn (both greedy, opponent's hidden cards sampled), average over a few samples, and
    pick the action whose resulting position is best for us after the opponent has replied.

    Options (each tested head-to-head before becoming a default):
      all_challenges  always look ahead on every challenge, not just the top-K by one-step score
      crn             compare candidates on the same sampled opponent hands (common random numbers)
      ready_eval      judge the position at the start of our next turn (our characters readied)
      adaptive        when the best two candidates are close, add extra samples to separate them
      extra_turns     keep playing greedily for N more turns before judging
    """
    name = "lookahead"

    def __init__(self, seed=None, top_k=6, samples=2, w=None, all_challenges=True, extra_turns=0,
                 crn=True, ready_eval=False, adaptive=2, close=3.0, ink_search=True, mull="duels-hand", duels_lam=0.5,
                 turn_aware=True, stop_cont=True, combos=False, combo_margin=4.0,
                 mull_rollouts=24, mull_turns=3, mull_table=None, mull_cut=-4.0, mull_lam=0.01, mull_temp=1.0, ink_when=4.0, ink_when_cap=4.0, play_first=True, quest_home=4.0, quest_home_cap=2.0,
                 opp_model=True, winprob=0.0, plans=0, plan_temp=3.0, plan_top=3, desperate=0.0,
                 desperate_turns=2, combo_keep=False, endgame=6, endgame_lore=14, all_kinds=("sing", "shift"), endgame_turns=1, lethal_defense=True, feat=(),
                 endgame_budget=48, beam=0, beam_k=5, beam_depth=6, beam_plans=4, policy_file=None,
                 role=True, stage=True, wipe=True, hwm=True, ink_late=True, outs=True, mtg=None,
                 clock_int=True, initiative=True, combat=None, endgame_winprob=25.0, match_risk=True,
                 styles=None, reply_k=0, hide_info=0.0, card_values=None, planner=False, tcg=None, reply_opts=None, hard=True,
                 futile_pen=3.0, er_plan=True, human_prior=2.0, human_policy="data/human_policy3.json", human_k=0, human_floor=None, human_cap=1.0, human_roll=0.0, human_roll_both=False,
                 roll_mix=0.0, roll_turns=3, roll_n=1, roll_hand=0.7, roll_pol="fast", fund=0.0):
        super().__init__(seed, w, feat)
        # fund: weight of the six fundamentals' position score (lorcana/fundamentals.position) in the evaluation,
        # per lore-equivalent (one lore of score is W["lore_lin"] = 3)
        if fund:
            self.w["fund"] = float(fund)
        # AlphaGo-style leaf mixing (2026-12-09): AlphaGo judged a leaf as (1 - lam) * value net + lam * the result of a
        # fast rollout from that leaf to the end. Here the "value" is our evaluation after the opponent's reply
        # (as a chance to win, win_prob) and the fast rollout is roll_n of Megatron's rules-only playouts for
        # roll_turns more turns (both sides), scored by the lore race (lore, board lore, cards in hand). roll_mix is
        # lam: 0 = off (the evaluation alone). It lets the search see 2-3 more turns of the race at a small cost.
        # roll_pol "greedy": the longer rollout is played by our own greedy policy and judged by our own evaluation
        # (a TD(lambda)-style mix of the value at two depths) instead of Megatron's playouts and lore-race score
        self.roll_mix, self.roll_turns, self.roll_n, self.roll_hand = roll_mix, roll_turns, roll_n, roll_hand
        self.roll_pol = roll_pol
        # play like real players (tools/human_policy.py): add human_prior * close * log P_human(move) to each
        # looked-ahead move's mean, so near-ties go the way players usually go (default 2: held-out agreement 41% -> 50%, h2h 53% +- 7 vs 0). 0 = off
        self.human_prior = human_prior
        self.human_policy = human_policy
        # human_k: also look ahead on the human policy's top human_k moves that the one-step ranking left out
        # (the human net as a candidate prior, as in AlphaGo). human_floor: clip log P_human at this value, so the
        # prior can break near-ties but can't veto a move the search clearly likes.
        self.human_k = human_k
        self.human_floor = human_floor
        # the nudge only breaks near-ties: it moves a move's score by at most human_cap "close calls" below the
        # human favourite (2026-12-09: uncapped it was 5-30 points and outvoted 4-point look-ahead edges for
        # questing on control decks). None = uncapped (old behaviour)
        self.human_cap = human_cap
        # human_roll: the rollout opponent is HumanGreedy with this weight on log P_human (0 = plain greedy);
        # human_roll_both: our own side in the rollouts too
        self.human_roll, self.human_roll_both = human_roll, human_roll_both
        # Emerald/Ruby Leviathan game plan (lorcana/leviathan.py, 2026-12-08): combo-turn search, keep values for
        # the engine pieces, discard fuel in the evaluation. Only acts when our own deck runs Olaf + Retro Device +
        # Leviathan; er_plan=False turns it off.
        self.er_plan = er_plan
        self.hard = hard   # hard rules: lethal and lethal defense override the search (lorcana/hardrules.py, 2026-12-08)
        self.futile_pen = futile_pen   # soft penalty on suicide chip challenges (_futile_pens); 0 turns it off
        # TCG-dynamics additions (doc "Lorcana vs chess, go and poker", 2026-12-08). tcg=True turns on the opt-in ones
        # with their default strengths, tcg=False turns every one of them off (including the default-on ones).
        if tcg is not None:
            if tcg:
                styles = styles or "pool"
                reply_k = reply_k or 3
                hide_info = hide_info or 1.0
                card_values = True if card_values is None else card_values
                planner = True
            else:
                endgame_winprob, match_risk, styles, reply_k, hide_info, card_values, planner = 0.0, False, None, 0, 0.0, False, False
        #   endgame_winprob  near the end, rank moves by chance to win (sigmoid(eval/T)) instead of average score (P4)
        #   match_risk       in a match, look further ahead and play for variance when behind in games or out of time,
        #                    play safe when ahead and the round is ending (P4/P10; reads self.match_ctx, set by match.py)
        #   styles           opponent style pool: the rollout opponent is drawn from several play styles, weighted
        #                    by how well each explains the opponent's moves so far (P5; lorcana/styles.py)
        #   reply_k          best-response reply: the opponent's next turn in each rollout picks among its top
        #                    reply_k actions by a one-turn look-ahead instead of one greedy line (P7)
        #   hide_info        weight of the information cost of inking a card (what it tells the opponent, P6)
        #   card_values      matchup-aware card values (P11; lorcana/data/card_values.json from tools/card_values.py)
        #   planner          multi-turn combo planner (P14; lorcana/planner.py)
        self.endgame_winprob, self.match_risk = endgame_winprob, match_risk
        self.match_ctx = None
        self.reply_k, self.hide_info, self.planner = reply_k, hide_info, planner
        self.reply_opts = dict(reply_opts or {})   # ReplyPolicy margin / per_turn / depth overrides
        self.styles = None
        if styles:
            from .styles import StyleModel
            self.styles = StyleModel(styles)
        if card_values:
            self.w["card_values"] = 1.0 if card_values is True else float(card_values)
        if planner:
            self.w["planner"] = 1.0 if planner is True else float(planner)
        self._wp = 0.0
        self.policy_file = policy_file   # phase 3 policy net: picks the top_k moves to look ahead on instead of the one-step score
        self.beam, self.beam_k, self.beam_depth, self.beam_plans = beam, beam_k, beam_depth, beam_plans   # whole-turn planner (lorcana/planner.py)
        self._plan = None
        self.plan_stats = {"searched": 0, "reused": 0}
        # MTG-strategy ideas (lorcana/strategy.py, doc "MTG strategy ideas for the Lorcana AIs"), on by default; mtg=False = all off
        #   role      Who's the beatdown: shift weights toward control or racing by matchup inevitability
        #   stage     tempo early, cards late: ink worth a lot up to 5, cards in hand worth more after
        #   wipe      don't overextend into a board wipe the opponent may hold
        #   hwm       high-water mark: discount lore from characters the opponent's deck can banish in one hit
        #   ink_late  play card draw before inking, so the ink is picked from a bigger hand
        #   outs      when every line loses, keep the opponent under 20 for one more turn (play to your outs)
        # all on by default (Hayden 2026-12-08, before measurement); mtg=False = the AI without any of them
        if mtg is not None:
            role = stage = wipe = hwm = ink_late = outs = clock_int = mtg
            initiative = initiative if mtg else 0.0
        self.mtg_ctx = tuple(k for k, on in (("edge", role), ("wipe", wipe), ("kill", hwm)) if on)
        self.ink_late, self.outs = ink_late, outs
        if stage:
            self.w["stage"] = 1
        #   clock_int   lore mapping (Pokemon prize mapping): the race clock counts whole turns to 20
        #   initiative  weight of the bonus for questers the other side can't banish in one challenge (0.15)
        if clock_int:
            self.w["clock_int"] = 1
        if initiative:
            self.w["initiative"] = 0.15 if initiative is True else float(initiative)
        self._ctx_key = None
        self.endgame_turns = endgame_turns  # near the end, also play out this many more turns (our next turn, ...)
        # most endgame rollouts per decision (candidates x samples). A full board near 20 lore gave 30-50
        # candidates x 6 samples x 2 plans of deeper rollouts: one turn took 4 minutes (100-game sim, game 34).
        # Over budget: fewer samples (not below `samples`), then only the best-scored extra challenges. None = no cap.
        self.endgame_budget = endgame_budget
        self.all_kinds = tuple(all_kinds)
        self.lethal_defense = lethal_defense   # opponent can quest to 20 next turn: challenge them below it first (default on, 2026-12-08)   # action kinds always looked ahead on, like all_challenges (e.g. shift, sing)
        # lorcana/combat.py soft combat preferences (default since 2026-12-08: 54.2% +/- 2.4 vs without, 400
        # paired games); combat={} turns them off
        self.combat = {"q_risk": 1.0, "chip": 0.5, "clean": 0.5, "q_end": True} if combat is None else combat
        self.endgame = endgame              # samples per candidate once either player is near 20 lore
        self.endgame_lore = endgame_lore
        self.opp_model = opp_model          # sample the opponent's hidden hand from determinize_model (Bayesian hand read; default 2026-12-08)
        self.winprob = winprob              # >0: average win chances (sigmoid(eval/T)) instead of raw scores
        self.plans = plans                  # extra randomized turn plans tried for the best first actions
        self.plan_temp = plan_temp
        self.plan_top = plan_top
        self.desperate = desperate          # when our win chance is below this, look further ahead ...
        self.desperate_turns = desperate_turns   # ... this many extra turns (our next turn + their reply)
        if combo_keep:                      # keep combo pieces (Circle of Life, Phillip, Malicious) out of the inkwell
            self.w.setdefault("combo_keep", 3.0 if combo_keep is True else float(combo_keep))
        self._horizon = 0
        self.combos = combos
        self.combo_margin = combo_margin
        self.stop_cont = stop_cont
        self.turn_aware = turn_aware
        self.mull_table = mull_table
        self.mull_lam = mull_lam   # weight of players' keep rates in mull="blend"
        self.mull_cut = mull_cut
        self.mull_rollouts = mull_rollouts
        self.mull_turns = mull_turns
        # ink_search (default since 2026-12-09 audit): the ink card, or no ink, is chosen by look-ahead instead of
        # the keep-value heuristic alone; ink_search=False = heuristic only
        self.ink_search = ink_search
        self._no_ink = None
        self.duels_lam = duels_lam   # weight of duels.ink card preferences in the "duels-hand" mulligan
        self.mull = mull   # "duels-hand" (default: whole hands, learned model + duels.ink) | "duels" (per card) | "model" (learned) | "model-blind" | "checklist" (old rules) | sim | keep7 | ...
        self.mull = mull   # "duels" (real players, duels.ink; default) | "blend" (learned model + duels.ink panel prior) | "model" (learned) | "model-blind" | "checklist" (old rules) | sim | keep7 | ...
        # ink_when (2026-12-09, opt-in): nudge the ink-or-not choice toward how often people ink with this inkwell and
        # hand (lorcana/ink_when.py): ink_when x close x (log P - log P(people's usual choice)), at most
        # ink_when_cap x close. play_first: play a card before a challenge when the search rates it within `close`
        # and the order changes nothing (sanity.play_before_challenge), as people do
        self.ink_when, self.ink_when_cap, self.play_first = ink_when, ink_when_cap, play_first
        # quest_home: quest moves nudged by how often people quest with that character there (lorcana/quest_home.py),
        # quest_home x close x (log P - log P(usual choice)), at most quest_home_cap x close
        self.quest_home, self.quest_home_cap = quest_home, quest_home_cap
        self._hand0 = (None, -1, 0)
        self.mull_temp = mull_temp   # mull="human": 1 = sample like players, < 1 sharper, 0 = keep if players keep half the time
        self.extra_turns = extra_turns
        self.top_k = top_k
        self.samples = samples
        self.all_challenges = all_challenges
        self.crn = crn
        self.ready_eval = ready_eval
        self.adaptive = adaptive
        self.close = close

    def _set_ctx(self, g, p):
        """Compute the strategy context once per turn (and when new opposing cards are seen)."""
        from .strategy import context, seen_cards
        key = (id(g.players[p]), g.turn, len(seen_cards(g, g.opp(p))), len(g.players[g.opp(p)].hand))
        if key == self._ctx_key:
            return
        self._ctx_key = key
        self.w["_ctx"] = {p: context(g, p, self.deck_prior, self.mtg_ctx)}
        W["_ctx"] = self.w["_ctx"]

    def _futile_pens(self, g, p, top):
        """Soft penalty (not a ban) on suicide chip challenges: the attacker is banished, the defender survives, and
        no other character can finish the defender this turn (sanity.futile_challenge). The look-ahead still picks
        one when it beats the alternatives by more than futile_pen, and a chip that leaves the defender within reach of
        our other characters next turn (sanity.chip_sets_up_kill) isn't penalised at all."""
        if not self.futile_pen:
            return {}
        from .sanity import chip_sets_up_kill, futile_challenge
        pen = self.futile_pen / (4.0 * self._wp) if self._wp else self.futile_pen
        return {k: pen for k, a in enumerate(top) if a[0] == "challenge" and futile_challenge(g, p, a)
                and not chip_sets_up_kill(g, p, a)}

    def _er_step(self, g, p, actions):
        """Emerald/Ruby Leviathan plan: turn it on for this game if our deck runs the engine, then look for a
        board-wipe line this turn (lorcana/leviathan.py)."""
        from .leviathan import is_leviathan_deck, combo_turn
        if not is_leviathan_deck(g, p):   # cheap (our ~60 cards), so checked every real decision
            self.w.pop("er_plan", None)
            self.w.pop("er_seat", None)
            W.pop("er_plan", None)
            return None
        self.w["er_plan"], self.w["er_seat"] = float(self.er_plan), p
        W["er_plan"], W["er_seat"] = self.w["er_plan"], p
        return combo_turn(self, g, p, actions)

    def _choose_action(self, g, p, actions):
        if self.simulating:
            return GreedyPolicy._choose_action(self, g, p, actions)
        if self._hand0[:2] != (p, g.turn):
            self._hand0 = (p, g.turn, len(g.players[p].hand))   # hand at our first decision of the turn (ink_when)
        if self.hard:
            # hard rules (lorcana/hardrules.py): take on-board lethal; stop the opponent's lethal with challenges
            from .hardrules import hard_rule
            a = hard_rule(g, p, actions, defense=self.lethal_defense)
            if a is not None:
                return a
        if self.er_plan:
            a = self._er_step(g, p, actions)
            if a is not None:
                return a
        if self.mtg_ctx:
            self._set_ctx(g, p)
        self._horizon = 0
        if self._no_ink == (id(g.players[p]), g.turn):
            actions = [a for a in actions if a[0] != "ink"] or actions   # the ink search chose not to ink this turn
        inks = [a for a in actions if a[0] == "ink"]
        if inks and self.ink_late:
            # sequencing: card draw first, then ink from the bigger hand (ink stays available all turn)
            from .strategy import is_draw
            draws = [a for a in actions if a[0] in ("play", "sing") and is_draw(g.c(a[1]).def_id)]
            if draws:
                best = self._choose_action(g, p, [a for a in actions if a[0] != "ink"])
                if best in draws:
                    return best
        if inks:
            if self.ink_search:
                return self.search_ink(g, p, inks, actions)
            return self.choose_ink(g, p, inks, actions)
        cands = [a for a in actions if a[0] != "end"]
        if not cands:
            return ("end",)
        if self.lethal_defense:
            a = lethal_defense_challenge(g, p, cands)
            if a is not None:
                return a
        scored = sorted(((self.score_action(g, p, a), i, a) for i, a in enumerate(cands)), reverse=True)
        if self.policy_file:
            from .nets import load as load_net
            net = load_net(_net_path(self.policy_file))
            base = evaluate(g, p)
            acts = [a for _, _, a in scored]
            z = net.scores(g, p, acts, [sc - base for sc, _, _ in scored])
            pri = sorted(range(len(acts)), key=lambda j: -z[j])
            scored = [scored[j] for j in pri]   # same entries, ranked by the policy net
        top = [a for _, _, a in scored[:self.top_k]]
        if self.all_challenges:
            # challenges often pay off only later (popping a shield, removing a quester), which
            # the one-step ranking misses: always look ahead on them
            top += [a for _, _, a in scored[self.top_k:] if a[0] == "challenge"]
        if self.all_kinds:
            # shifts and songs often look worse one step deep than a plain play (one body instead of two,
            # a song that taps a singer) but pay off later: always look ahead on them too. Default since the
            # 2026-12-09 audit; only the best-scored way to sing or shift each card, so many singers or shift
            # targets don't multiply the rollouts
            have = {(a[0], g.c(a[1]).def_id) for a in top if a[0] in self.all_kinds}
            for _, _, a in scored[self.top_k:]:
                if a[0] in self.all_kinds and a not in top:
                    k = (a[0], g.c(a[1]).def_id)
                    if k not in have:
                        have.add(k)
                        top.append(a)
        if self.combos:
            # set-up plays (a song that damages everything, discarding a big character before
            # Circle of Life, ...) look poor one step deep: also rank each play by its best follow-up
            # play this turn, and always look ahead on those that unlock a much better second play
            base = {id(a): sc for sc, _, a in scored}
            for a in scored[self.top_k:]:
                a = a[2]
                if a[0] in ("play", "sing", "shift", "ability") and self.two_step(g, p, a) > base[id(a)] + self.combo_margin:
                    top.append(a)
        if self.human_k and len(scored) > len(top):
            rest = [a for _, _, a in scored if a not in top]
            lp = self._human_logp(g, p, rest)
            if lp is not None:
                order_h = sorted(range(len(rest)), key=lambda j: -lp[j])
                top += [rest[j] for j in order_h[:self.human_k]]
        if ("end",) in actions:
            top.append(("end",))
        if len(top) == 1:
            return top[0]
        # losing: look further ahead so the search can see its outs (a combo next turn, a lore race it
        # can still win) and, with winprob, it maximises the chance of winning rather than the average
        # score, which favours high-variance lines when behind and safe lines when ahead
        self._horizon = 0
        # the opponent-style posterior only changes between turns: compute it once per decision, not per rollout
        self._style_post = self.styles.posterior(g, g.opp(p)) if self.styles is not None else None
        desperate = self.desperate
        self._wp = self.winprob
        safe = False
        if self.match_risk and self.match_ctx:
            mode = match_mode(self.match_ctx)
            if mode == "behind":
                desperate = max(desperate, 0.35)
                self._wp = self._wp or self.endgame_winprob or 25.0
            elif mode == "safe":
                safe = True
        if desperate and not safe and win_prob(evaluate(g, p)) < desperate:
            self._horizon = self.desperate_turns
        n_s = self.samples
        endgame = self._is_endgame(g, p)
        if endgame and self.endgame_winprob and not self._wp:
            self._wp = self.endgame_winprob
        if self.endgame and endgame:
            # near the end a turn is won or lost on a few sampled futures: two samples are too noisy
            n_s = max(n_s, self.endgame)
            # races to 20 are decided a turn later: see whether we (or they) get there next time round
            self._horizon += self.endgame_turns
            if self.endgame_budget and len(top) * n_s > self.endgame_budget:
                n_s = max(self.samples, self.endgame_budget // len(top))
                limit = max(self.top_k + 1, self.endgame_budget // n_s)
                if len(top) > limit:
                    # keep the top_k, any non-challenge extras and "end"; drop the lowest-scored extra challenges
                    extra = top[self.top_k:]
                    keep_extra = [a for a in extra if a[0] != "challenge"]
                    room = max(0, limit - self.top_k - len(keep_extra))
                    chal = [a for a in extra if a[0] == "challenge"][:room]
                    top = top[:self.top_k] + [a for a in extra if a in chal or a in keep_extra]
        seeds = [self.rng.random() for _ in range(n_s + self.adaptive)]
        if self.beam:
            from .planner import choose as plan_choose
            return plan_choose(self, g, p, actions, n_s, seeds)
        totals = {}
        for k, a in enumerate(top):
            totals[k] = [self.rollout(g, p, a, seeds[s] if self.crn else None) for s in range(n_s)]
            if self.stop_cont and a[0] != "end":
                # the greedy continuation often throws the turn away (e.g. questing everything into a
                # board that kills it): also try "do this, then end the turn" and keep the better plan
                alt = [self.rollout(g, p, a, seeds[s] if self.crn else None, cont=False) for s in range(n_s)]
                if sum(alt) > sum(totals[k]):
                    totals[k] = alt
        if self.combat:
            from .combat import adjust
            for k, a in enumerate(top):
                adj = adjust(g, p, a, self.combat)
                if adj and self._wp:
                    adj = adj / (4.0 * self._wp)
                if adj:
                    totals[k] = [x + adj for x in totals[k]]
        if self.planner:
            from .planner import plan_bonus
            for k, a in enumerate(top):
                b = plan_bonus(g, p, a) * self.w.get("planner", 1.0)
                if b:
                    totals[k] = [x + (b / (4.0 * self._wp) if self._wp else b) for x in totals[k]]
        if self.human_prior:
            lp = self._human_logp(g, p, top)
            if lp is not None:
                close = self.close / (4.0 * self._wp) if self._wp else self.close
                scale = self.human_prior * close
                top_lp = max(lp)
                for k in totals:
                    b = scale * (lp[k] - top_lp)
                    if self.human_cap is not None:
                        b = max(b, -self.human_cap * close)
                    totals[k] = [x + b for x in totals[k]]
        if self.quest_home:
            from .quest_home import quest_p_sim, nudge
            unit = self.close / (4.0 * self._wp) if self._wp else self.close
            for k in totals:
                if top[k][0] == "quest":
                    try:
                        b = nudge(quest_p_sim(g, p, top[k][1]), self.quest_home, unit, self.quest_home_cap)
                    except Exception:
                        b = 0.0
                    totals[k] = [x + b for x in totals[k]]
        pens = self._futile_pens(g, p, top)
        mean = lambda k: sum(totals[k]) / len(totals[k]) - pens.get(k, 0.0)
        order = sorted(totals, key=mean, reverse=True)
        if self.plans:
            # plan search: for the best few first actions, sample other ways to finish the turn
            # (softmax over one-step scores) and keep each action's best plan
            for k in [k for k in order if top[k][0] != "end"][:self.plan_top]:
                for j in range(self.plans):
                    alt = [self.rollout(g, p, top[k], seeds[s] if self.crn else None, noisy=j + 1)
                           for s in range(n_s)]
                    if sum(alt) > sum(totals[k]):
                        totals[k] = alt
            order = sorted(totals, key=mean, reverse=True)
        close = self.close / (4.0 * self._wp) if self._wp else self.close   # sigmoid slope at its steepest
        if self.adaptive and len(order) > 1 and mean(order[0]) - mean(order[1]) < close:
            for k in order[:2]:
                totals[k] += [self.rollout(g, p, top[k], seeds[s] if self.crn else None)
                              for s in range(n_s, n_s + self.adaptive)]
            order = sorted(order[:2], key=mean, reverse=True) + order[2:]
        lost = 1e-6 if self._wp else -9e5
        if self.outs and len(order) > 1 and mean(order[0]) <= lost:
            # every line loses in every sampled future: play to your outs. Keep the opponent below 20 next
            # turn if anything can (their lore + the lore their board can quest for), so we get another draw
            outs = {k: sum(self._outs_score(g, p, top[k], seeds[s] if self.crn else None) for s in range(n_s))
                    for k in order}
            return top[max(order, key=lambda k: outs[k])]
        if self.play_first and top[order[0]][0] == "challenge":
            from .sanity import play_before_challenge
            m0 = mean(order[0])
            pos = {a: k for k, a in enumerate(top) if k in totals}
            b = play_before_challenge(g, p, top[order[0]], [top[k] for k in order],
                                      lambda a: mean(pos[a]) >= m0 - close)
            if b is not None:
                return b
        if self.play_first:
            # Day Camp Judy and the other "if you played another character this turn" cards: their partner first
            from .sanity import char_before_after_char
            m0 = mean(order[0])
            pos = {a: k for k, a in enumerate(top) if k in totals}
            b = char_before_after_char(g, p, top[order[0]], [top[k] for k in order],
                                       lambda a: mean(pos[a]) >= m0 - close)
            if b is not None:
                return b
        return top[order[0]]

    def _human_logp(self, g, p, acts):
        """log P(move) under the human policy net over acts (None if the net is missing)."""
        path = _net_path(self.human_policy)
        if not _os.path.exists(path):
            return None
        lp = human_logp(self, path, g, p, acts)
        if self.human_floor is not None:
            import numpy as np
            lp = np.maximum(lp, self.human_floor)
        return lp

    def _outs_score(self, g, p, a, seed):
        """After our turn with `a`: how far the opponent is from reaching 20 on their next turn (higher is
        better for us), then our own lore and board lore as the tie-break."""
        rng = random.Random(seed) if seed is not None else self.rng
        h = g.clone()
        h.rng = random.Random(rng.random())
        determinize(h, p, rng, infer_deck=True, prior=self.deck_prior)
        greedy = GreedyPolicy(rng.random(), self.w, tuple(self.feat))
        greedy.simulating = True
        h.policies = [greedy, greedy]
        o = g.opp(p)
        prev = self.simulating
        self.simulating = True
        try:
            if a[0] != "end":
                h.do(a)
                while True:
                    nxt = greedy.choose_action(h, p, h.legal_actions())
                    if nxt[0] == "end":
                        break
                    h.do(nxt)
        except GameOver:
            return 1e3 if h.winner == p else -1e3
        finally:
            self.simulating = prev
        reach = h.players[o].lore + board_lore(h, o)
        return 10.0 * min(0, WIN_LORE - 1 - reach) + 0.1 * (h.players[p].lore + board_lore(h, p))

    def _is_endgame(self, g, p):
        for q in (p, g.opp(p)):
            pl = g.players[q]
            if pl.lore >= self.endgame_lore or pl.lore + sum(g.lore_value(u) for u in g.chars(q)) >= 20:
                return True
        return False

    def two_step(self, g, p, a):
        """Best one-step evaluation after action a followed by one more play this turn."""
        h = g.clone()
        h.policies = [self if i == p else _QuickPolicy() for i in range(2)]
        prev = self.simulating
        self.simulating = True
        try:
            h.do(a)
        except GameOver:
            self.simulating = prev
            return evaluate(h, p)
        finally:
            self.simulating = prev
        best = evaluate(h, p)
        if h.ended:
            return best
        for b in h.legal_actions():
            if b[0] in ("play", "sing", "shift"):
                best = max(best, self.score_action(h, p, b))
        return best

    NOINK = ("noink",)   # search candidate: don't ink this turn
    NOINK_FROM = 4       # skipping the ink is a candidate from this many cards in the inkwell

    def _ink_when_nudge(self, g, p):
        """(nudge for inking, nudge for not inking) this turn, from how often people ink (lorcana/ink_when.py)."""
        import math
        from .ink_when import p_ink
        hand0 = self._hand0[2] if self._hand0[:2] == (p, g.turn) else len(g.players[p].hand)
        pi = min(0.99, max(0.01, p_ink(len(g.players[p].inkwell), hand0)))
        close = self.close / (4.0 * self._wp) if self._wp else self.close
        top = math.log(max(pi, 1 - pi))
        f = lambda x: max(self.ink_when * close * (x - top), -self.ink_when_cap * close)
        return f(math.log(pi)), f(math.log(1 - pi))

    def search_ink(self, g, p, inks, actions):
        """Pick the ink card, or no ink this turn, by simulation: do it, finish the turn greedily, let the
        opponent reply. Candidates: the heuristic's card, the 3 cheapest-to-lose others, and (from NOINK_FROM
        ink on) skipping the ink, the way players keep their cards once they have enough ink."""
        pick = self.choose_ink(g, p, inks, actions, force=True)
        skip_ok = len(g.players[p].inkwell) >= self.NOINK_FROM and any(a[0] != "ink" for a in actions)
        heur = self.NOINK if (skip_ok and self.ink_stop(g, p)) else pick
        hand_vals = sorted(inks, key=lambda a: char_value_static(g.c(a[1]).d))
        cands = [pick] + [a for a in hand_vals if a != pick][:3] + ([self.NOINK] if skip_ok else [])
        if len(cands) == 1:
            return pick
        seeds = [self.rng.random() for _ in range(self.samples)]
        best, best_v = heur, -1e18
        nudge = self._ink_when_nudge(g, p) if (self.ink_when and skip_ok) else None
        for a in cands:
            v = sum(self.rollout(g, p, a, s) for s in seeds) / len(seeds)
            if nudge:
                v += nudge[1] if a == self.NOINK else nudge[0]
            if v > best_v + (0 if a != heur else -1e-9):
                best, best_v = a, v
        if best == self.NOINK:
            self._no_ink = (id(g.players[p]), g.turn)
            return self._choose_action(g, p, [a for a in actions if a[0] != "ink"])
        return best

    def mulligan(self, g, p, hand):
        if getattr(self, "mull_style", None) == "thinker" and self.mull == "duels-hand":
            from .matchup import thinker_mulligan   # ZACH, opponent's colours shown (lorcana/matchup.py)
            back = thinker_mulligan(self, g, p, hand)
            if back is not None:
                return back
        if self.mull in ("sim", "sim-blind"):
            # a real player doesn't know the opponent's deck at the mulligan: always blind
            return sim_mulligan(self, g, p, hand, blind=True,
                                rollouts=self.mull_rollouts, turns=self.mull_turns)
        if self.mull == "keep7":
            return []
        if self.mull in ("model", "model-blind"):
            return model_mulligan(self, g, p, hand, blind=(self.mull == "model-blind"))
        if self.mull == "duels":
            return duels_mulligan(self, g, p, hand)
        if self.mull == "duels-hand":
            return duels_hand_mulligan(self, g, p, hand)
        if self.mull == "human":
            return human_mulligan(self, g, p, hand, getattr(self, "mull_temp", 1.0))
        if self.mull in ("blend", "blend-blind"):
            # learned hand model + mull_lam * players' keep log-odds (duels.ink panel, data/duels_panel.json)
            return model_mulligan(self, g, p, hand, blind=(self.mull == "blend-blind"), lam=self.mull_lam)
        if self.mull == "learned":
            # opening-hand win-rate differences measured in keep-7 games for this matchup
            # (analyze_openers.py): bottom cards that clearly lose when in the opener
            table = self.mull_table or PORFIRY_VS_AMBER_STEEL_OPENERS
            return [u for u in hand if table.get(g.c(u).def_id, 0) <= self.mull_cut]
        if self.mull == "light":
            D = lambda u: g.c(u).d
            unink = sorted([u for u in hand if not D(u).inkable], key=lambda u: -D(u).cost)
            back = unink[:max(0, len(unink) - 2)]
            exp = sorted([u for u in hand if D(u).cost >= 5 and u not in back], key=lambda u: -D(u).cost)
            back += exp[:max(0, len(exp) - 1)]
            return back
        if self.mull == "hard":
            D = lambda u: g.c(u).d
            return [u for u in hand if not D(u).inkable or D(u).cost >= 5]
        return super().mulligan(g, p, hand)

    def rollout(self, g, p, a, seed=None, cont=True, noisy=0):
        rng = random.Random(seed) if seed is not None else self.rng
        h = g.clone()
        h.rng = random.Random(rng.random())   # don't replay the real game's future shuffles
        if self.opp_model:
            determinize_model(h, p, rng, prior=self.deck_prior, peek="peek_deck" in self.feat)
        else:
            determinize(h, p, rng, read_hand="read_hand" in self.feat, infer_deck="peek_deck" not in self.feat,
                        prior=self.deck_prior)   # deck tracking is on by default (Hayden 2026-12-07)
        greedy = GreedyPolicy(rng.random(), self.w, tuple(self.feat))
        greedy.simulating = True
        h.policies = [greedy, greedy]
        o = g.opp(p)
        opp = greedy
        if self.styles is not None:
            # P5: the opponent plays one of several styles, drawn by how well each fits what they have done
            _, sw = self.styles.sample(g, o, rng, getattr(self, "_style_post", None))
            if sw:
                opp = GreedyPolicy(rng.random(), dict(self.w, **sw), tuple(self.feat))
                opp.simulating = True
        if self.reply_k:
            # P7: the opponent's reply searches its own top moves one turn deep (a best response), not one greedy line
            opp = ReplyPolicy(rng.random(), opp.w, tuple(self.feat), k=self.reply_k, **self.reply_opts)
            opp.simulating = True
        if self.human_roll and self.styles is None and not self.reply_k:
            opp = HumanGreedy(rng.random(), self.w, tuple(self.feat), c=self.human_roll, net_file=self.human_policy)
            opp.simulating = True
            if self.human_roll_both:
                greedy = HumanGreedy(rng.random(), self.w, tuple(self.feat), c=self.human_roll, net_file=self.human_policy)
                greedy.simulating = True
                h.policies[p] = greedy
        h.policies[o] = opp
        mine = greedy
        if noisy:
            mine = NoisyGreedy(rng.random() + noisy, self.w, self.plan_temp, tuple(self.feat))
            mine.simulating = True
            h.policies[p] = mine
        prev = self.simulating
        self.simulating = True
        q_charge = 0.0
        try:
            if self._no_ink == (id(g.players[p]), g.turn):
                h.players[p].inked = True     # we chose not to ink this turn: the rest of the turn doesn't either
            if a == self.NOINK:
                h.players[p].inked = True
            elif a[0] != "end":
                h.do(a)
            if a[0] != "end":
                while cont:
                    acts = h.legal_actions()
                    nxt = mine.choose_action(h, p, acts)
                    if nxt[0] == "end":
                        break
                    h.do(nxt)
            if a[0] == "quest" and self.combat and self.combat.get("q_end") and self.combat.get("q_risk"):
                # quest risk judged where our turn ends in this rollout, not right after the quest
                from .combat import quest_risk
                q_charge = quest_risk(h, p, a[1], self.combat)
            h.end_turn()
            h.policies[p] = greedy
            h.take_turn()   # opponent's full turn
            for _ in range(self.extra_turns + self._horizon):
                h.take_turn()
        except GameOver:
            pass
        finally:
            self.simulating = prev
        z = self._fast_playouts(h, p, rng) if self.roll_mix and not h.ended else None
        if self.ready_eval and not h.ended and h.active == p:
            for u in h.chars(p):
                if h.can_ready(u):
                    h.c(u).exerted = False
        v = evaluate(h, p, mover=h.active if self.turn_aware else None)
        if q_charge and -1e5 < v < 1e5:
            v += q_charge
        if z is not None and -1e5 < v < 1e5:
            # AlphaGo's mix, in chance-to-win space, then back to evaluation units (inverse of win_prob)
            T = self._wp or 25.0
            q = (1.0 - self.roll_mix) * win_prob(v, T) + self.roll_mix * z
            if self._wp:
                return q
            q = min(1.0 - 1e-4, max(1e-4, q))
            return T * (math.log(q / (1.0 - q)) - 0.6)
        return win_prob(v, self._wp) if self._wp else v

    def _fast_playouts(self, h, p, rng):
        """Mean result in [0, 1] of roll_n fast rules-only playouts (Megatron's playout policy) from h, roll_turns
        more turns for both sides. Unfinished games are scored by the lore race: lore lead + board lore lead +
        roll_hand x cards in hand (up to 3), squashed by tanh as in Megatron."""
        from .mcts import PlayoutPolicy, board_lore as m_board_lore
        tot = 0.0
        prev = self.simulating
        self.simulating = True
        try:
            for _ in range(self.roll_n):
                x = h.clone()
                x.rng = random.Random(rng.random())
                if self.roll_pol == "greedy":
                    gp = GreedyPolicy(rng.random(), self.w, tuple(self.feat))
                    gp.simulating = True
                    x.policies = [gp, gp]
                    try:
                        for _t in range(self.roll_turns):
                            x.take_turn()
                    except GameOver:
                        pass
                    if x.ended:
                        tot += 0.5 if x.winner is None else (1.0 if x.winner == p else 0.0)
                    else:
                        tot += win_prob(evaluate(x, p, mover=x.active if self.turn_aware else None))
                    continue
                pol = PlayoutPolicy(random.Random(rng.random()), None, True, None, True, 6, True, 3.0)
                x.policies = [pol, pol]
                start = x.turn
                try:
                    while not x.ended and x.turn - start < self.roll_turns:
                        x.take_turn()
                except GameOver:
                    pass
                if x.ended:
                    tot += 0.5 if x.winner is None else (1.0 if x.winner == p else 0.0)
                    continue
                o = 1 - p
                lead = x.players[p].lore - x.players[o].lore + m_board_lore(x, p) - m_board_lore(x, o)
                lead += self.roll_hand * (min(len(x.players[p].hand), 3) - min(len(x.players[o].hand), 3))
                tot += 0.5 + 0.5 * math.tanh(lead / 6.0)
        finally:
            self.simulating = prev
        return tot / self.roll_n


# Porfiry vs Worlds Amber/Steel: win-rate difference (points) with the card in the opening 7,
# from 1,420 keep-7 games (results/mulligan-keep7-porfiry-vs-amber-steel.jsonl)
PORFIRY_VS_AMBER_STEEL_OPENERS = {
    "14-PD1-13": 11.2, "10-12": 10.4, "14-RPH-5": 10.2, "14-9": 9.1, "10-5": 3.3, "10-137": 1.4,
    "9-21": 0.8, "13-15": 0.5, "12-11": 0.3, "10-7": 0.2, "10-217": -0.6, "12-140": -1.0,
    "10-235": -1.3, "10-207": -1.3, "14-14": -4.3, "11-10": -4.9, "10-D23-14": -6.1,
    "14-206": -9.4, "14-16": -9.9,
}

# --------------------------------------------------------------- learned matchup mulligan (lorcana/mulligan.py)
def known_opp_deck(policy, min_p=0.9):
    """The opponent's deck if a real player would know it: what earlier games of the match showed
    (Bo3 games 2-3). None in game 1."""
    prior = policy.deck_prior
    if not prior:
        return None
    name = max(prior, key=prior.get)
    return name if prior[name] >= min_p else None


def model_mulligan(policy, g, p, hand, blind=False, lam=0.0):
    """Per-deck opening-hand model with a per-matchup version (fit on keep-7 games, mulligan/fit.py).
    Game 1: the general model for our deck. Games 2-3: the model for the matchup we saw.
    lam > 0 ("blend"): add lam * players' keep log-odds from the duels.ink panel to each option's score.
    Decks without a model fall back to the checklist (with lam: overridden by players' keep rates)."""
    from . import mulligan as M
    me = g.players[p]
    deck = M.deck_key([g.c(u).def_id for u in me.deck + hand])
    if deck is None or deck not in M.load_models():
        back = GreedyPolicy.mulligan(policy, g, p, hand) or []
        prior = M.duels_prior(deck) if (lam and deck) else {}
        if prior:
            back, seen = set(back), {}
            for u in sorted(hand, key=lambda u: g.c(u).d.cost):
                c = g.c(u).def_id
                k = seen[c] = seen.get(c, 0) + 1
                if c in prior:
                    (back.add if prior[c][min(k - 1, 2)] < 0 else back.discard)(u)
            back = [u for u in hand if u in back]
        return back
    opp = None if blind else known_opp_deck(policy)
    ids = [g.c(u).def_id for u in hand]
    back, _ = M.choose_bottom(ids, [g.c(u).def_id for u in me.deck], int(g.first == p), deck, opp,
                              rng=policy.rng, lam=lam)
    return [hand[i] for i in back]


def human_mulligan(policy, g, p, hand, temp=1.0):
    """Mulligan like duels.ink players (lorcana/duels_mulligan.human_bottom): each card kept with the probability
    players keep it, so the AI's keep rates and put-back counts match people's (2026-12-09, opt-in:
    mull="human"; mull_temp < 1 sharpens toward the common choice)."""
    from . import duels_mulligan as DM
    me = g.players[p]
    ids = [g.c(u).def_id for u in hand]
    back = DM.human_bottom(ids, [g.c(u).def_id for u in me.deck] + ids, g.first == p, policy.rng, temp)
    return [hand[i] for i in back]


def duels_mulligan(policy, g, p, hand):
    """Keep what real duels.ink players keep with this deck (lorcana/duels_mulligan.py), on the play or
    on the draw. Decks without duels.ink data fall back to the learned model."""
    from . import duels_mulligan as DM
    me = g.players[p]
    deck = DM.deck_key([g.c(u).def_id for u in me.deck + hand])
    back = DM.choose_bottom([g.c(u).def_id for u in hand], deck, g.first == p) if deck else None
    if back is None:   # no full duels.ink data for this deck: the archetype panel's ~15 cards
        back = DM.panel_bottom([g.c(u).def_id for u in hand], [g.c(u).def_id for u in me.deck + hand])
    if back is None:
        return model_mulligan(policy, g, p, hand)
    return [hand[i] for i in back]


def duels_hand_mulligan(policy, g, p, hand, lam=None):
    """Whole-hand mulligan: the learned hand model (shape, curve, ink) plus duels.ink players' card
    preferences, scored over every way to bottom part of the hand (lorcana/duels_mulligan.py)."""
    from . import duels_mulligan as DM
    from . import mulligan as M
    me = g.players[p]
    all_ids = [g.c(u).def_id for u in me.deck + hand]
    deck = DM.deck_key(all_ids)
    back = None
    if deck:
        back = DM.choose_bottom_hand([g.c(u).def_id for u in hand], [g.c(u).def_id for u in me.deck],
                                     g.first == p, deck, model_deck=M.deck_key(all_ids),
                                     lam=policy.duels_lam if lam is None else lam, rng=policy.rng)
    if back is None:   # no full duels.ink data (Princess Aggro, Leviathan, Retro Device): the archetype panel
        pv = DM.panel_values(all_ids)
        if pv is not None:
            back = DM.choose_bottom_hand([g.c(u).def_id for u in hand], [g.c(u).def_id for u in me.deck],
                                         g.first == p, None, model_deck=M.deck_key(all_ids),
                                         lam=policy.duels_lam if lam is None else lam, rng=policy.rng, values=pv)
    if back is None:
        return model_mulligan(policy, g, p, hand)
    return [hand[i] for i in back]


# --------------------------------------------------------------- simulation mulligan
BLIND_POOL = ["amber-steel-worlds", "porfiry"]   # decks we might face in game 1


def mulligan_candidates(g, p, hand, heuristic):
    """Sensible ways to mulligan this hand, as lists of uids to bottom."""
    D = lambda u: g.c(u).d
    cands = [[], list(heuristic)]
    unink = [u for u in hand if not D(u).inkable]
    big = [u for u in hand if D(u).cost >= 5]
    cands += [unink, big, list(dict.fromkeys(unink + big))]
    # "game plan" keep: the best card at each cost 1-4 (a curve), any shift card whose base is kept
    # and the base for a kept shift card, plus a second 1- or 2-drop; bottom the rest
    keep = []
    for cost in (1, 2, 3, 4):
        at = sorted([u for u in hand if D(u).cost == cost], key=lambda u: -char_value_static(D(u)))
        keep += at[:1]
    cheap = [u for u in hand if D(u).cost <= 2 and u not in keep]
    keep += cheap[:1]
    names = {D(u).name for u in keep}
    for u in hand:
        if u not in keep and D(u).shift is not None and (D(u).shift_names or (D(u).name,))[0] in names:
            keep.append(u)
    for u in list(keep):
        if D(u).shift is not None:
            base = [v for v in hand if v not in keep and D(v).name in (D(u).shift_names or (D(u).name,))]
            keep += base[:1]
    cands.append([u for u in hand if u not in keep])
    # single swaps: bottom only the most expensive card / only the worst uninkable
    if hand:
        cands.append([max(hand, key=lambda u: D(u).cost)])
    if unink:
        cands.append([max(unink, key=lambda u: D(u).cost)])
    out, seen = [], set()
    for c in cands:
        key = tuple(sorted(c))
        if key not in seen and len(c) <= 7:
            seen.add(key)
            out.append(c)
    return out


def _mull_rollout(g, p, keep_ids, bottom_ids, opp_deck, seed, turns):
    """Play the first `turns` rounds from a hand of keep_ids (+ replacements), greedy on both sides."""
    from .decks import DECKS  # noqa: F401  (decks are lists of ids)
    o = g.opp(p)
    my_deck = [g.c(u).def_id for u in g.players[p].deck + g.players[p].hand]
    decks = [None, None]
    decks[p], decks[o] = my_deck, opp_deck
    pol = GreedyPolicy(seed)
    pol.simulating = True
    h = Game(decks, [pol, pol], seed=seed, first=g.first)
    me = h.players[p]
    # move the kept cards into hand, bottomed ones to the bottom, then draw replacements
    pool = list(me.deck)
    hand = []
    for cid in keep_ids:
        u = next(x for x in pool if h.c(x).def_id == cid)
        pool.remove(u); hand.append(u)
    bottom = []
    for cid in bottom_ids:
        u = next(x for x in pool if h.c(x).def_id == cid)
        pool.remove(u); bottom.append(u)
    me.deck = pool + bottom
    for u in hand:
        h.c(u).zone = "hand"
    me.hand = hand
    h.draw(p, len(bottom_ids))
    h.draw(o, 7)
    back = pol.mulligan(h, o, list(h.players[o].hand)) or []
    for u in back:
        h.players[o].hand.remove(u); h.c(u).zone = "deck"; h.players[o].deck.append(u)
    h.draw(o, len(back))
    try:
        for _ in range(2 * turns):
            h.take_turn()
    except GameOver:
        pass
    return evaluate(h, p)


def sim_mulligan(policy, g, p, hand, blind=False, rollouts=24, turns=3):
    from .decks import DECKS
    from .engine import Game as _G  # noqa: F401
    heuristic = GreedyPolicy.mulligan(policy, g, p, hand) or []
    cands = mulligan_candidates(g, p, hand, heuristic)
    o = g.opp(p)
    actual_opp = [g.c(u).def_id for pl in [g.players[o]] for u in pl.deck + pl.hand + pl.play]
    seeds = [policy.rng.randrange(1 << 30) for _ in range(rollouts)]
    if blind and policy.deck_prior:   # Bo3 games 2-3: test hands against the deck(s) we saw
        rr = random.Random(seeds[0])
        names, ws = zip(*policy.deck_prior.items())
        opp_decks = [DECKS[rr.choices(names, ws)[0]] for _ in range(rollouts)]
    elif blind:
        pool = [d for d in BLIND_POOL]
        opp_decks = [DECKS[pool[i % len(pool)]] for i in range(rollouts)]
    else:
        opp_decks = [actual_opp] * rollouts
    best, best_v = heuristic, -1e18
    for c in cands:
        keep_ids = [g.c(u).def_id for u in hand if u not in c]
        bottom_ids = [g.c(u).def_id for u in c]
        v = sum(_mull_rollout(g, p, keep_ids, bottom_ids, opp_decks[i], seeds[i], turns)
                for i in range(rollouts)) / rollouts
        if v > best_v:
            best, best_v = c, v
    return list(best)


class _Answer(_QuickPolicy):
    """Copy-of-the-game stand-in for GreedyPolicy._search_decision: answers the first choice that offers card `u`
    with `u`, and every other choice like the quick policy."""

    def __new__(cls, *args, **kw):
        q = _QuickPolicy.__new__(_QuickPolicy)
        q.__class__ = cls
        return q

    def __init__(self, u):
        self.answer_u = u
        self.used = False

    def choose(self, g, p, kind, options, info):
        if not self.used and isinstance(options, list) and self.answer_u in options:
            self.used = True
            return self.answer_u
        return _QuickPolicy.choose(self, g, p, kind, options, info)

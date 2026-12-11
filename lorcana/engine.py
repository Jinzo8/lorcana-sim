"""Core rules engine for Disney Lorcana (two-player, Core constructed, Bo1).

Based on the Disney Lorcana Comprehensive Rules v2.0.0 (effective 2026-02-05).
Simplifications are listed in README.md.
"""
import copy
import random
from dataclasses import dataclass, field

from .cards import card as cdef, canon
from . import decision as _decision

WIN_LORE = 20
MAX_TURNS = 80  # safety cap; game is a draw if reached


@dataclass
class CardInst:
    uid: int
    def_id: str
    owner: int
    zone: str = "deck"          # deck | hand | play | inkwell | discard | under
    exerted: bool = False
    damage: int = 0
    entered_turn: int = -1      # game turn number it entered play (for drying)
    under: list = field(default_factory=list)   # uids under this card (shift base / boost)
    tmp: dict = field(default_factory=dict)     # "this turn" modifiers
    used: set = field(default_factory=set)      # once-per-turn ability flags
    mods: list = field(default_factory=list)    # (stat, amount, expires_at_start_of_player)
    at: int = -1                                # uid of the location this character is at (-1: none)

    def __post_init__(self):
        self.def_id = canon(self.def_id)   # other printings -> the id abilities are keyed on
        self.d = cdef(self.def_id)   # cached card definition

    def copy(self):
        # Explicit field-by-field copy: much faster than __dict__.update under PyPy.
        # Keep in sync with the fields above.
        n = CardInst.__new__(CardInst)
        n.uid, n.def_id, n.owner, n.zone = self.uid, self.def_id, self.owner, self.zone
        n.exerted, n.damage, n.entered_turn, n.d = self.exerted, self.damage, self.entered_turn, self.d
        n.under, n.tmp, n.used, n.mods = list(self.under), dict(self.tmp), set(self.used), list(self.mods)
        n.at = self.at
        return n


@dataclass
class PlayerState:
    idx: int
    lore: int = 0
    deck: list = field(default_factory=list)
    hand: list = field(default_factory=list)
    play: list = field(default_factory=list)
    inkwell: list = field(default_factory=list)
    discard: list = field(default_factory=list)
    discounts: list = field(default_factory=list)   # pending "next character costs N less"
    class_discounts: list = field(default_factory=list)  # (N, classes): "next Princess or Queen character costs N less"
    chars_played: int = 0
    inked: bool = False
    turns_taken: int = 0
    missed_ink: int = 0      # turns (within first 6) without inking
    ink_drops: int = 0       # Mickey Best in Town HOT DOG
    no_actions_until: int = -1  # can't play actions until start of this player's turn (Toulouse)
    no_challenges_until: int = -1  # no character can challenge until start of this player's turn (Pocahontas)
    discarded_turn: int = 0  # cards put into this player's discard this turn (Milo Thatch)
    hand_discarded_turn: int = 0  # cards this player discarded from hand this turn (Discarded Armor, Maximus)
    # public information for opponent modelling (see ai.OppModel)
    known_hand: set = field(default_factory=set)   # cards in hand the opponent has seen (bounced, returned, revealed)
    unspent_last: int = 0    # ink left unused at the end of this player's last turn
    # cards put into the inkwell from hand: the rules reveal them first (CR 4.2.1.1), so they are public.
    # Cards inked by an effect stay hidden (CR 4.2.3.2) and never land here.
    revealed_ink: set = field(default_factory=set)
    ink_log: list = field(default_factory=list)     # (turn, def_id, hand size before inking) per ink from hand
    skipped_ink_last: bool = False   # last turn ended without inking although the hand was not empty
    mulligan_n: int = -1             # cards put back when altering the opening hand (public count), -1 = not yet
    turn_stats: list = field(default_factory=list)  # per finished turn: (quests, challenges, characters played, ink left)
    # this-turn counters for card conditions (generic.py)
    played_types: dict = field(default_factory=dict)    # "character"/"action"/"song"/"item"/"location"/"cls:X" -> n
    type_discounts: dict = field(default_factory=dict)  # "item"/"action"/... -> ink off the next one
    quested_turn: int = 0
    challenged_turn: int = 0

    def copy(self):
        # Explicit copy (fast under PyPy). Keep in sync with the fields above.
        q = PlayerState.__new__(PlayerState)
        q.idx, q.lore, q.chars_played, q.inked = self.idx, self.lore, self.chars_played, self.inked
        q.turns_taken, q.missed_ink, q.ink_drops = self.turns_taken, self.missed_ink, self.ink_drops
        q.no_actions_until, q.discarded_turn = self.no_actions_until, self.discarded_turn
        q.hand_discarded_turn = self.hand_discarded_turn
        q.no_challenges_until = self.no_challenges_until
        q.deck, q.hand, q.play = list(self.deck), list(self.hand), list(self.play)
        q.inkwell, q.discard, q.discounts = list(self.inkwell), list(self.discard), list(self.discounts)
        q.class_discounts = list(self.class_discounts)
        q.known_hand, q.unspent_last = set(self.known_hand), self.unspent_last
        q.revealed_ink, q.ink_log = set(self.revealed_ink), list(self.ink_log)
        q.skipped_ink_last, q.mulligan_n = self.skipped_ink_last, self.mulligan_n
        q.turn_stats = self.turn_stats   # append-only history: shared between copies, copied on write below
        q.played_types, q.type_discounts = dict(self.played_types), dict(self.type_discounts)
        q.quested_turn, q.challenged_turn = self.quested_turn, self.challenged_turn
        return q


def _also_named(def_id):
    abil = _G.abil
    a = abil(def_id)
    return a.flags.get("also_named") if a is not None else None


def _shift_any_onto(def_id):
    abil = _G.abil
    a = abil(def_id)
    return a is not None and "shift_onto_any" in a.flags


class GameOver(Exception):
    pass


def _check_answer(d, pick):
    """Strict mode: a policy's answer must be one of the options, or None only where the choice is optional."""
    if pick is None:
        if d.min > 0 and d.options:
            raise _decision.UnknownDecision(f"no answer to a forced {d.legacy_kind} choice")
        return
    if isinstance(pick, (list, tuple)):
        return
    if d.options and pick not in d.options:
        raise _decision.UnknownDecision(f"answer {pick!r} to {d.legacy_kind} is not one of the options")


class Game:
    reveal_colors = False   # True: ink colours of both decks are shown before the mulligan (lorcana/matchup.py)
    public_colors = None    # [colours of P0's deck, of P1's deck] once revealed
    strict_decisions = _decision.strict_default()   # unknown choice kinds and invalid answers raise (tests, fuzz)
    resolving = ()          # (source uid, ability text) of the abilities resolving, innermost last
    bag = None              # triggered abilities waiting to resolve (generic.bag_scope), None when no bag is open
    bag_seq = 0
    cur_effect = None       # the effect tuple resolving (generic._effect), for Decision.ir
    cur_call = None         # (src, player, effect, ctx) of that effect, so a bot can replay it on a copy

    def __init__(self, decks, policies, seed=None, first=None, log=False):
        self.rng = random.Random(seed)
        self.policies = policies
        self.cards = {}
        self._owned = set()
        self.players = [PlayerState(0), PlayerState(1)]
        self.turn = 0
        self.winner = None
        self.ended = False
        self.logging = log
        self.opening = [None, None]
        self.log_lines = []
        self.track = None   # set to {} to record per-card stats (match.py); never copied into lookahead clones
        self.banished_turn = 0      # characters banished this turn (card conditions)
        self.banished_ids = ()
        self.challenge_ctx = None   # (attacker, defender) while a challenge resolves
        self.banish_batch = ()      # cards banished in the same event as the one being banished (banish_together)
        self.singers = ()           # characters singing the song that is resolving
        self.left_discard_turn = 0  # cards that left a discard this turn
        self.turn_fx = ()           # (player, effect) for 'for the rest of this turn' effects of actions
        self.banish_info = None     # (uid, cards under it, its strength, exerted character there) of the last banish
        self.locks = ()             # (locked player, until start of this player's turn, what) e.g. "items"
        self.drop_used = 0          # ink drops used by the last payment ("if you removed an ink drop to play")
        self.defer = None           # while a batch is banished: [(owner, banish_info, callback)] its triggers wait on
        uid = 0
        for p, deck in enumerate(decks):
            for def_id in deck:
                self.cards[uid] = CardInst(uid, def_id, p)
                self._owned.add(uid)
                self.players[p].deck.append(uid)
                uid += 1
        for p in self.players:
            self.rng.shuffle(p.deck)
        self.refresh_auras()
        self.first = self.rng.randrange(2) if first is None else first
        self.active = self.first

    # ------------------------------------------------------------------ utils
    def refresh_auras(self):
        """Cards whose continuous effects change other cards' numbers (empty for the hand-written decks,
        so they pay nothing for it). Call again after adding cards to a game by hand."""
        has_aura, has_ev = _G.has_aura, _G.has_ev
        self.aura_ids = frozenset(c.def_id for c in self.cards.values() if has_aura(c.def_id))
        self.ev_ids = frozenset(c.def_id for c in self.cards.values() if has_ev(c.def_id))

    def log(self, msg, p=None):
        """p: the player the line is about, when it is not the active player (e.g. mulligans before turn 1)."""
        if self.logging:
            self.log_lines.append(f"T{self.turn} P{self.active if p is None else p}: {msg}")

    def clone(self):
        """Fast structural copy (much cheaper than deepcopy)."""
        g = Game.__new__(Game)
        g.__dict__.update(self.__dict__)
        # copy-on-write rng: both games share the generator until either one draws from it (most
        # lookahead copies never shuffle or pick at random, and copying the state is not cheap)
        g._rng_own = False
        self._rng_own = False
        # copy-on-write: both games share card objects until one of them touches a card
        g.cards = dict(self.cards)
        g._owned = set()
        self._owned = set()
        ps = []
        for pl in self.players:
            ps.append(pl.copy())
        g.players = ps
        g.logging = False
        g.log_lines = []
        g.track = None
        g.defer = None     # a lookahead copy taken mid-batch resolves its own banishes at once
        g.bag = None       # ... and its own triggers (abilities still waiting in this game's bag are not copied)
        return g

    @property
    def rng(self):
        if not self._rng_own:
            r = random.Random.__new__(random.Random)   # skip seeding (os.urandom); setstate fills it
            r.setstate(self._rng.getstate())
            self._rng, self._rng_own = r, True
        return self._rng

    @rng.setter
    def rng(self, r):
        self._rng, self._rng_own = r, True

    def c(self, uid) -> CardInst:
        if uid in self._owned:
            return self.cards[uid]
        n = self.cards[uid].copy()
        self.cards[uid] = n
        self._owned.add(uid)
        return n

    def cr(self, uid) -> CardInst:
        """Read-only access: no copy-on-write. Never modify the returned card; use c() for that."""
        return self.cards[uid]

    def opp(self, p):
        return 1 - p

    def name(self, uid):
        return self.c(uid).d.full_name

    def ask(self, p, kind, options, **info):
        """Ask player p's policy to make a choice. Returns an element of options (or None if allowed)."""
        if not options and not info.get("allow_none", True):
            return None
        d = info.get("decision")
        if d is None:
            d = info["decision"] = _decision.make(self, p, kind, options, info, strict=self.strict_decisions)
        pol = self.policies[p]
        if d.has_default and not getattr(pol, "typed_decisions", False):
            # a choice a hand-written card used to make by a fixed rule (roadmap step 2): bots that don't read typed
            # decisions keep that rule's answer, so rollouts and random policies play these cards as before
            pick = d.default
        else:
            pick = pol.choose(self, p, kind, options, info)
        if self.strict_decisions:
            _check_answer(d, pick)
        if self.logging:
            self._log_pick(p, kind, pick)
        return pick

    def _log_pick(self, p, kind, pick):
        """Log which card(s) a choice picked, so effect lines show their targets."""
        if kind == "choose_mode" and isinstance(pick, int):
            self.log(f"    P{p} chooses mode {pick + 1}")
            return
        picks = pick if isinstance(pick, (list, tuple)) else [pick]
        if not picks or any(isinstance(x, bool) or not isinstance(x, int) or x not in self.cards for x in picks):
            return
        names = ", ".join(self.name(x) + ("" if self.cards[x].owner == p else f" (P{self.cards[x].owner}'s)")
                          for x in picks)
        self.log(f"    P{p} picks {names} [{kind}]")

    def decide(self, p, kind, default, **info):
        """A yes/no the sim answers with a fixed rule (default), e.g. the opponent's side of Hades' deal. A policy
        with a decide() method may answer it instead (the human-game check tries the other answer)."""
        f = getattr(self.policies[p], "decide", None)
        return default if f is None else f(self, p, kind, default, info)

    def prefer(self, p, kind, options, default):
        """A pick among options the sim makes by a fixed rule (default); a policy with a prefer() method may answer
        it instead. Kinds: "luisa_from" (I CAN TAKE IT: whose damage to take), "twin_blades_own" (Wasabi with no
        opposing character to hit)."""
        f = getattr(self.policies[p], "prefer", None)
        x = default if f is None else f(self, p, kind, options, default)
        return x if x in options else default

    def chars(self, p):
        cards = self.cards
        return [u for u in self.players[p].play if cards[u].d.type == "character"]

    def all_chars(self):
        return self.chars(0) + self.chars(1)

    def is_dry(self, uid):
        """In play since before this turn (quest, sing, exert abilities). Rush only lets a character
        challenge the turn it is played: use can_challenge_now for challenges."""
        return self.cards[uid].entered_turn < self.turn

    def can_challenge_now(self, uid):
        return self.cards[uid].entered_turn < self.turn or self.has_rush(uid)

    # ------------------------------------------------ derived (static) values
    from .abilities import (strength, willpower, lore_value, resist, has_support, has_alert,
                            has_evasive, has_rush, has_ward, has_bodyguard, has_reckless,
                            can_challenge_ready, can_ready, challenger_bonus, has_class,
                            can_quest, can_challenge, can_be_challenged)
    from .generic import flag

    # ------------------------------------------------------------- zone moves
    def move(self, uid, zone):
        c = self.c(uid)
        pl = self.players[c.owner]
        old = c.zone
        if zone == "hand" and c.zone in ("play", "discard", "inkwell", "under"):
            pl.known_hand.add(uid)      # moved to hand from a public zone: both players know it
        elif zone != "hand":
            pl.known_hand.discard(uid)
        if c.zone == "inkwell" and zone != "inkwell":
            pl.revealed_ink.discard(uid)
        for z in ("deck", "hand", "play", "inkwell", "discard"):
            lst = getattr(pl, z)
            if uid in lst:
                lst.remove(uid)
        c.zone = zone
        if zone in ("deck", "hand", "play", "inkwell", "discard"):
            getattr(pl, zone).append(uid)
        if zone == "discard":
            pl.discarded_turn += 1
            if old == "hand":
                pl.hand_discarded_turn += 1
        if zone != "play":
            c.exerted = False
            c.damage = 0
            if c.at != -1:
                c.at = -1
            if c.d.type == "location":
                for x in pl.play:
                    if self.cards[x].at == uid:
                        self.c(x).at = -1
        # fresh containers on every zone change (clones share containers of cards not in play)
        c.tmp = {}
        c.used = set()
        c.mods = []
        c.under = list(c.under)
        if old == "discard" and zone != "discard":
            self.left_discard_turn += 1
        if zone == "discard" and old in ("hand", "deck") and not c.d.handwritten:
            abil, fire = _G.abil, _G.fire
            a = abil(c.def_id)
            trig = "self_discarded" if old == "hand" else "self_milled"
            if a is not None and trig in a.by_trigger:
                fire(self, uid, trig, {"controller": c.owner})
        if zone == "inkwell" and self.aura_ids:
            aura_flag = _G.aura_flag
            if aura_flag(self, uid, "ink_exerted"):
                c.exerted = True
        if self.ev_ids and old != zone:
            emit = _G.emit
            if zone == "inkwell":
                emit(self, "ink", {"prev": [uid], "player": c.owner})
            elif zone == "discard" and old in ("hand", "deck"):
                emit(self, "discard" if old == "hand" else "mill", {"prev": [uid], "player": c.owner})
            if old == "discard":
                emit(self, "leave_discard", {"prev": [uid], "player": c.owner})
        if old == "play" and zone != "play" and not c.d.handwritten:
            # "when this character leaves play": banished, returned to hand, put into a deck or an inkwell
            a = _G.abil(c.def_id)
            if a is not None and "leaves_play" in a.by_trigger:
                fn = lambda: _G.fire(self, uid, "leaves_play", {"controller": c.owner})
                if self.defer is not None:
                    self.defer.append((c.owner, self.banish_info, fn))
                else:
                    fn()

    def draw(self, p, n=1):
        pl = self.players[p]
        for _ in range(n):
            if not pl.deck:
                return
            uid = pl.deck.pop(0)
            self.move(uid, "hand")
            if self.ev_ids:
                emit = _G.emit
                emit(self, "draw", {"prev": [uid], "player": p})

    def put_bottom(self, p, uids):
        pl = self.players[p]
        for u in uids:
            if u in pl.deck:
                pl.deck.remove(u)
            pl.deck.append(u)
            self.c(u).zone = "deck"

    def put_under(self, u):
        """Put the top card of u's owner's deck facedown under u (Boost)."""
        c = self.c(u)
        pl = self.players[c.owner]
        if not pl.deck:
            return
        top = pl.deck.pop(0)
        self.c(top).zone = "under"
        c.under.append(top)
        on_boost = _G.on_boost
        on_boost(self, u)

    def ink_top_of_deck(self, p, exerted=True):
        pl = self.players[p]
        if pl.deck:
            uid = pl.deck.pop(0)
            self.move(uid, "inkwell")
            self.c(uid).exerted = exerted

    def ready_ink(self, p):
        return [u for u in self.players[p].inkwell if not self.cards[u].exerted]

    def ink_available(self, p):
        return len(self.ready_ink(p)) + self.players[p].ink_drops

    def pay_ink(self, p, n):
        avail = self.ready_ink(p)
        pl = self.players[p]
        assert len(avail) + pl.ink_drops >= n, "not enough ink"
        for u in avail[:n]:
            self.c(u).exerted = True
        used = max(0, n - len(avail))
        self.drop_used = used
        if used:
            pl.ink_drops -= used
            if self.ev_ids:
                emit = _G.emit
                emit(self, "drop_removed", {"player": p, "prev": [], "amount": used})

    def get_drop(self, p, n=1):
        """p gets n ink drops (Baymax - Amped Up: a card from the top of the deck into the inkwell instead)."""
        for _ in range(n):
            if self.aura_ids and self.players[p].deck and any(
                    self.cards[u].def_id == "14-158" for u in self.players[p].play):
                self.ink_top_of_deck(p)
            else:
                self.players[p].ink_drops += 1
        if (p, "got_drop") not in self.turn_fx:
            self.turn_fx = self.turn_fx + ((p, "got_drop"),)

    def banish_together(self, uids):
        """Banish several cards in one event ("banish all ...", "any number of chosen ..."): a card that triggers on
        your characters being banished sees every one of them, also when it is banished in the same event."""
        uids = [u for u in uids]
        before, before_defer = self.banish_batch, self.defer
        self.banish_batch = tuple(uids)
        self.defer = []
        try:
            for u in uids:
                if self.cards[u].zone == "play":
                    self.banish(u)
            queued = self.defer
            self.defer = before_defer
            # CR 1.8.2: the triggered abilities wait until every card of the event is gone; the active player's
            # cards' abilities resolve first (CR 7.4.3, simplified: by the banished card's owner)
            a = self.active
            for owner, info, fn in sorted(queued, key=lambda x: x[0] != a):
                self.banish_info = info
                fn()
        finally:
            self.banish_batch = before
            self.defer = before_defer

    def banish(self, uid):
        c = self.c(uid)
        if c.zone != "play":
            return
        if not c.d.handwritten and self.flag(uid, "banish_to_ink"):   # 'put them into your inkwell instead'
            self.log(f"{self.name(uid)} goes to the inkwell instead of being banished")
            for u in c.under:
                self.move(u, "inkwell")
                self.c(u).exerted = True
            c.under = []
            self.move(uid, "inkwell")
            self.c(uid).exerted = True
            return
        self.log(f"{self.name(uid)} is banished")
        if not c.d.handwritten or self.ev_ids:
            self.banish_info = (uid, tuple(c.under), self.strength(uid),
                                c.d.type == "location" and any(self.cards[x].at == uid and self.cards[x].exerted
                                                               for x in self.players[c.owner].play))
        for u in c.under:
            self.move(u, "discard")
        c.under = []
        was_at = c.at
        self.move(uid, "discard")
        if c.d.type == "character":
            self.banished_turn += 1
            self.banished_ids = self.banished_ids + (c.def_id,)
        if self.defer is not None:
            self.defer.append((c.owner, self.banish_info, lambda: self._banished_triggers(uid, was_at)))
        else:
            self._banished_triggers(uid, was_at)

    def _banished_triggers(self, uid, was_at):
        """Abilities that trigger on uid being banished (it is in the discard now)."""
        c = self.cr(uid)
        if not c.d.handwritten:
            on_banished = _G.on_banished
            ctx = self.challenge_ctx
            in_ch = ctx is not None and uid in ctx
            by = None if not in_ch else (ctx[1] if uid == ctx[0] else ctx[0])
            on_banished(self, uid, in_ch, by)
        elif self.challenge_ctx is not None and uid in self.challenge_ctx:
            on_banished = _G.on_banished
            ctx = self.challenge_ctx
            on_banished(self, uid, True, ctx[1] if uid == ctx[0] else ctx[0])
        elif c.d.type == "character":
            _G.your_banished(self, uid)   # Belle - Snowfield Strategist & co. see hand-written characters too
        if self.ev_ids:
            emit = _G.emit
            ctx = self.challenge_ctx
            in_ch = ctx is not None and uid in ctx
            if in_ch and c.d.type == "character":
                self.turn_fx = self.turn_fx + ((c.owner, "ch_banished"),)
            emit(self, "banished", {"prev": [uid], "in_challenge": in_ch, "at": was_at,
                                    "by": (ctx[1] if uid == ctx[0] else ctx[0]) if in_ch else None})

    def deal_damage(self, uid, amount, source=None, ignore_resist=False):
        """Deal damage after Resist. Returns damage actually dealt."""
        prevent_damage = _A.prevent_damage
        c = self.c(uid)
        if c.zone != "play" or amount <= 0:
            return 0
        if not ignore_resist:
            amount = max(0, amount - self.resist(uid))
        if amount > 0 and prevent_damage(self, uid):
            amount = 0
        c.damage += amount
        if amount and self.aura_ids and (c.owner, "damaged") not in self.turn_fx:
            self.turn_fx = self.turn_fx + ((c.owner, "damaged"),)
        if amount and self.ev_ids:
            emit = _G.emit
            emit(self, "damage", {"prev": [uid], "source": source, "amount": amount})
        return amount

    def put_damage(self, uid, n):
        """Put or move damage counters (not "dealt": Resist and "dealt damage" shields don't apply, but the
        character still takes the damage, so "would take damage" replacements like Lilo - Bundled Up do)."""
        c = self.c(uid)
        if c.zone == "play" and n > 0:
            if _A.prevent_take(self, uid):
                return
            c.damage += n

    def heal(self, uid, n):
        c = self.c(uid)
        had = c.damage
        c.damage = max(0, c.damage - n)
        if had > c.damage and self.aura_ids is not None and (c.owner, "healed") not in self.turn_fx:
            self.turn_fx = self.turn_fx + ((c.owner, "healed"),)
        if had > c.damage and self.ev_ids:
            emit = _G.emit
            emit(self, "heal", {"prev": [uid], "amount": had - c.damage, "player": c.owner})

    def gain_lore(self, p, n):
        if n > 0:
            self.players[p].lore += n

    # ----------------------------------------------------------- state checks
    def state_check(self):
        changed = True
        while changed:
            changed = False
            for p in (self.active, self.opp(self.active)):
                if self.players[p].lore >= WIN_LORE and not self.ended:
                    self.end_game(p)
            aura = self.aura_ids
            doomed = []
            for uid in self.players[0].play + self.players[1].play:
                c = self.cards[uid]
                if c.damage == 0 and not aura and not c.mods and not c.tmp and c.d.willpower > 0:
                    continue   # fast path: willpower can only be its printed value or more here
                if c.d.type in ("character", "location") and c.damage >= self.willpower(uid):
                    doomed.append(uid)
            if doomed:
                # CR 1.8.4: everything one check finds is banished at once; triggered abilities wait (CR 1.8.2)
                self.banish_together(doomed)
                changed = True

    def end_game(self, winner):
        self.winner = winner
        self.ended = True
        self.log(f"GAME OVER: P{winner} wins" if winner is not None else "GAME OVER: draw")
        raise GameOver()

    # ------------------------------------------------------------------ setup
    def setup(self):
        for p in (self.first, self.opp(self.first)):
            self.draw(p, 7)
        if self.reveal_colors:   # both decks' ink colours are public before the mulligan (lorcana/matchup.py)
            from .matchup import reveal
            reveal(self)
        for p in (self.first, self.opp(self.first)):
            pl = self.players[p]
            dealt = list(pl.hand)
            back = self.policies[p].mulligan(self, p, list(pl.hand)) or []
            if back:
                for u in back:
                    pl.hand.remove(u)
                    self.c(u).zone = "deck"
                    pl.deck.append(u)
                self.draw(p, len(back))
                self.rng.shuffle(pl.deck)
            self.log(f"P{p} mulligans {len(back)}", p)
            pl.mulligan_n = len(back)
            self.opening[p] = {"dealt": [self.c(u).def_id for u in dealt],
                               "bottomed": [self.c(u).def_id for u in back],
                               "kept": [self.c(u).def_id for u in pl.hand]}
            if self.track is not None:
                self.track.setdefault("mulligan", [0, 0])[p] = len(back)
                self.track.setdefault("opening", [[], []])[p] = [self.c(u).def_id for u in pl.hand]

    # ------------------------------------------------------------- turn flow
    def play_game(self):
        try:
            self.setup()
            while not self.ended:
                self.take_turn()
        except GameOver:
            pass
        return self.winner

    def begin_turn(self):
        start_of_turn = _A.start_of_turn
        p = self.active
        pl = self.players[p]
        self.turn += 1
        pl.turns_taken += 1
        pl.discounts = []
        pl.class_discounts = []
        pl.chars_played = 0
        pl.inked = False
        pl.played_types = {}
        pl.type_discounts = {}
        pl.quested_turn = pl.challenged_turn = 0
        self.banished_turn = 0
        self.banished_ids = ()
        self.left_discard_turn = 0
        self.turn_fx = ()
        if self.locks:
            self.locks = tuple(x for x in self.locks if x[1] != p)
        for q in self.players:
            q.discarded_turn = 0
            q.hand_discarded_turn = 0
        for u in pl.play + pl.inkwell:
            c = self.c(u)
            if c.zone == "play" and not self.can_ready(u):
                continue
            c.exerted = False
        for u in self.players[0].play + self.players[1].play:
            c = self.c(u)
            c.tmp = {}
            c.used = set()
            if c.mods:
                c.mods = [m for m in c.mods if m[2] != p]
        for q in self.players:
            if q.no_actions_until == p:
                q.no_actions_until = -1
            if q.no_challenges_until == p:
                q.no_challenges_until = -1
        start_of_turn(self, p)
        # locations: gain their lore at the start of your turn
        for u in pl.play:
            c = self.cards[u]
            if c.d.type == "location":
                self.gain_lore(p, self.lore_value(u))
        generic = _G
        generic.start_of_turn(self, p)
        self.state_check()
        if not (p == self.first and pl.turns_taken == 1):
            self.draw(p)
        self.state_check()

    def end_turn(self):
        end_of_turn = _A.end_of_turn
        p = self.active
        if not self.players[p].inked and self.players[p].turns_taken <= 6:
            self.players[p].missed_ink += 1
        self.players[p].unspent_last = self.ink_available(p)
        self.players[p].skipped_ink_last = not self.players[p].inked and bool(self.players[p].hand)
        pl_ = self.players[p]
        pl_.turn_stats = pl_.turn_stats + [(pl_.quested_turn, pl_.challenged_turn, pl_.chars_played, pl_.unspent_last)]
        # The active player's end-of-turn triggers resolve first, then the other player's (Goliath is the only
        # Core card that triggers at the end of an opponent's turn), with a game state check after each one.
        end_of_turn(self, p)
        self.state_check()
        generic = _G
        generic.end_of_turn(self, p)
        _A.goliath_end(self, p, self.opp(p))
        self.state_check()
        for u in list(self.players[p].play):
            if self.cards[u].d.temp_shift and self.cards[u].tmp.get("temp_shift"):
                self._unshift(u)
        # "this turn" effects end before the end-of-turn game state check, so a character kept alive only by
        # a +willpower this turn is banished now, not after the next player's start-of-turn abilities
        for u in self.players[0].play + self.players[1].play:
            self.c(u).tmp = {}
        self.state_check()
        if not self.players[p].deck:
            self.log(f"P{p} ends turn with an empty deck and loses")
            self.end_game(self.opp(p))
        if self.turn >= MAX_TURNS:
            self.end_game(None)
        self.active = self.opp(p)

    def take_turn(self):
        self.begin_turn()
        pol = self.policies[self.active]
        while True:
            actions = self.legal_actions()
            act = pol.choose_action(self, self.active, actions)
            if act[0] == "end":
                break
            self.do(act)
        self.end_turn()

    # ---------------------------------------------------------- legal moves
    def char_cost(self, p, uid, base):
        cost_modifier = _A.cost_modifier
        pl = self.players[p]
        n = base - sum(pl.discounts) + cost_modifier(self, p, uid)
        if pl.class_discounts:
            n -= sum(k for k, cls in pl.class_discounts if self._discount_fits(uid, cls))
        return max(0, n)

    def _discount_fits(self, uid, classes):
        d = self.cards[uid].d
        return any(d.has_class(c) for c in classes)

    def _use_discounts(self, pl, uid):
        """A character was paid for: 'the next character' discounts are used up, and so are the class ones it fit."""
        pl.discounts = []
        if pl.class_discounts:
            pl.class_discounts = [x for x in pl.class_discounts if not self._discount_fits(uid, x[1])]

    def other_cost(self, p, uid):
        """Cost of an action, item or location (type discounts and the card's own cost reductions)."""
        cost_modifier = _A.cost_modifier
        d = self.cards[uid].d
        n = d.cost + cost_modifier(self, p, uid)
        td = self.players[p].type_discounts
        if td:
            n -= td.get("song" if d.song else d.type, 0) + (td.get("action", 0) if d.song else 0)
        return max(0, n)

    def move_cost(self, u, loc):
        n = self.cards[loc].d.move_cost
        if self.aura_ids:
            move_mod = _G.move_mod
            n += move_mod(self, u, loc)
        return max(0, n)

    def legal_actions(self):
        activated_abilities, can_play_char = _A.activated_abilities, _A.can_play_char
        p = self.active
        pl = self.players[p]
        ink = self.ink_available(p)
        no_actions = pl.no_actions_until != -1
        acts = []
        if not pl.inked:
            seen = set()
            all_ink = self.aura_ids and any(self.flag(x, "all_inkable") for x in pl.play
                                            if not self.cards[x].d.handwritten)
            for u in pl.hand:
                if (self.cards[u].d.inkable or all_ink) and self.cards[u].def_id not in seen:
                    seen.add(self.cards[u].def_id)
                    acts.append(("ink", u))
            if self.aura_ids and pl.discard:
                if any(self.flag(x, "ink_from_discard") for x in pl.play if not self.cards[x].d.handwritten):
                    for u in pl.discard:
                        if self.cards[u].d.inkable and self.cards[u].def_id not in seen:
                            seen.add(self.cards[u].def_id)
                            acts.append(("ink", u))
        seen = set()
        hand = pl.hand
        if pl.discard and ((p, "discard_play") in self.turn_fx or self.aura_ids and any(
                self.flag(x, "play_from_discard") for x in pl.play if not self.cards[x].d.handwritten)):
            hand = hand + [x for x in pl.discard if self.cards[x].d.type == "character"]
        for u in hand:
            d = self.cards[u].d
            if d.id in seen:
                continue
            seen.add(d.id)
            if self.aura_ids and not d.handwritten:
                play_ok = _G.play_ok
                if not play_ok(self, p, u):
                    continue
            if d.type == "character":
                if not can_play_char(self, p, u):
                    continue
                if self.char_cost(p, u, d.cost) <= ink:
                    acts.append(("play", u))
                sc = d.shift
                if not d.handwritten and self.aura_ids:
                    shift_cost = _G.shift_cost
                    sc = shift_cost(self, u, sc)
                if sc is not None and self.char_cost(p, u, sc) <= ink + 1:
                    names = d.shift_names or tuple(d.name.split(" & "))
                    base_cost = self.char_cost(p, u, sc)
                    if (d.duo_shift or d.combo_shift) and len(names) == 2 and base_cost <= ink:
                        # Attack of the Vine release notes: two characters, one with each name (Duo Shift must,
                        # Combo Shift may). A dual-named character underneath counts for only one name.
                        has = lambda t, n: n in self.cards[t].d.name.split(" & ")
                        mine = self.chars(p)
                        for t in mine:
                            if has(t, names[0]):
                                for t2 in mine:
                                    if t2 != t and has(t2, names[1]):
                                        acts.append(("shift", u, t, t2))
                    if d.duo_shift:
                        continue
                    for t in self.chars(p):
                        td = self.cards[t].d
                        if base_cost > ink and (td.handwritten or not self.flag(t, "shift_discount") or base_cost - 1 > ink):
                            continue
                        if d.shift_any or (d.shift_class and td.has_class(d.shift_class)) or \
                                td.name in names or any(n in td.name.split(" & ") for n in names) or \
                                (not td.handwritten and (_shift_any_onto(td.id) or _also_named(td.id) in names)):
                            acts.append(("shift", u, t))
            else:
                if d.type == "action" and no_actions:
                    continue
                if self.locks and any(x[0] == p and x[2] == d.type for x in self.locks):
                    continue
                if self.other_cost(p, u) <= ink:
                    acts.append(("play", u))
                if d.song:
                    for singers in self.singer_options(p, d):
                        acts.append(("sing", u, singers))
        locs = [u for u in pl.play if self.cards[u].d.type == "location"]
        for u in self.chars(p):
            c = self.cards[u]
            for loc in locs:
                if c.at != loc and not c.d.handwritten and self.flag(u, "cant_move"):
                    break
                if c.at != loc and self.cards[loc].d.move_cost is not None and self.move_cost(u, loc) <= ink:
                    acts.append(("move", u, loc))
            if c.exerted:
                continue
            dry = self.is_dry(u)
            if not dry:
                if not c.d.handwritten and self.flag(u, "quest_fresh") and self.can_quest(u):
                    acts.append(("quest", u))
                if not self.has_rush(u):
                    continue
            elif not self.has_reckless(u) and self.can_quest(u):
                acts.append(("quest", u))
            if not c.d.cant_challenge and self.can_challenge(u):
                for t in self.challenge_targets(u):
                    acts.append(("challenge", u, t))
        for u in pl.play:
            c = self.cards[u]
            if c.d.boost is not None and "boost" not in c.used and ink >= c.d.boost and pl.deck:
                acts.append(("boost", u))
        acts += activated_abilities(self, p)
        activated_actions = _G.activated_actions
        acts += activated_actions(self, p)
        # Adventurous: must quest each turn if able. Reckless: can't quest and must challenge each turn
        # if able, so the turn can't end while a Reckless character can still challenge
        if not any(a[0] == "quest" and (self.cards[a[1]].d.adventurous or (self.cards[a[1]].mods and any(
                m[0] == "must_quest" for m in self.cards[a[1]].mods))) for a in acts) and \
                not any(a[0] == "challenge" and self.has_reckless(a[1]) for a in acts):
            acts.append(("end",))
        return acts

    def singer_options(self, p, d):
        """Ways to sing song d: list of tuples of character uids to exert."""
        ready = [u for u in self.chars(p) if not self.cards[u].exerted and self.is_dry(u)]
        if self.aura_ids:
            ready = [u for u in ready if self.cards[u].d.handwritten or not self.flag(u, "cant_sing")]
            if d.sing_together is None:
                ready = [u for u in ready if self.cards[u].d.handwritten or not self.flag(u, "only_sing_together")]
        singer_value = _A.singer_value
        val = lambda u: singer_value(self, u)
        opts = []
        singles = [u for u in ready if val(u) >= d.cost]
        if singles:
            # cheapest-valued singer that qualifies (one option per distinct card def)
            seen = set()
            for u in sorted(singles, key=lambda u: (self.cards[u].d.lore, val(u))):
                if self.cards[u].def_id not in seen:
                    seen.add(self.cards[u].def_id)
                    opts.append((u,))
        if d.sing_together is not None:
            opts += self._sing_together_groups(ready, val, d.sing_together)
        return opts

    SING_GROUPS = 6   # most Sing Together groups offered per song

    def _sing_together_groups(self, ready, val, need):
        """Sing Together (CR: any number of your characters with total cost N or more may exert to sing the
        song): the groups of two or more ready characters that reach N with no member to spare (dropping any one
        falls short), one per set of card defs, least lore exerted first, then least singing value, at most
        SING_GROUPS of them. A lone character that reaches N is already a plain singer option."""
        cards = self.cards
        pool = sorted((u for u in ready if val(u) < need), key=lambda u: (-val(u), cards[u].d.lore, u))
        if sum(val(u) for u in pool) < need:
            return []
        vals = [val(u) for u in pool]
        suffix = [0] * (len(pool) + 1)
        for i in range(len(pool) - 1, -1, -1):
            suffix[i] = suffix[i + 1] + vals[i]
        found = {}
        budget = [4000]   # search nodes: a wide board can't stall legal_actions

        def dfs(i, chosen, total):
            budget[0] -= 1
            if total >= need:
                if len(chosen) >= 2 and total - min(vals[j] for j in chosen) < need:
                    grp = tuple(pool[j] for j in chosen)
                    key = tuple(sorted(cards[u].def_id for u in grp))
                    rank = (sum(cards[u].d.lore for u in grp), total, len(grp))
                    if key not in found or rank < found[key][0]:
                        found[key] = (rank, grp)
                return
            if i == len(pool) or total + suffix[i] < need or budget[0] <= 0:
                return
            chosen.append(i)
            dfs(i + 1, chosen, total + vals[i])
            chosen.pop()
            dfs(i + 1, chosen, total)

        dfs(0, [], 0)
        return [grp for _, grp in sorted(found.values())[:self.SING_GROUPS]]

    def challenge_targets(self, att):
        p = self.cards[att].owner
        o = self.opp(p)
        targets = []
        cards = self.cards
        ready_ok = None      # can_challenge_ready(att) and the evasive check, read once (pure reads of att)
        reach = None
        for t in self.chars(o):
            tc = cards[t]
            if not tc.exerted:
                if ready_ok is None:
                    ready_ok = self.can_challenge_ready(att)
                if not ready_ok and not (
                        not cards[att].d.handwritten and self.has_class(t, "Villain")
                        and self.flag(att, "challenge_ready_villain")):
                    continue
            if self.has_evasive(t):
                if reach is None:
                    reach = self.has_evasive(att) or self.has_alert(att)
                if not reach:
                    continue
            if not self.can_be_challenged(t, att):
                continue
            targets.append(t)
        guards = [t for t in targets if self.has_bodyguard(t)]   # a challenger must pick a Bodyguard if able
        if guards:
            targets = guards
        # locations can always be challenged (Bodyguard only protects characters)
        for t in self.players[o].play:
            if cards[t].d.type == "location":
                if self.has_evasive(t):
                    if reach is None:
                        reach = self.has_evasive(att) or self.has_alert(att)
                    if not reach:
                        continue
                if self.aura_ids and not self.can_be_challenged(t, att):
                    continue
                targets.append(t)
        return targets

    # --------------------------------------------------------------- actions
    def do(self, act):
        A = _A
        p = self.active
        pl = self.players[p]
        kind = act[0]
        if kind == "ink":
            u = act[1]
            self.log(f"inks {self.name(u)}")
            pl.ink_log.append((self.turn, self.c(u).def_id, len(pl.hand)))
            self.move(u, "inkwell")
            pl.revealed_ink.add(u)      # revealed to show the inkwell symbol (CR 4.2.1.1)
            pl.inked = True
        elif kind == "play":
            u = act[1]
            d = self.c(u).d
            if d.type == "character":
                cost_modifier = _A.cost_modifier
                cost = self.char_cost(p, u, d.cost)
                self.pay_ink(p, cost)
                if d.cost + cost_modifier(self, p, u) > 0:   # a free play doesn't use up discounts
                    self._use_discounts(pl, u)
                self.log(f"plays {d.full_name} for {cost}")
                from_discard = self.cards[u].zone == "discard"
                if from_discard:
                    self._remember_me_lock(p, d.name)
                self.enter_play(u)
                if from_discard and self.cards[u].zone == "play":
                    self.c(u).exerted = True     # The Horned King - Merciless Master
                self._paid(p, u, cost)
            else:
                cost = self.other_cost(p, u)
                self.pay_ink(p, cost)
                if pl.type_discounts:
                    pl.type_discounts.pop("song" if d.song else d.type, None)
                    if d.song:
                        pl.type_discounts.pop("action", None)
                self.log(f"plays {d.full_name} for {cost}")
                if d.type == "action":
                    self.resolve_action(u)
                else:
                    self.enter_play(u)
                self._paid(p, u, cost)
        elif kind == "shift":
            u, t = act[1], act[2]
            d = self.c(u).d
            sc = d.shift
            if not d.handwritten and self.aura_ids:
                shift_cost = _G.shift_cost
                sc = shift_cost(self, u, sc)
            cost = self.char_cost(p, u, sc)
            if cost and not self.cards[t].d.handwritten and self.flag(t, "shift_discount"):
                cost -= 1        # Belle - Always Reading: DREAMING OF MORE
            self.pay_ink(p, cost)
            self._use_discounts(pl, u)
            if self.cards[u].zone == "discard":
                self._remember_me_lock(p, d.name)
            t2 = act[3] if len(act) > 3 else None
            self.log(f"shifts {d.full_name} onto {self.name(t)}" + (f" and {self.name(t2)}" if t2 is not None else "")
                     + f" for {cost}")
            if t2 is not None:
                self._merge_under(t, t2)
            self.enter_play(u, shift_onto=t)
            self._paid(p, u, cost)
        elif kind == "sing":
            u, singers = act[1], act[2]
            for s in singers:
                self.c(s).exerted = True
            self.log(f"sings {self.name(u)} with {', '.join(self.name(s) for s in singers)}")
            self.singers = tuple(singers)
            self._track_play(p, u)
            if self.ev_ids:
                emit = _G.emit
                for s in singers:
                    emit(self, "exert", {"prev": [s], "player": p})
            self.resolve_action(u)
            if self.ev_ids:
                for s in singers:
                    emit(self, "sing", {"prev": [s], "song": u, "player": p, "together": len(singers) > 1})
            self.singers = ()
        elif kind == "quest":
            u = act[1]
            c = self.c(u)
            c.exerted = True
            if self.ev_ids:
                emit = _G.emit
                emit(self, "exert", {"prev": [u], "player": p})
                emit(self, "quest", {"prev": [u], "player": p})
            n = self.lore_value(u)
            if self.track is not None:
                q = self.track.setdefault("quest_lore", [{}, {}])[p]
                q[c.def_id] = q.get(c.def_id, 0) + n
            self.gain_lore(p, n)
            self.log(f"quests with {self.name(u)} (+{n}, now {pl.lore})")
            pl.quested_turn += 1
            if self.turn_fx:
                for q, fx in self.turn_fx:
                    if q == p and fx == "quest_draw":
                        self.draw(p)
            self.state_check()
            A.on_quest(self, u)
            A.on_other_quest(self, u)
            on_quest = _G.on_quest
            on_quest(self, u)
            if self.has_support(u):
                A.support(self, u)
        elif kind == "challenge":
            self.challenge(act[1], act[2])
        elif kind == "boost":
            u = act[1]
            c = self.c(u)
            self.pay_ink(p, c.d.boost)
            c.used.add("boost")
            self.put_under(u)
            if self.ev_ids:
                emit = _G.emit
                emit(self, "boost_used", {"prev": [u], "player": p})
            self.log(f"boosts {self.name(u)}")
        elif kind == "ability":
            A.use_ability(self, act)
        elif kind == "gen_ability":
            use_activated = _G.use_activated
            use_activated(self, act)
        elif kind == "move":
            u, loc = act[1], act[2]
            self.pay_ink(p, self.move_cost(u, loc))
            if self.c(u).at != -1:
                self.c(u).used.add(("moved_from", self.c(u).at))   # sanity.back_and_forth
            self.c(u).at = loc
            self.log(f"moves {self.name(u)} to {self.name(loc)}")
            if self.ev_ids:
                emit = _G.emit
                emit(self, "moved", {"prev": [u], "loc": loc, "player": p})
        self.state_check()

    def _unshift(self, u):
        """Temporary Shift: u goes back to hand (damage removed), the card it was shifted onto stays in play."""
        c = self.c(u)
        pl = self.players[c.owner]
        if not c.under:
            return
        base = c.under[-1]
        b = self.c(base)
        idx = pl.play.index(u)
        pl.play.insert(idx, base)
        b.zone = "play"
        b.under = c.under[:-1]
        b.exerted, b.entered_turn, b.at = c.exerted, c.entered_turn, c.at
        b.tmp, b.used, b.mods = {}, set(), []
        c.under = []
        self.move(u, "hand")
        self.log(f"{self.name(u)} returns to hand (Temporary Shift)")

    def _track_play(self, p, u):
        if self.track is not None:
            self.track.setdefault("plays", [[], []])[p].append([self.players[p].turns_taken, self.c(u).def_id])

    def _paid(self, p, u, cost):
        self._track_play(p, u)
        if self.ev_ids:
            emit = _G.emit
            emit(self, "paid", {"prev": [u], "player": p, "cost": cost})

    def _merge_under(self, t, t2):
        """Duo / Combo Shift onto two characters: t2 joins t's stack, so the shifted character goes on top of both.
        It is exerted if either was, drying if either was, and keeps the damage of both."""
        a, b = self.c(t), self.c(t2)
        pl = self.players[b.owner]
        pl.play.remove(t2)
        a.under = a.under + b.under + [t2]
        a.exerted = a.exerted or b.exerted
        a.damage += b.damage
        a.entered_turn = max(a.entered_turn, b.entered_turn)
        b.zone, b.under, b.exerted, b.damage = "under", [], False, 0

    def enter_play(self, u, shift_onto=None):
        A = _A
        p = self.c(u).owner
        pl = self.players[p]
        c = self.c(u)
        if shift_onto is not None:
            base = self.c(shift_onto)
            idx = pl.play.index(shift_onto)
            from_discard = u in pl.discard
            (pl.discard if from_discard else pl.hand).remove(u)
            pl.play.insert(idx, u)
            pl.play.remove(shift_onto)
            c.zone = "play"
            c.tmp, c.used, c.mods = {}, set(), []
            c.exerted, c.damage, c.entered_turn = base.exerted, base.damage, base.entered_turn
            c.at, base.at = base.at, -1    # the shifted character is wherever the card under it was
            c.under = base.under + [shift_onto]
            if c.d.temp_shift:
                c.tmp["temp_shift"] = 1
            if from_discard:
                c.exerted = True     # The Horned King - Merciless Master: they enter play exerted
            base.zone = "under"
            base.under = []
            base.exerted = False
            base.damage = 0
            if self.ev_ids and shift_onto is not None and self.cards[shift_onto].def_id in self.ev_ids:
                fire = _G.fire
                fire(self, shift_onto, "ev:shifted_on", {"prev": [u], "controller": p})
        else:
            self.move(u, "play")
            c.entered_turn = self.turn
            if c.d.bodyguard and self.ask(p, "bodyguard_exert", [True, False], uid=u) is True:
                c.exerted = True
            elif c.d.may_enter_exerted and self.ask(p, "enter_exerted", [True, False], uid=u) is True:
                c.exerted = True
            if not c.d.handwritten:
                abil = _G.abil
                ga = abil(c.def_id)
                if ga is not None and ga.flags:
                    if "enters_exerted" in ga.flags:
                        c.exerted = True
                    elif "may_enter_exerted" in ga.flags and self.ask(p, "enter_exerted", [True, False], uid=u) is True:
                        c.exerted = True
                    if "enter_damage" in ga.flags:
                        c.damage += ga.flags["enter_damage"]
        if c.d.type == "character":
            pl.chars_played += 1
        self._count_play(p, c.d)
        A.on_play(self, u, shifted=shift_onto is not None)
        after_play_any = _G.after_play_any
        after_play_any(self, u)
        self.state_check()

    def _count_play(self, p, d):
        pt = self.players[p].played_types
        t = "song" if d.song else d.type
        pt[t] = pt.get(t, 0) + 1
        if d.song:
            pt["action"] = pt.get("action", 0) + 1
        for cl in d.classifications:
            pt["cls:" + cl] = pt.get("cls:" + cl, 0) + 1
        if d.type == "character" and d.cost >= 5:
            pt["char5"] = pt.get("char5", 0) + 1

    def _remember_me_lock(self, p, name):
        # Remember Me (14-29): "you can't play characters with the same name as characters you played this way this
        # turn". Kept in turn_fx under seat p + 2 so it clears with the turn (same encoding as the Rust engine).
        if (p, "discard_play") in self.turn_fx:
            self.turn_fx = self.turn_fx + ((p + 2, name),)

    def play_for_free(self, p, u):
        """Play card u (from hand or discard) without paying its cost."""
        d = self.c(u).d
        self.log(f"  P{p} plays {d.full_name} for free")
        if d.type == "action":
            self.resolve_action(u)
        else:
            self.enter_play(u)

    def resolve_action(self, u):
        A = _A
        p = self.c(u).owner
        pl = self.players[p]
        for z in (pl.hand, pl.discard, pl.deck):
            if u in z:
                z.remove(u)
                break
        self.c(u).zone = "resolving"
        self._count_play(p, self.c(u).d)
        A.on_play(self, u)
        if self.c(u).zone == "resolving":
            self.move(u, "discard")
        A.after_song(self, u)
        A.on_action_played(self, p)
        after_play_any = _G.after_play_any
        after_play_any(self, u)
        self.state_check()

    def challenge(self, att, dfn):
        A = _A
        generic = _G
        a, t = self.c(att), self.c(dfn)
        a.exerted = True
        if self.ev_ids:
            emit = _G.emit
            emit(self, "exert", {"prev": [att], "player": a.owner})
        a.tmp["challenging"] = True
        self.players[a.owner].challenged_turn += 1
        is_loc = t.d.type == "location"
        self.challenge_ctx = (att, dfn)
        try:
            if a.tmp.get("ch_lore"):        # 'the next time they challenge this turn, gain N lore'
                self.gain_lore(a.owner, a.tmp.pop("ch_lore"))
            if a.tmp.get("ch_draw") and not is_loc:
                self.draw(a.owner, a.tmp["ch_draw"])
            if self.turn_fx and (a.owner, "ch_drop") in self.turn_fx and not is_loc:   # Yama
                self.get_drop(a.owner)
            if a.tmp.get("ch_drain") and not is_loc:     # Hero Work
                o = self.players[1 - a.owner]
                o.lore = max(0, o.lore - 1)
                self.gain_lore(a.owner, 1)
            if self.ev_ids:
                emit = _G.emit
                emit(self, "challenge", {"prev": [att], "target": dfn, "player": a.owner})
                if self.c(att).zone != "play" or self.c(dfn).zone != "play":
                    return
            if not is_loc:
                generic.on_challenge(self, att, dfn)
                if self.c(att).zone != "play" or self.c(dfn).zone != "play":
                    return
            sa = A.challenge_damage(self, att, challenging=True)
            sd = 0 if is_loc else A.challenge_damage(self, dfn)
            da = self.deal_damage(dfn, sa, source=att)
            dd = self.deal_damage(att, sd, source=dfn)
            self.log(f"{self.name(att)} challenges {self.name(dfn)}: deals {da}, takes {dd}")
            a.tmp.pop("challenging", None)
            A.on_challenge(self, att)
            self.state_check()
        finally:
            self.challenge_ctx = None


# imported last: both modules use names from this one. Functions above read them as _A.x / _G.x
# (a function-level `from .generic import x` costs an import lookup on every call).
from . import abilities as _A, generic as _G  # noqa: E402

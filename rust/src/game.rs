//! The rules engine: a port of lorcana/engine.py. Function names and order follow the Python file.
//!
//! The Python engine raises `GameOver` from deep inside an action; here every function that can end the game
//! returns `Res` and the error is propagated with `?`, so the state after a win matches Python's.
//! Hooks into the hand-written abilities are `ab::*` (abilities.rs, Python `_A`) and into the generic ability
//! engine `gn::*` (generic.rs, Python `_G`).

use crate::abilities as ab;
use crate::cards::{card, CardDef, CardType};
use crate::generic::{self as gn, Ctx};
use crate::policy::{AskInfo, Choice, Policy};
use crate::rng::PyRandom;
pub use crate::state::*;

pub const WIN_LORE: i32 = 20;
pub const MAX_TURNS: i32 = 80;

#[derive(Clone, Debug, PartialEq, Eq)]
pub enum Action {
    Ink(Uid),
    Play(Uid),
    /// (card, onto, second card for Duo/Combo Shift)
    Shift(Uid, Uid, Option<Uid>),
    Sing(Uid, Vec<Uid>),
    Quest(Uid),
    Challenge(Uid, Uid),
    Boost(Uid),
    /// Hand-written activated ability: (card, name, extra target)
    Ability(Uid, &'static str, Option<Uid>),
    /// Generic activated ability: (card, index in its parsed activated abilities)
    GenAbility(Uid, usize),
    Move(Uid, Uid),
    End,
}

impl Action {
    /// Same text as parity/py_trace.py's fmt_action.
    pub fn fmt(&self) -> String {
        match self {
            Action::Ink(u) => format!("ink {u}"),
            Action::Play(u) => format!("play {u}"),
            Action::Shift(u, t, None) => format!("shift {u} {t}"),
            Action::Shift(u, t, Some(t2)) => format!("shift {u} {t} {t2}"),
            Action::Sing(u, s) => {
                format!(
                    "sing {u} {}",
                    s.iter()
                        .map(|x| x.to_string())
                        .collect::<Vec<_>>()
                        .join(",")
                )
            }
            Action::Quest(u) => format!("quest {u}"),
            Action::Challenge(a, t) => format!("challenge {a} {t}"),
            Action::Boost(u) => format!("boost {u}"),
            Action::Ability(u, n, None) => format!("ability {u} {n}"),
            Action::Ability(u, n, Some(t)) => format!("ability {u} {n} {t}"),
            Action::GenAbility(u, i) => format!("gen_ability {u} {i}"),
            Action::Move(u, l) => format!("move {u} {l}"),
            Action::End => "end".to_string(),
        }
    }
    pub fn kind(&self) -> &'static str {
        match self {
            Action::Ink(_) => "ink",
            Action::Play(_) => "play",
            Action::Shift(..) => "shift",
            Action::Sing(..) => "sing",
            Action::Quest(_) => "quest",
            Action::Challenge(..) => "challenge",
            Action::Boost(_) => "boost",
            Action::Ability(..) => "ability",
            Action::GenAbility(..) => "gen_ability",
            Action::Move(..) => "move",
            Action::End => "end",
        }
    }
}

/// What a deferred trigger does once a batch of banishes is complete (Python: the lambdas in Game.defer).
#[derive(Clone, Debug)]
pub enum Deferred {
    Banished { uid: Uid, was_at: i16 },
    LeavesPlay { uid: Uid, owner: u8 },
}

/// (uid, cards under it, its strength, exerted character there) of the last banish.
pub type BanishInfo = Option<(Uid, Vec<Uid>, i32, bool)>;

pub struct Game {
    pub rng: PyRandom,
    pub policies: [Option<Box<dyn Policy>>; 2],
    pub cards: Vec<CardInst>,
    pub players: [PlayerState; 2],
    pub turn: i32,
    pub winner: Option<u8>,
    pub ended: bool,
    pub first: u8,
    pub active: u8,
    pub banished_turn: i32,
    pub banished_ids: Vec<u16>,
    pub challenge_ctx: Option<(Uid, Uid)>,
    pub banish_batch: Vec<Uid>,
    pub singers: Vec<Uid>,
    pub left_discard_turn: i32,
    /// (player, effect) for "for the rest of this turn" effects of actions
    pub turn_fx: Vec<(u8, &'static str)>,
    pub banish_info: BanishInfo,
    /// (locked player, until start of this player's turn, what) e.g. "item"
    pub locks: Vec<(u8, u8, &'static str)>,
    pub drop_used: i32,
    pub defer: Option<Vec<(u8, BanishInfo, Deferred)>>,
    /// card def indexes with continuous effects on other cards (Python aura_ids), and with event triggers
    pub aura_ids: Vec<u16>,
    /// every key the statics of `aura_ids` can add to (generic::static_total is 0 for any other key)
    pub aura_keys: Vec<&'static str>,
    /// every "aflag" name of `aura_ids` (generic::aura_flag is false for any other name)
    pub aura_flags: Vec<&'static str>,
    pub ev_ids: Vec<u16>,
    pub reveal_colors: bool,
    /// colours of each player's deck once revealed (lorcana/matchup.py)
    pub public_colors: Option<[u8; 2]>,
    /// triggered abilities waiting to resolve (generic::bagged), None when no bag is open
    pub bag: Option<Vec<crate::generic::BagEntry>>,
    pub bag_seq: i32,
    /// record `cur_call` while effects resolve (a policy here has GreedyPolicy feature "search_targets"); off in
    /// copies, whose policies never search
    pub track_calls: bool,
    /// Python g.cur_call: the generic effect being resolved, so a bot can replay it on a copy with each answer
    pub cur_call: Option<std::rc::Rc<crate::generic::CurCall>>,
}

impl Game {
    /// `Game(decks, policies, seed, first)`. decks are card indexes (cards::deck).
    pub fn new(
        decks: [&[u16]; 2],
        policies: [Box<dyn Policy>; 2],
        seed: u64,
        first: Option<u8>,
    ) -> Game {
        let mut rng = PyRandom::new(seed);
        let mut cards = Vec::new();
        let mut players = [PlayerState::new(0), PlayerState::new(1)];
        for (p, deck) in decks.iter().enumerate() {
            for &idx in deck.iter() {
                let uid = cards.len() as Uid;
                cards.push(CardInst {
                    d: card(idx),
                    owner: p as u8,
                    zone: Zone::Deck,
                    exerted: false,
                    damage: 0,
                    entered_turn: -1,
                    under: Vec::new(),
                    tmp: KMap::default(),
                    used: KSet::default(),
                    mods: Vec::new(),
                    at: NO_LOC,
                });
                players[p].deck.push(uid);
            }
        }
        assert!(cards.len() <= 256, "a game holds at most 256 cards (Uid is a u8)");
        for pl in players.iter_mut() {
            rng.shuffle(&mut pl.deck);
        }
        let [p0, p1] = policies;
        let mut g = Game {
            rng,
            policies: [Some(p0), Some(p1)],
            cards,
            players,
            turn: 0,
            winner: None,
            ended: false,
            first: 0,
            active: 0,
            banished_turn: 0,
            banished_ids: Vec::new(),
            challenge_ctx: None,
            banish_batch: Vec::new(),
            singers: Vec::new(),
            left_discard_turn: 0,
            turn_fx: Vec::new(),
            banish_info: None,
            locks: Vec::new(),
            drop_used: 0,
            defer: None,
            aura_ids: Vec::new(),
            aura_keys: Vec::new(),
            aura_flags: Vec::new(),
            ev_ids: Vec::new(),
            reveal_colors: false,
            public_colors: None,
            bag: None,
            bag_seq: 0,
            track_calls: false,
            cur_call: None,
        };
        g.track_calls = g.policies.iter().any(|x| x.as_ref().is_some_and(|x| x.tracks_calls()));
        g.refresh_auras();
        g.first = match first {
            Some(f) => f,
            None => g.rng.randbelow(2) as u8,
        };
        g.active = g.first;
        g
    }

    /// A copy of the game state with other policies (lookahead / playouts). Python Game.clone.
    pub fn clone_with(&self, policies: [Box<dyn Policy>; 2]) -> Game {
        let [p0, p1] = policies;
        Game {
            rng: self.rng.clone(),
            policies: [Some(p0), Some(p1)],
            cards: crate::state::clone_cards(&self.cards),
            players: self.players.clone(),
            turn: self.turn,
            winner: self.winner,
            ended: self.ended,
            first: self.first,
            active: self.active,
            banished_turn: self.banished_turn,
            banished_ids: self.banished_ids.clone(),
            challenge_ctx: self.challenge_ctx,
            banish_batch: self.banish_batch.clone(),
            singers: self.singers.clone(),
            left_discard_turn: self.left_discard_turn,
            turn_fx: self.turn_fx.clone(),
            banish_info: self.banish_info.clone(),
            locks: self.locks.clone(),
            drop_used: self.drop_used,
            defer: None, // a lookahead copy taken mid-batch resolves its own banishes at once
            aura_ids: self.aura_ids.clone(),
            aura_keys: self.aura_keys.clone(),
            aura_flags: self.aura_flags.clone(),
            ev_ids: self.ev_ids.clone(),
            reveal_colors: self.reveal_colors,
            public_colors: self.public_colors,
            bag: None, // ... and its own triggers (abilities still waiting in this game's bag are not copied)
            bag_seq: self.bag_seq,
            track_calls: false,
            cur_call: None,
        }
    }

    // ------------------------------------------------------------------ utils
    /// Cards whose continuous effects change other cards' numbers, and cards with engine-event triggers.
    pub fn refresh_auras(&mut self) {
        let mut a: Vec<u16> = Vec::new();
        let mut e: Vec<u16> = Vec::new();
        for c in self.cards.iter() {
            let i = c.d.idx;
            if gn::has_aura(i) && !a.contains(&i) {
                a.push(i);
            }
            if gn::has_ev(i) && !e.contains(&i) {
                e.push(i);
            }
        }
        let mut keys: Vec<&'static str> = Vec::new();
        for &i in a.iter() {
            for k in gn::static_keys(i) {
                if !keys.contains(&k.as_str()) {
                    keys.push(k.as_str());
                }
            }
        }
        let mut flags: Vec<&'static str> = Vec::new();
        for &i in a.iter() {
            for &f in gn::aflag_names(i) {
                if !flags.contains(&f) {
                    flags.push(f);
                }
            }
        }
        self.aura_ids = a;
        self.aura_keys = keys;
        self.aura_flags = flags;
        self.ev_ids = e;
    }

    #[inline]
    pub fn has_auras(&self) -> bool {
        !self.aura_ids.is_empty()
    }
    #[inline]
    pub fn has_evs(&self) -> bool {
        !self.ev_ids.is_empty()
    }

    #[inline]
    pub fn c(&self, u: Uid) -> &CardInst {
        &self.cards[u as usize]
    }
    #[inline]
    pub fn cm(&mut self, u: Uid) -> &mut CardInst {
        &mut self.cards[u as usize]
    }
    #[inline]
    pub fn d(&self, u: Uid) -> &'static CardDef {
        self.cards[u as usize].d
    }
    #[inline]
    pub fn opp(p: u8) -> u8 {
        1 - p
    }
    #[inline]
    pub fn pl(&self, p: u8) -> &PlayerState {
        &self.players[p as usize]
    }
    #[inline]
    pub fn plm(&mut self, p: u8) -> &mut PlayerState {
        &mut self.players[p as usize]
    }

    /// Ask player p's policy to make a choice. Returns an index into options, or None.
    pub fn ask(
        &mut self,
        p: u8,
        kind: &'static str,
        options: &[Choice],
        info: &AskInfo,
    ) -> Option<usize> {
        if options.is_empty() && info.allow_none == Some(false) {
            return None;
        }
        if let Some(dflt) = info.default {
            if !self.policies[p as usize].as_ref().expect("policy is busy (re-entrant ask)").typed_decisions() {
                // a choice a hand-written card used to make by a fixed rule (roadmap step 2): bots that don't read
                // typed decisions keep that rule's answer, so rollouts and random policies play as before
                return dflt.and_then(|d| options.iter().position(|&o| o == d));
            }
        }
        let mut pol = self.policies[p as usize]
            .take()
            .expect("policy is busy (re-entrant ask)");
        let r = pol.choose(self, p, kind, options, info);
        self.policies[p as usize] = Some(pol);
        r
    }

    /// Policy::typed_decisions of player p's policy.
    pub fn typed_decisions(&self, p: u8) -> bool {
        self.policies[p as usize].as_ref().is_some_and(|pol| pol.typed_decisions())
    }

    /// Policy::has_prefer of player p's policy.
    pub fn has_prefer(&self, p: u8) -> bool {
        self.policies[p as usize].as_ref().is_some_and(|pol| pol.has_prefer())
    }

    /// Policy::has_decide of player p's policy.
    pub fn has_decide(&self, p: u8) -> bool {
        self.policies[p as usize].as_ref().is_some_and(|pol| pol.has_decide())
    }

    /// ask() over card uids with `may`.
    pub fn ask_card(&mut self, p: u8, kind: &'static str, opts: &[Uid], may: bool) -> Option<Uid> {
        self.ask_card_i(
            p,
            kind,
            opts,
            &AskInfo {
                may,
                ..Default::default()
            },
        )
    }

    pub fn ask_card_i(
        &mut self,
        p: u8,
        kind: &'static str,
        opts: &[Uid],
        info: &AskInfo,
    ) -> Option<Uid> {
        let ch: Vec<Choice> = opts.iter().map(|&u| Choice::Card(u)).collect();
        self.ask(p, kind, &ch, info).map(|i| opts[i])
    }

    /// ask(p, kind, [True, False], **info): Some(true/false), or None if the policy declined.
    pub fn ask_yes_no(&mut self, p: u8, kind: &'static str, info: &AskInfo) -> Option<bool> {
        self.ask(p, kind, &[Choice::Bool(true), Choice::Bool(false)], info)
            .map(|i| i == 0)
    }

    /// Policy::last_ask of player p's policy.
    pub fn last_ask(&self, p: u8) -> Option<usize> {
        self.policies[p as usize].as_ref().and_then(|pol| pol.last_ask())
    }

    /// Policy::options_shrunk of player p's policy.
    pub fn options_shrunk(&mut self, p: u8, asks: &[usize], len: usize) {
        if let Some(pol) = self.policies[p as usize].as_mut() {
            pol.options_shrunk(asks, len);
        }
    }

    /// A yes/no the sim answers with a fixed rule (default); a policy may answer it instead.
    pub fn decide(&mut self, p: u8, kind: &'static str, default: bool, uid: Option<Uid>) -> bool {
        let mut pol = self.policies[p as usize].take().expect("policy is busy");
        let r = pol.decide(self, p, kind, default, uid);
        self.policies[p as usize] = Some(pol);
        r
    }

    /// A pick among `options` the sim makes by a fixed rule (default); a policy may answer it instead. An answer
    /// that is not one of the options is ignored.
    pub fn prefer(&mut self, p: u8, kind: &'static str, options: &[Uid], default: Uid) -> Uid {
        let mut pol = self.policies[p as usize].take().expect("policy is busy");
        let r = pol.prefer(self, p, kind, options, default);
        self.policies[p as usize] = Some(pol);
        if options.contains(&r) {
            r
        } else {
            default
        }
    }

    /// p's characters in play, in play order (inline up to 16: no allocation)
    pub fn chars(&self, p: u8) -> crate::state::Uids {
        self.pl(p)
            .play
            .iter()
            .copied()
            .filter(|&u| self.c(u).d.is_char())
            .collect()
    }

    pub fn all_chars(&self) -> Vec<Uid> {
        let mut v = self.chars(0).into_vec();
        v.extend(self.chars(1));
        v
    }

    /// In play since before this turn (quest, sing, exert abilities).
    #[inline]
    pub fn is_dry(&self, u: Uid) -> bool {
        self.c(u).entered_turn < self.turn
    }

    pub fn can_challenge_now(&self, u: Uid) -> bool {
        self.c(u).entered_turn < self.turn || ab::has_rush(self, u)
    }

    /// Python Game.flag = generic.flag
    #[inline]
    pub fn flag(&self, u: Uid, name: &str) -> bool {
        gn::flag(self, u, name)
    }

    // ------------------------------------------------------------- zone moves
    pub fn move_to(&mut self, u: Uid, zone: Zone) -> Res {
        let owner = self.c(u).owner;
        let old = self.c(u).zone;
        {
            let pl = &mut self.players[owner as usize];
            if zone == Zone::Hand
                && matches!(
                    old,
                    Zone::Play | Zone::Discard | Zone::Inkwell | Zone::Under
                )
            {
                pl.known_hand.add(u);
            } else if zone != Zone::Hand {
                pl.known_hand.remove(u);
            }
            if old == Zone::Inkwell && zone != Zone::Inkwell {
                pl.revealed_ink.remove(u);
            }
            if old == Zone::Deck {
                pl.forget_place(u);
            }
            // a card moved to the deck lands on the bottom; callers that shuffle empty the list, and
            // `on_top` moves it
            if zone == Zone::Deck && old != Zone::Deck {
                pl.bottomed(u, matches!(old, Zone::Play | Zone::Discard));
            }
            for z in [
                Zone::Deck,
                Zone::Hand,
                Zone::Play,
                Zone::Inkwell,
                Zone::Discard,
            ] {
                remove_val(pl.zone_mut(z).unwrap(), u);
            }
            if let Some(list) = pl.zone_mut(zone) {
                list.push(u);
            }
            if zone == Zone::Discard {
                pl.discarded_turn += 1;
                if old == Zone::Hand {
                    pl.hand_discarded_turn += 1;
                }
            }
        }
        {
            let c = self.cm(u);
            c.zone = zone;
            if zone != Zone::Play {
                c.exerted = false;
                c.damage = 0;
                if c.at != NO_LOC {
                    c.at = NO_LOC;
                }
            }
        }
        if zone != Zone::Play && self.c(u).d.is(CardType::Location) {
            let play = self.pl(owner).play.clone();
            for x in play {
                if self.c(x).at == u as i16 {
                    self.cm(x).at = NO_LOC;
                }
            }
        }
        {
            let c = self.cm(u);
            c.tmp = KMap::default();
            c.used = KSet::default();
            c.mods = Vec::new();
        }
        if old == Zone::Discard && zone != Zone::Discard {
            self.left_discard_turn += 1;
        }
        let handwritten = self.c(u).d.handwritten;
        if zone == Zone::Discard && matches!(old, Zone::Hand | Zone::Deck) && !handwritten {
            let trig = if old == Zone::Hand {
                "self_discarded"
            } else {
                "self_milled"
            };
            if gn::has_trigger(self.c(u).d.idx, trig) {
                gn::fire(
                    self,
                    u,
                    trig,
                    Ctx {
                        controller: Some(owner),
                        ..Default::default()
                    },
                )?;
            }
        }
        if zone == Zone::Inkwell && self.has_auras() && gn::aura_flag(self, u, "ink_exerted", None)
        {
            self.cm(u).exerted = true;
        }
        if self.has_evs() && old != zone {
            if zone == Zone::Inkwell {
                gn::emit(self, "ink", Ctx::ev(vec![u], owner))?;
            } else if zone == Zone::Discard && matches!(old, Zone::Hand | Zone::Deck) {
                gn::emit(
                    self,
                    if old == Zone::Hand { "discard" } else { "mill" },
                    Ctx::ev(vec![u], owner),
                )?;
            }
            if old == Zone::Discard {
                gn::emit(self, "leave_discard", Ctx::ev(vec![u], owner))?;
            }
        }
        if old == Zone::Play
            && zone != Zone::Play
            && !handwritten
            && gn::has_trigger(self.c(u).d.idx, "leaves_play")
        {
            // "when this character leaves play": banished, returned to hand, put into a deck or an inkwell
            let info = self.banish_info.clone();
            if let Some(defer) = self.defer.as_mut() {
                defer.push((owner, info, Deferred::LeavesPlay { uid: u, owner }));
            } else {
                gn::fire(
                    self,
                    u,
                    "leaves_play",
                    Ctx {
                        controller: Some(owner),
                        ..Default::default()
                    },
                )?;
            }
        }
        Ok(())
    }

    pub fn draw(&mut self, p: u8, n: usize) -> Res {
        for _ in 0..n {
            if self.pl(p).deck.is_empty() {
                return Ok(());
            }
            let u = self.plm(p).deck.remove(0);
            self.move_to(u, Zone::Hand)?;
            if self.has_evs() {
                gn::emit(self, "draw", Ctx::ev(vec![u], p))?;
            }
        }
        Ok(())
    }

    /// Card u, just moved to its owner's deck from a public zone, was put on top (not on the bottom).
    pub fn on_top(&mut self, u: Uid) {
        let owner = self.c(u).owner;
        let pl = self.plm(owner);
        pl.forget_place(u);
        remove_val(&mut pl.deck, u);
        pl.deck.insert(0, u);
        pl.known_top.insert(0, u);
    }

    pub fn put_bottom(&mut self, p: u8, uids: &[Uid]) {
        for &u in uids {
            let pl = self.plm(p);
            let seen = pl.known_bottom.contains(&u);
            pl.forget_place(u);
            remove_val(&mut pl.deck, u);
            pl.deck.push(u);
            pl.bottomed(u, seen);
            self.cm(u).zone = Zone::Deck;
        }
    }

    /// Put the top card of u's owner's deck facedown under u (Boost).
    pub fn put_under(&mut self, u: Uid) -> Res {
        let owner = self.c(u).owner;
        if self.pl(owner).deck.is_empty() {
            return Ok(());
        }
        let top = self.pl(owner).deck[0];
        self.plm(owner).forget_place(top);
        self.plm(owner).deck.remove(0);
        self.cm(top).zone = Zone::Under;
        self.cm(u).under.push(top);
        gn::on_boost(self, u)
    }

    pub fn ink_top_of_deck(&mut self, p: u8, exerted: bool) -> Res {
        if !self.pl(p).deck.is_empty() {
            let u = self.plm(p).deck.remove(0);
            self.move_to(u, Zone::Inkwell)?;
            self.cm(u).exerted = exerted;
        }
        Ok(())
    }

    pub fn ready_ink(&self, p: u8) -> Vec<Uid> {
        self.pl(p)
            .inkwell
            .iter()
            .copied()
            .filter(|&u| !self.c(u).exerted)
            .collect()
    }

    pub fn ink_available(&self, p: u8) -> i32 {
        self.pl(p)
            .inkwell
            .iter()
            .filter(|&&u| !self.c(u).exerted)
            .count() as i32
            + self.pl(p).ink_drops
    }

    pub fn pay_ink(&mut self, p: u8, n: i32) -> Res {
        let avail = self.ready_ink(p);
        assert!(
            avail.len() as i32 + self.pl(p).ink_drops >= n,
            "not enough ink"
        );
        for &u in avail.iter().take(n.max(0) as usize) {
            self.cm(u).exerted = true;
        }
        let used = (n - avail.len() as i32).max(0);
        self.drop_used = used;
        if used > 0 {
            self.plm(p).ink_drops -= used;
            if self.has_evs() {
                gn::emit(
                    self,
                    "drop_removed",
                    Ctx {
                        player: Some(p),
                        amount: Some(used),
                        ..Default::default()
                    },
                )?;
            }
        }
        Ok(())
    }

    /// p gets n ink drops (Baymax - Amped Up: a card from the top of the deck into the inkwell instead).
    pub fn get_drop(&mut self, p: u8, n: i32) -> Res {
        for _ in 0..n {
            if self.has_auras()
                && !self.pl(p).deck.is_empty()
                && self.pl(p).play.iter().any(|&u| self.c(u).d.id == "14-158")
            {
                self.ink_top_of_deck(p, true)?;
            } else {
                self.plm(p).ink_drops += 1;
            }
        }
        if !self.turn_fx.contains(&(p, "got_drop")) {
            self.turn_fx.push((p, "got_drop"));
        }
        Ok(())
    }

    /// Banish several cards in one event: triggered abilities wait until every card of the event is gone.
    pub fn banish_together(&mut self, uids: &[Uid]) -> Res {
        let before = std::mem::replace(&mut self.banish_batch, uids.to_vec());
        let before_defer = self.defer.replace(Vec::new());
        let r = (|| -> Res {
            for &u in uids {
                if self.c(u).zone == Zone::Play {
                    self.banish(u)?;
                }
            }
            let queued =
                std::mem::replace(&mut self.defer, before_defer.clone()).unwrap_or_default();
            // CR 1.8.2 / 7.4.3 (simplified): the active player's cards' abilities resolve first
            let a = self.active;
            let mut q: Vec<_> = queued.into_iter().collect();
            q.sort_by_key(|x| x.0 != a); // stable, like Python's sorted
            for (_, info, fx) in q {
                self.banish_info = info;
                self.run_deferred(fx)?;
            }
            Ok(())
        })();
        self.banish_batch = before;
        self.defer = before_defer;
        r
    }

    fn run_deferred(&mut self, fx: Deferred) -> Res {
        match fx {
            Deferred::Banished { uid, was_at } => self.banished_triggers(uid, was_at),
            Deferred::LeavesPlay { uid, owner } => gn::fire(
                self,
                uid,
                "leaves_play",
                Ctx {
                    controller: Some(owner),
                    ..Default::default()
                },
            ),
        }
    }

    pub fn banish(&mut self, u: Uid) -> Res {
        if self.c(u).zone != Zone::Play {
            return Ok(());
        }
        let d = self.c(u).d;
        let owner = self.c(u).owner;
        if !d.handwritten && self.flag(u, "banish_to_ink") {
            // 'put them into your inkwell instead'
            let under = self.c(u).under.clone();
            for x in under {
                self.move_to(x, Zone::Inkwell)?;
                self.cm(x).exerted = true;
            }
            self.cm(u).under.clear();
            self.move_to(u, Zone::Inkwell)?;
            self.cm(u).exerted = true;
            return Ok(());
        }
        if !d.handwritten || self.has_evs() {
            let exerted_here = d.is(CardType::Location)
                && self
                    .pl(owner)
                    .play
                    .iter()
                    .any(|&x| self.c(x).at == u as i16 && self.c(x).exerted);
            self.banish_info = Some((
                u,
                self.c(u).under.clone(),
                ab::strength(self, u, false),
                exerted_here,
            ));
        }
        let under = self.c(u).under.clone();
        for x in under {
            self.move_to(x, Zone::Discard)?;
        }
        self.cm(u).under.clear();
        let was_at = self.c(u).at;
        self.move_to(u, Zone::Discard)?;
        if d.is_char() {
            self.banished_turn += 1;
            self.banished_ids.push(d.idx);
        }
        if let Some(defer) = self.defer.as_mut() {
            let info = self.banish_info.clone();
            defer.push((owner, info, Deferred::Banished { uid: u, was_at }));
            Ok(())
        } else {
            self.banished_triggers(u, was_at)
        }
    }

    /// Abilities that trigger on uid being banished (it is in the discard now).
    fn banished_triggers(&mut self, u: Uid, was_at: i16) -> Res {
        let d = self.c(u).d;
        let ctx = self.challenge_ctx;
        let in_ch = ctx.map_or(false, |(a, b)| a == u || b == u);
        let by = ctx.and_then(|(a, b)| {
            if !in_ch {
                None
            } else if u == a {
                Some(b)
            } else {
                Some(a)
            }
        });
        if !d.handwritten {
            gn::on_banished(self, u, in_ch, by)?;
        } else if in_ch {
            gn::on_banished(self, u, true, by)?;
        } else if d.is_char() {
            gn::your_banished(self, u)?;
        }
        if self.has_evs() {
            let owner = self.c(u).owner;
            if in_ch && d.is_char() {
                self.turn_fx.push((owner, "ch_banished"));
            }
            gn::emit(
                self,
                "banished",
                Ctx {
                    prev: vec![u],
                    in_challenge: in_ch,
                    at: Some(was_at),
                    by,
                    ..Default::default()
                },
            )?;
        }
        Ok(())
    }

    /// Deal damage after Resist. Returns damage actually dealt.
    pub fn deal_damage(
        &mut self,
        u: Uid,
        amount: i32,
        source: Option<Uid>,
        ignore_resist: bool,
    ) -> Res<i32> {
        if self.c(u).zone != Zone::Play || amount <= 0 {
            return Ok(0);
        }
        let mut amount = amount;
        if !ignore_resist {
            amount = (amount - ab::resist(self, u)).max(0);
        }
        if amount > 0 && ab::prevent_damage(self, u) {
            amount = 0;
        }
        self.cm(u).damage += amount;
        let owner = self.c(u).owner;
        if amount != 0 && self.has_auras() && !self.turn_fx.contains(&(owner, "damaged")) {
            self.turn_fx.push((owner, "damaged"));
        }
        if amount != 0 && self.has_evs() {
            gn::emit(
                self,
                "damage",
                Ctx {
                    prev: vec![u],
                    source,
                    amount: Some(amount),
                    ..Default::default()
                },
            )?;
        }
        Ok(amount)
    }

    /// Put or move damage counters (not "dealt": Resist and "dealt damage" shields don't apply).
    pub fn put_damage(&mut self, u: Uid, n: i32) {
        if self.c(u).zone == Zone::Play && n > 0 {
            if ab::prevent_take(self, u) {
                return;
            }
            self.cm(u).damage += n;
        }
    }

    pub fn heal(&mut self, u: Uid, n: i32) -> Res {
        let had = self.c(u).damage;
        let now = (had - n).max(0);
        self.cm(u).damage = now;
        let owner = self.c(u).owner;
        // Python: `self.aura_ids is not None` (always true)
        if had > now && !self.turn_fx.contains(&(owner, "healed")) {
            self.turn_fx.push((owner, "healed"));
        }
        if had > now && self.has_evs() {
            gn::emit(
                self,
                "heal",
                Ctx {
                    prev: vec![u],
                    amount: Some(had - now),
                    player: Some(owner),
                    ..Default::default()
                },
            )?;
        }
        Ok(())
    }

    pub fn gain_lore(&mut self, p: u8, n: i32) {
        if n > 0 {
            self.plm(p).lore += n;
        }
    }

    // ----------------------------------------------------------- state checks
    pub fn state_check(&mut self) -> Res {
        loop {
            for p in [self.active, Self::opp(self.active)] {
                if self.pl(p).lore >= WIN_LORE && !self.ended {
                    return self.end_game(Some(p));
                }
            }
            // willpower only differs from the printed value through auras that touch "wp" (static_total)
            let aura = self.has_auras() && self.aura_keys.contains(&"wp");
            let mut doomed = Vec::new();
            for p in 0..2u8 {
                for &u in self.pl(p).play.iter() {
                    let c = self.c(u);
                    if c.damage == 0
                        && !aura
                        && c.mods.is_empty()
                        && c.tmp.is_empty()
                        && c.d.willpower > 0
                    {
                        continue; // fast path: willpower can only be its printed value or more here
                    }
                    if matches!(c.d.ctype, CardType::Character | CardType::Location)
                        && c.damage >= ab::willpower(self, u)
                    {
                        doomed.push(u);
                    }
                }
            }
            if doomed.is_empty() {
                return Ok(());
            }
            // CR 1.8.4: everything one check finds is banished at once
            self.banish_together(&doomed)?;
        }
    }

    pub fn end_game(&mut self, winner: Option<u8>) -> Res {
        self.winner = winner;
        self.ended = true;
        Err(GameOver)
    }

    // ------------------------------------------------------------------ setup
    pub fn setup(&mut self) -> Res {
        for p in [self.first, Self::opp(self.first)] {
            self.draw(p, 7)?;
        }
        if self.reveal_colors {
            self.public_colors = Some(crate::bot::matchup::reveal(self));
        }
        for p in [self.first, Self::opp(self.first)] {
            let hand = self.pl(p).hand.clone();
            let mut pol = self.policies[p as usize].take().unwrap();
            let back = pol.mulligan(self, p, &hand);
            self.policies[p as usize] = Some(pol);
            if !back.is_empty() {
                for &u in back.iter() {
                    remove_val(&mut self.plm(p).hand, u);
                    self.cm(u).zone = Zone::Deck;
                    self.plm(p).deck.push(u);
                }
                self.draw(p, back.len())?;
                let mut deck = std::mem::take(&mut self.plm(p).deck);
                self.rng.shuffle(&mut deck);
                self.plm(p).deck = deck;
            }
            self.plm(p).mulligan_n = back.len() as i32;
        }
        Ok(())
    }

    // ------------------------------------------------------------- turn flow
    /// Plays the game to the end. Returns the winner (None: draw).
    pub fn play_game(&mut self) -> Option<u8> {
        let _ = self.run();
        self.winner
    }

    fn run(&mut self) -> Res {
        self.setup()?;
        while !self.ended {
            self.take_turn()?;
        }
        Ok(())
    }

    pub fn begin_turn(&mut self) -> Res {
        let p = self.active;
        self.turn += 1;
        {
            let pl = self.plm(p);
            pl.turns_taken += 1;
            pl.discounts.clear();
            pl.class_discounts.clear();
            pl.chars_played = 0;
            pl.inked = false;
            pl.played_types = KMap::default();
            pl.type_discounts = KMap::default();
            pl.quested_turn = 0;
            pl.challenged_turn = 0;
        }
        self.banished_turn = 0;
        self.banished_ids.clear();
        self.left_discard_turn = 0;
        self.turn_fx.clear();
        if !self.locks.is_empty() {
            self.locks.retain(|x| x.1 != p);
        }
        for q in self.players.iter_mut() {
            q.discarded_turn = 0;
            q.hand_discarded_turn = 0;
        }
        let readies: Vec<Uid> = self
            .pl(p)
            .play
            .iter()
            .chain(self.pl(p).inkwell.iter())
            .copied()
            .collect();
        for u in readies {
            if self.c(u).zone == Zone::Play && !ab::can_ready(self, u) {
                continue;
            }
            self.cm(u).exerted = false;
        }
        for q in 0..2 {
            for i in 0..self.players[q].play.len() {
                let u = self.players[q].play[i];
                let c = self.cm(u);
                c.tmp = KMap::default();
                c.used = KSet::default();
                if !c.mods.is_empty() {
                    c.mods.retain(|m| m.until != p as i8);
                }
            }
        }
        for q in self.players.iter_mut() {
            if q.no_actions_until == p as i8 {
                q.no_actions_until = -1;
            }
            if q.no_challenges_until == p as i8 {
                q.no_challenges_until = -1;
            }
        }
        ab::start_of_turn(self, p);
        // locations: gain their lore at the start of your turn
        let play = self.pl(p).play.clone();
        for u in play {
            if self.c(u).d.is(CardType::Location) {
                let n = ab::lore_value(self, u);
                self.gain_lore(p, n);
            }
        }
        gn::start_of_turn(self, p)?;
        self.state_check()?;
        if !(p == self.first && self.pl(p).turns_taken == 1) {
            self.draw(p, 1)?;
        }
        self.state_check()
    }

    pub fn end_turn(&mut self) -> Res {
        let p = self.active;
        {
            let unspent = self.ink_available(p);
            let pl = self.plm(p);
            if !pl.inked && pl.turns_taken <= 6 {
                pl.missed_ink += 1;
            }
            pl.unspent_last = unspent;
            pl.skipped_ink_last = !pl.inked && !pl.hand.is_empty();
            let st = (
                pl.quested_turn,
                pl.challenged_turn,
                pl.chars_played,
                pl.unspent_last,
            );
            pl.turn_stats.push(st);
        }
        ab::end_of_turn(self, p)?;
        self.state_check()?;
        gn::end_of_turn(self, p)?;
        ab::goliath_end(self, p, Self::opp(p))?;
        self.state_check()?;
        let play = self.pl(p).play.clone();
        for u in play {
            if self.c(u).d.temp_shift && self.c(u).tmp.get("temp_shift") != 0 {
                self.unshift(u)?;
            }
        }
        // "this turn" effects end before the end-of-turn game state check
        for q in 0..2 {
            for i in 0..self.players[q].play.len() {
                let u = self.players[q].play[i];
                self.cm(u).tmp = KMap::default();
            }
        }
        self.state_check()?;
        if self.pl(p).deck.is_empty() {
            return self.end_game(Some(Self::opp(p)));
        }
        if self.turn >= MAX_TURNS {
            return self.end_game(None);
        }
        self.active = Self::opp(p);
        Ok(())
    }

    pub fn take_turn(&mut self) -> Res {
        self.begin_turn()?;
        let p = self.active;
        loop {
            let actions = self.legal_actions();
            let mut pol = self.policies[p as usize].take().unwrap();
            let i = pol.choose_action(self, p, &actions);
            self.policies[p as usize] = Some(pol);
            if actions[i] == Action::End {
                break;
            }
            self.do_action(&actions[i])?;
        }
        self.end_turn()
    }

    // ---------------------------------------------------------- legal moves
    pub fn char_cost(&self, p: u8, u: Uid, base: i32) -> i32 {
        let pl = self.pl(p);
        let mut n = base - pl.discounts.iter().sum::<i32>() + ab::cost_modifier(self, p, u);
        if !pl.class_discounts.is_empty() {
            n -= pl
                .class_discounts
                .iter()
                .filter(|(_, cls)| self.discount_fits(u, cls))
                .map(|x| x.0)
                .sum::<i32>();
        }
        n.max(0)
    }

    fn discount_fits(&self, u: Uid, classes: &[&'static str]) -> bool {
        let d = self.c(u).d;
        classes.iter().any(|c| d.has_class(c))
    }

    /// A character was paid for: 'the next character' discounts are used up, and so are the class ones it fit.
    fn use_discounts(&mut self, p: u8, u: Uid) {
        self.plm(p).discounts.clear();
        if !self.pl(p).class_discounts.is_empty() {
            let cd = std::mem::take(&mut self.plm(p).class_discounts);
            let keep = cd
                .into_iter()
                .filter(|x| !self.discount_fits(u, &x.1))
                .collect();
            self.plm(p).class_discounts = keep;
        }
    }

    /// Cost of an action, item or location (type discounts and the card's own cost reductions).
    pub fn other_cost(&self, p: u8, u: Uid) -> i32 {
        let d = self.c(u).d;
        let mut n = d.cost + ab::cost_modifier(self, p, u);
        let td = &self.pl(p).type_discounts;
        if !td.is_empty() {
            n -= td.get(if d.song { "song" } else { d.type_str() })
                + if d.song { td.get("action") } else { 0 };
        }
        n.max(0)
    }

    pub fn move_cost(&self, u: Uid, loc: Uid) -> i32 {
        let mut n = self.c(loc).d.move_cost.unwrap_or(0);
        if self.has_auras() {
            n += gn::move_mod(self, u, loc);
        }
        n.max(0)
    }

    /// The Quest actions of `legal_actions`, in the same order, without building the rest (lethal checks quest
    /// out whole turns inside search rollouts). Keep in step with the quest lines of `legal_actions`.
    pub fn quest_actions(&self) -> Vec<Action> {
        let p = self.active;
        let mut acts = Vec::new();
        for u in self.chars(p) {
            let c = self.c(u);
            if c.exerted {
                continue;
            }
            if !self.is_dry(u) {
                if !c.d.handwritten && self.flag(u, "quest_fresh") && ab::can_quest(self, u) {
                    acts.push(Action::Quest(u));
                }
            } else if !ab::has_reckless(self, u) && ab::can_quest(self, u) {
                acts.push(Action::Quest(u));
            }
        }
        acts
    }

    pub fn legal_actions(&self) -> Vec<Action> {
        let p = self.active;
        let pl = self.pl(p);
        let ink = self.ink_available(p);
        let no_actions = pl.no_actions_until != -1;
        let mut acts = Vec::with_capacity(24);
        let aura = self.has_auras();
        if !pl.inked {
            let mut seen: Vec<u16> = Vec::new();
            let all_ink = aura
                && pl
                    .play
                    .iter()
                    .any(|&x| !self.c(x).d.handwritten && self.flag(x, "all_inkable"));
            for &u in pl.hand.iter() {
                let d = self.c(u).d;
                if (d.inkable || all_ink) && !seen.contains(&d.idx) {
                    seen.push(d.idx);
                    acts.push(Action::Ink(u));
                }
            }
            if aura
                && !pl.discard.is_empty()
                && pl
                    .play
                    .iter()
                    .any(|&x| !self.c(x).d.handwritten && self.flag(x, "ink_from_discard"))
            {
                for &u in pl.discard.iter() {
                    let d = self.c(u).d;
                    if d.inkable && !seen.contains(&d.idx) {
                        seen.push(d.idx);
                        acts.push(Action::Ink(u));
                    }
                }
            }
        }
        let mut seen: Vec<u16> = Vec::new();
        let mut hand: Vec<Uid> = pl.hand.clone();
        if !pl.discard.is_empty()
            && (self.turn_fx.contains(&(p, "discard_play"))
                || aura
                    && pl
                        .play
                        .iter()
                        .any(|&x| !self.c(x).d.handwritten && self.flag(x, "play_from_discard")))
        {
            hand.extend(
                pl.discard
                    .iter()
                    .copied()
                    .filter(|&x| self.c(x).d.is_char()),
            );
        }
        let chars_p = self.chars(p);
        for &u in hand.iter() {
            let d = self.c(u).d;
            if seen.contains(&d.idx) {
                continue;
            }
            seen.push(d.idx);
            if aura && !d.handwritten && !gn::play_ok(self, p, u) {
                continue;
            }
            if d.is_char() {
                if !ab::can_play_char(self, p, u) {
                    continue;
                }
                if self.char_cost(p, u, d.cost) <= ink {
                    acts.push(Action::Play(u));
                }
                let mut sc = d.shift;
                if !d.handwritten && aura {
                    sc = gn::shift_cost(self, u, sc);
                }
                if let Some(sc) = sc {
                    if self.char_cost(p, u, sc) <= ink + 1 {
                        let names = &d.shift_names;
                        let base_cost = self.char_cost(p, u, sc);
                        if (d.duo_shift || d.combo_shift) && names.len() == 2 && base_cost <= ink {
                            // two characters, one with each name (Duo Shift must, Combo Shift may)
                            let has =
                                |t: Uid, n: &str| self.c(t).d.name_parts.iter().any(|x| *x == n);
                            for &t in chars_p.iter() {
                                if has(t, names[0]) {
                                    for &t2 in chars_p.iter() {
                                        if t2 != t && has(t2, names[1]) {
                                            acts.push(Action::Shift(u, t, Some(t2)));
                                        }
                                    }
                                }
                            }
                        }
                        if d.duo_shift {
                            continue;
                        }
                        for &t in chars_p.iter() {
                            let td = self.c(t).d;
                            if base_cost > ink
                                && (td.handwritten
                                    || !self.flag(t, "shift_discount")
                                    || base_cost - 1 > ink)
                            {
                                continue;
                            }
                            let ok = d.shift_any
                                || d.shift_class.map_or(false, |sc| td.has_class(sc))
                                || names.iter().any(|n| *n == td.name)
                                || names.iter().any(|n| td.name_parts.iter().any(|x| x == n))
                                || (!td.handwritten
                                    && (gn::shift_onto_any(td.idx)
                                        || gn::also_named(td.idx)
                                            .map_or(false, |a| names.iter().any(|n| *n == a))));
                            if ok {
                                acts.push(Action::Shift(u, t, None));
                            }
                        }
                    }
                }
            } else {
                if d.is(CardType::Action) && no_actions {
                    continue;
                }
                if !self.locks.is_empty()
                    && self.locks.iter().any(|x| x.0 == p && x.2 == d.type_str())
                {
                    continue;
                }
                if self.other_cost(p, u) <= ink {
                    acts.push(Action::Play(u));
                }
                if d.song {
                    for singers in self.singer_options(p, d) {
                        acts.push(Action::Sing(u, singers));
                    }
                }
            }
        }
        let locs: Vec<Uid> = pl
            .play
            .iter()
            .copied()
            .filter(|&u| self.c(u).d.is(CardType::Location))
            .collect();
        for &u in chars_p.iter() {
            let c = self.c(u);
            for &loc in locs.iter() {
                if c.at != loc as i16 && !c.d.handwritten && self.flag(u, "cant_move") {
                    break;
                }
                if c.at != loc as i16
                    && self.c(loc).d.move_cost.is_some()
                    && self.move_cost(u, loc) <= ink
                {
                    acts.push(Action::Move(u, loc));
                }
            }
            if c.exerted {
                continue;
            }
            let dry = self.is_dry(u);
            if !dry {
                if !c.d.handwritten && self.flag(u, "quest_fresh") && ab::can_quest(self, u) {
                    acts.push(Action::Quest(u));
                }
                if !ab::has_rush(self, u) {
                    continue;
                }
            } else if !ab::has_reckless(self, u) && ab::can_quest(self, u) {
                acts.push(Action::Quest(u));
            }
            if !c.d.cant_challenge && ab::can_challenge(self, u) {
                for t in self.challenge_targets(u) {
                    acts.push(Action::Challenge(u, t));
                }
            }
        }
        for &u in pl.play.iter() {
            let c = self.c(u);
            if let Some(b) = c.d.boost {
                if !c.used.has("boost") && ink >= b && !pl.deck.is_empty() {
                    acts.push(Action::Boost(u));
                }
            }
        }
        ab::activated_abilities(self, p, &mut acts);
        gn::activated_actions(self, p, &mut acts);
        // Adventurous: must quest each turn if able. Reckless: must challenge each turn if able
        let must_quest = acts.iter().any(|a| {
            matches!(a, Action::Quest(u) if self.c(*u).d.adventurous || self.c(*u).has_mod("must_quest"))
        });
        let must_challenge = acts
            .iter()
            .any(|a| matches!(a, Action::Challenge(u, _) if ab::has_reckless(self, *u)));
        if !must_quest && !must_challenge {
            acts.push(Action::End);
        }
        acts
    }

    /// Ways to sing song d: lists of character uids to exert.
    pub fn singer_options(&self, p: u8, d: &CardDef) -> Vec<Vec<Uid>> {
        let mut ready: Vec<Uid> = self
            .chars(p)
            .into_iter()
            .filter(|&u| !self.c(u).exerted && self.is_dry(u))
            .collect();
        if self.has_auras() {
            ready.retain(|&u| self.c(u).d.handwritten || !self.flag(u, "cant_sing"));
            if d.sing_together.is_none() {
                ready.retain(|&u| self.c(u).d.handwritten || !self.flag(u, "only_sing_together"));
            }
        }
        let val = |u: Uid| ab::singer_value(self, u);
        let mut opts = Vec::new();
        let mut singles: Vec<(i32, i32, Uid)> = ready
            .iter()
            .map(|&u| (self.c(u).d.lore, val(u), u))
            .filter(|x| x.1 >= d.cost)
            .collect();
        if !singles.is_empty() {
            singles.sort_by_key(|x| (x.0, x.1));
            let mut seen: Vec<u16> = Vec::new();
            for (_, _, u) in singles {
                let idx = self.c(u).d.idx;
                if !seen.contains(&idx) {
                    seen.push(idx);
                    opts.push(vec![u]);
                }
            }
        }
        if let Some(need) = d.sing_together {
            opts.extend(self.sing_together_groups(&ready, need));
        }
        opts
    }

    pub const SING_GROUPS: usize = 6;

    /// Sing Together: groups of two or more ready characters reaching N with no member to spare (see Python).
    fn sing_together_groups(&self, ready: &[Uid], need: i32) -> Vec<Vec<Uid>> {
        let val = |u: Uid| ab::singer_value(self, u);
        let mut pool: Vec<Uid> = ready.iter().copied().filter(|&u| val(u) < need).collect();
        pool.sort_by_key(|&u| (-val(u), self.c(u).d.lore, u));
        let vals: Vec<i32> = pool.iter().map(|&u| val(u)).collect();
        if vals.iter().sum::<i32>() < need {
            return vec![];
        }
        let mut suffix = vec![0; pool.len() + 1];
        for i in (0..pool.len()).rev() {
            suffix[i] = suffix[i + 1] + vals[i];
        }
        // key: sorted def ids of the group -> (rank, group); insertion order kept like a Python dict
        let mut found: Vec<(Vec<&'static str>, (i32, i32, usize), Vec<Uid>)> = Vec::new();
        let mut budget: i32 = 4000;
        struct S<'a> {
            g: &'a Game,
            pool: &'a [Uid],
            vals: &'a [i32],
            suffix: &'a [i32],
            need: i32,
        }
        fn dfs(
            s: &S,
            i: usize,
            chosen: &mut Vec<usize>,
            total: i32,
            budget: &mut i32,
            found: &mut Vec<(Vec<&'static str>, (i32, i32, usize), Vec<Uid>)>,
        ) {
            *budget -= 1;
            if total >= s.need {
                if chosen.len() >= 2
                    && total - chosen.iter().map(|&j| s.vals[j]).min().unwrap() < s.need
                {
                    let grp: Vec<Uid> = chosen.iter().map(|&j| s.pool[j]).collect();
                    let mut key: Vec<&'static str> = grp.iter().map(|&u| s.g.c(u).d.id).collect();
                    key.sort();
                    let rank = (
                        grp.iter().map(|&u| s.g.c(u).d.lore).sum::<i32>(),
                        total,
                        grp.len(),
                    );
                    match found.iter_mut().find(|f| f.0 == key) {
                        Some(f) => {
                            if rank < f.1 {
                                f.1 = rank;
                                f.2 = grp;
                            }
                        }
                        None => found.push((key, rank, grp)),
                    }
                }
                return;
            }
            if i == s.pool.len() || total + s.suffix[i] < s.need || *budget <= 0 {
                return;
            }
            chosen.push(i);
            dfs(s, i + 1, chosen, total + s.vals[i], budget, found);
            chosen.pop();
            dfs(s, i + 1, chosen, total, budget, found);
        }
        let s = S {
            g: self,
            pool: &pool,
            vals: &vals,
            suffix: &suffix,
            need,
        };
        dfs(&s, 0, &mut Vec::new(), 0, &mut budget, &mut found);
        // Python: sorted(found.values()) sorts (rank, grp) tuples
        let mut vals: Vec<((i32, i32, usize), Vec<Uid>)> =
            found.into_iter().map(|f| (f.1, f.2)).collect();
        vals.sort();
        vals.into_iter()
            .take(Self::SING_GROUPS)
            .map(|x| x.1)
            .collect()
    }

    pub fn challenge_targets(&self, att: Uid) -> Vec<Uid> {
        let p = self.c(att).owner;
        let o = Self::opp(p);
        let mut targets = Vec::new();
        let mut ready_ok: Option<bool> = None;
        let mut reach: Option<bool> = None;
        for t in self.chars(o) {
            let tc = self.c(t);
            if !tc.exerted {
                let ok = *ready_ok.get_or_insert_with(|| ab::can_challenge_ready(self, att));
                if !ok
                    && !(!self.c(att).d.handwritten
                        && ab::has_class(self, t, "Villain")
                        && self.flag(att, "challenge_ready_villain"))
                {
                    continue;
                }
            }
            if ab::has_evasive(self, t) {
                let r = *reach
                    .get_or_insert_with(|| ab::has_evasive(self, att) || ab::has_alert(self, att));
                if !r {
                    continue;
                }
            }
            if !ab::can_be_challenged(self, t, Some(att)) {
                continue;
            }
            targets.push(t);
        }
        if targets.iter().any(|&t| ab::has_bodyguard(self, t)) {
            targets.retain(|&t| ab::has_bodyguard(self, t));
        }
        // locations can always be challenged (Bodyguard only protects characters)
        for &t in self.pl(o).play.iter() {
            if self.c(t).d.is(CardType::Location) {
                if ab::has_evasive(self, t) {
                    let r = *reach.get_or_insert_with(|| {
                        ab::has_evasive(self, att) || ab::has_alert(self, att)
                    });
                    if !r {
                        continue;
                    }
                }
                if self.has_auras() && !ab::can_be_challenged(self, t, Some(att)) {
                    continue;
                }
                targets.push(t);
            }
        }
        targets
    }

    // --------------------------------------------------------------- actions
    pub fn do_action(&mut self, act: &Action) -> Res {
        let p = self.active;
        match act {
            Action::Ink(u) => {
                let u = *u;
                let (turn, idx, hl) = (self.turn, self.c(u).d.idx, self.pl(p).hand.len());
                self.plm(p).ink_log.push((turn, idx, hl));
                self.move_to(u, Zone::Inkwell)?;
                self.plm(p).revealed_ink.add(u);
                self.plm(p).inked = true;
            }
            Action::Play(u) => {
                let u = *u;
                let d = self.c(u).d;
                if d.is_char() {
                    let cost = self.char_cost(p, u, d.cost);
                    self.pay_ink(p, cost)?;
                    if d.cost + ab::cost_modifier(self, p, u) > 0 {
                        self.use_discounts(p, u); // a free play doesn't use up discounts
                    }
                    let from_discard = self.c(u).zone == Zone::Discard;
                    if from_discard {
                        self.remember_me_lock(p, d.name);
                    }
                    self.enter_play(u, None)?;
                    if from_discard && self.c(u).zone == Zone::Play {
                        self.cm(u).exerted = true; // The Horned King - Merciless Master
                    }
                    self.paid(p, u, cost)?;
                } else {
                    let cost = self.other_cost(p, u);
                    self.pay_ink(p, cost)?;
                    if !self.pl(p).type_discounts.is_empty() {
                        let td = &mut self.plm(p).type_discounts;
                        td.pop(if d.song { "song" } else { d.type_str() });
                        if d.song {
                            td.pop("action");
                        }
                    }
                    if d.is(CardType::Action) {
                        self.resolve_action(u)?;
                    } else {
                        self.enter_play(u, None)?;
                    }
                    self.paid(p, u, cost)?;
                }
            }
            Action::Shift(u, t, t2) => {
                let (u, t) = (*u, *t);
                let d = self.c(u).d;
                let mut sc = d.shift;
                if !d.handwritten && self.has_auras() {
                    sc = gn::shift_cost(self, u, sc);
                }
                let mut cost = self.char_cost(p, u, sc.expect("shift cost"));
                if cost != 0 && !self.c(t).d.handwritten && self.flag(t, "shift_discount") {
                    cost -= 1; // Belle - Always Reading: DREAMING OF MORE
                }
                self.pay_ink(p, cost)?;
                self.use_discounts(p, u);
                if self.c(u).zone == Zone::Discard {
                    self.remember_me_lock(p, d.name);
                }
                if let Some(t2) = *t2 {
                    self.merge_under(t, t2);
                }
                self.enter_play(u, Some(t))?;
                self.paid(p, u, cost)?;
            }
            Action::Sing(u, singers) => {
                for &s in singers.iter() {
                    self.cm(s).exerted = true;
                }
                self.singers = singers.clone();
                if self.has_evs() {
                    for &s in singers.iter() {
                        gn::emit(self, "exert", Ctx::ev(vec![s], p))?;
                    }
                }
                self.resolve_action(*u)?;
                if self.has_evs() {
                    for &s in singers.iter() {
                        gn::emit(
                            self,
                            "sing",
                            Ctx {
                                prev: vec![s],
                                song: Some(*u),
                                player: Some(p),
                                together: singers.len() > 1,
                                ..Default::default()
                            },
                        )?;
                    }
                }
                self.singers.clear();
            }
            Action::Quest(u) => {
                let u = *u;
                self.cm(u).exerted = true;
                if self.has_evs() {
                    gn::emit(self, "exert", Ctx::ev(vec![u], p))?;
                    gn::emit(self, "quest", Ctx::ev(vec![u], p))?;
                }
                let n = ab::lore_value(self, u);
                self.gain_lore(p, n);
                self.plm(p).quested_turn += 1;
                if !self.turn_fx.is_empty() {
                    let k = self
                        .turn_fx
                        .iter()
                        .filter(|x| **x == (p, "quest_draw"))
                        .count();
                    for _ in 0..k {
                        self.draw(p, 1)?;
                    }
                }
                self.state_check()?;
                ab::on_quest(self, u)?;
                ab::on_other_quest(self, u)?;
                gn::on_quest(self, u)?;
                if ab::has_support(self, u) {
                    ab::support(self, u)?;
                }
            }
            Action::Challenge(a, t) => self.challenge(*a, *t)?,
            Action::Boost(u) => {
                let u = *u;
                let b = self.c(u).d.boost.unwrap();
                self.pay_ink(p, b)?;
                self.cm(u).used.add("boost");
                self.put_under(u)?;
                if self.has_evs() {
                    gn::emit(self, "boost_used", Ctx::ev(vec![u], p))?;
                }
            }
            Action::Ability(..) => ab::use_ability(self, act)?,
            Action::GenAbility(u, i) => gn::use_activated(self, *u, *i)?,
            Action::Move(u, loc) => {
                let (u, loc) = (*u, *loc);
                let cost = self.move_cost(u, loc);
                self.pay_ink(p, cost)?;
                let at = self.c(u).at;
                if at != NO_LOC {
                    self.cm(u).used.add_pair("moved_from", at as i32);
                }
                self.cm(u).at = loc as i16;
                if self.has_evs() {
                    gn::emit(
                        self,
                        "moved",
                        Ctx {
                            prev: vec![u],
                            loc: Some(loc),
                            player: Some(p),
                            ..Default::default()
                        },
                    )?;
                }
            }
            Action::End => {}
        }
        self.state_check()
    }

    /// Temporary Shift: u goes back to hand, the card it was shifted onto stays in play.
    fn unshift(&mut self, u: Uid) -> Res {
        let owner = self.c(u).owner;
        if self.c(u).under.is_empty() {
            return Ok(());
        }
        let base = *self.c(u).under.last().unwrap();
        let idx = self.pl(owner).play.iter().position(|&x| x == u).unwrap();
        self.plm(owner).play.insert(idx, base);
        let (rest, ex, et, at) = {
            let c = self.c(u);
            (
                c.under[..c.under.len() - 1].to_vec(),
                c.exerted,
                c.entered_turn,
                c.at,
            )
        };
        {
            let b = self.cm(base);
            b.zone = Zone::Play;
            b.under = rest;
            b.exerted = ex;
            b.entered_turn = et;
            b.at = at;
            b.tmp = KMap::default();
            b.used = KSet::default();
            b.mods = Vec::new();
        }
        self.cm(u).under.clear();
        self.move_to(u, Zone::Hand)
    }

    fn paid(&mut self, p: u8, u: Uid, cost: i32) -> Res {
        if self.has_evs() {
            gn::emit(
                self,
                "paid",
                Ctx {
                    prev: vec![u],
                    player: Some(p),
                    cost: Some(cost),
                    ..Default::default()
                },
            )?;
        }
        Ok(())
    }

    /// Duo / Combo Shift onto two characters: t2 joins t's stack.
    fn merge_under(&mut self, t: Uid, t2: Uid) {
        let owner = self.c(t2).owner;
        remove_val(&mut self.plm(owner).play, t2);
        let (bu, bex, bdmg, bet) = {
            let b = self.c(t2);
            (b.under.clone(), b.exerted, b.damage, b.entered_turn)
        };
        {
            let a = self.cm(t);
            a.under.extend(bu);
            a.under.push(t2);
            a.exerted = a.exerted || bex;
            a.damage += bdmg;
            a.entered_turn = a.entered_turn.max(bet);
        }
        let b = self.cm(t2);
        b.zone = Zone::Under;
        b.under.clear();
        b.exerted = false;
        b.damage = 0;
    }

    /// Remember Me (14-29): a character played from the discard under its turn effect locks its name for the rest
    /// of the turn ("you can't play characters with the same name as characters you played this way this turn").
    /// The lock is kept in turn_fx under seat p + 2 so it clears with the turn and can't match a (seat, effect) key.
    fn remember_me_lock(&mut self, p: u8, name: &'static str) {
        if self.turn_fx.contains(&(p, "discard_play")) {
            self.turn_fx.push((p + 2, name));
        }
    }

    pub fn enter_play(&mut self, u: Uid, shift_onto: Option<Uid>) -> Res {
        let p = self.c(u).owner;
        if let Some(base) = shift_onto {
            let from_discard;
            {
                let pl = self.plm(p);
                let idx = pl.play.iter().position(|&x| x == base).unwrap();
                from_discard = pl.discard.contains(&u);
                remove_val(
                    if from_discard {
                        &mut pl.discard
                    } else {
                        &mut pl.hand
                    },
                    u,
                );
                pl.play.insert(idx, u);
                remove_val(&mut pl.play, base);
            }
            let b = self.c(base);
            let (ex, dmg, et, bat) = (b.exerted, b.damage, b.entered_turn, b.at);
            let mut under = b.under.clone();
            under.push(base);
            {
                let c = self.cm(u);
                c.zone = Zone::Play;
                c.tmp = KMap::default();
                c.used = KSet::default();
                c.mods = Vec::new();
                c.exerted = ex;
                c.damage = dmg;
                c.entered_turn = et;
                c.at = bat;
                c.under = under;
                if c.d.temp_shift {
                    c.tmp.set("temp_shift", 1);
                }
                if from_discard {
                    c.exerted = true; // The Horned King - Merciless Master
                }
            }
            {
                let b = self.cm(base);
                b.at = NO_LOC;
                b.zone = Zone::Under;
                b.under.clear();
                b.exerted = false;
                b.damage = 0;
            }
            if self.has_evs() && self.ev_ids.contains(&self.c(base).d.idx) {
                gn::fire(
                    self,
                    base,
                    "ev:shifted_on",
                    Ctx {
                        prev: vec![u],
                        controller: Some(p),
                        ..Default::default()
                    },
                )?;
            }
        } else {
            self.move_to(u, Zone::Play)?;
            self.cm(u).entered_turn = self.turn;
            let d = self.c(u).d;
            let info = AskInfo {
                uid: Some(u),
                ..Default::default()
            };
            if d.bodyguard && self.ask_yes_no(p, "bodyguard_exert", &info) == Some(true) {
                self.cm(u).exerted = true;
            } else if d.may_enter_exerted
                && self.ask_yes_no(p, "enter_exerted", &info) == Some(true)
            {
                self.cm(u).exerted = true;
            }
            if !d.handwritten {
                if let Some(fl) = gn::flags(d.idx) {
                    if fl.has("enters_exerted") {
                        self.cm(u).exerted = true;
                    } else if fl.has("may_enter_exerted")
                        && self.ask_yes_no(p, "enter_exerted", &info) == Some(true)
                    {
                        self.cm(u).exerted = true;
                    }
                    if let Some(n) = fl.int("enter_damage") {
                        self.cm(u).damage += n;
                    }
                }
            }
        }
        let d = self.c(u).d;
        if d.is_char() {
            self.plm(p).chars_played += 1;
        }
        self.count_play(p, d);
        ab::on_play(self, u, shift_onto.is_some())?;
        gn::after_play_any(self, u)?;
        self.state_check()
    }

    pub fn count_play(&mut self, p: u8, d: &'static CardDef) {
        let pt = &mut self.plm(p).played_types;
        pt.add(if d.song { "song" } else { d.type_str() }, 1);
        if d.song {
            pt.add("action", 1);
        }
        for cl in d.class_list.iter() {
            pt.add(crate::state::intern(&format!("cls:{cl}")), 1);
        }
        if d.is_char() && d.cost >= 5 {
            pt.add("char5", 1);
        }
    }

    /// Play card u (from hand or discard) without paying its cost.
    pub fn play_for_free(&mut self, _p: u8, u: Uid) -> Res {
        if self.c(u).d.is(CardType::Action) {
            self.resolve_action(u)
        } else {
            self.enter_play(u, None)
        }
    }

    pub fn resolve_action(&mut self, u: Uid) -> Res {
        let p = self.c(u).owner;
        {
            let pl = self.plm(p);
            pl.forget_place(u);
            if !remove_val(&mut pl.hand, u) && !remove_val(&mut pl.discard, u) {
                remove_val(&mut pl.deck, u);
            }
        }
        self.cm(u).zone = Zone::Resolving;
        let d = self.c(u).d;
        self.count_play(p, d);
        ab::on_play(self, u, false)?;
        if self.c(u).zone == Zone::Resolving {
            self.move_to(u, Zone::Discard)?;
        }
        ab::after_song(self, u)?;
        ab::on_action_played(self, p);
        gn::after_play_any(self, u)?;
        self.state_check()
    }

    pub fn challenge(&mut self, att: Uid, dfn: Uid) -> Res {
        let owner = self.c(att).owner;
        self.cm(att).exerted = true;
        if self.has_evs() {
            gn::emit(self, "exert", Ctx::ev(vec![att], owner))?;
        }
        self.cm(att).tmp.set("challenging", 1);
        self.plm(owner).challenged_turn += 1;
        let is_loc = self.c(dfn).d.is(CardType::Location);
        self.challenge_ctx = Some((att, dfn));
        let r = (|| -> Res {
            if self.c(att).tmp.get("ch_lore") != 0 {
                let n = self.cm(att).tmp.pop("ch_lore").unwrap();
                self.gain_lore(owner, n);
            }
            if self.c(att).tmp.get("ch_draw") != 0 && !is_loc {
                let n = self.c(att).tmp.get("ch_draw");
                self.draw(owner, n.max(0) as usize)?;
            }
            if !self.turn_fx.is_empty() && self.turn_fx.contains(&(owner, "ch_drop")) && !is_loc {
                self.get_drop(owner, 1)?; // Yama
            }
            if self.c(att).tmp.get("ch_drain") != 0 && !is_loc {
                let o = Self::opp(owner);
                let l = self.pl(o).lore;
                self.plm(o).lore = (l - 1).max(0);
                self.gain_lore(owner, 1);
            }
            if self.has_evs() {
                gn::emit(
                    self,
                    "challenge",
                    Ctx {
                        prev: vec![att],
                        target: Some(dfn),
                        player: Some(owner),
                        ..Default::default()
                    },
                )?;
                if self.c(att).zone != Zone::Play || self.c(dfn).zone != Zone::Play {
                    return Ok(());
                }
            }
            if !is_loc {
                gn::on_challenge(self, att, dfn)?;
                if self.c(att).zone != Zone::Play || self.c(dfn).zone != Zone::Play {
                    return Ok(());
                }
            }
            let sa = ab::challenge_damage(self, att, true);
            let sd = if is_loc {
                0
            } else {
                ab::challenge_damage(self, dfn, false)
            };
            self.deal_damage(dfn, sa, Some(att), false)?;
            self.deal_damage(att, sd, Some(dfn), false)?;
            self.cm(att).tmp.pop("challenging");
            ab::on_challenge(self, att)?;
            self.state_check()
        })();
        self.challenge_ctx = None;
        r
    }
}

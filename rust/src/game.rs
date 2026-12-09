//! The rules engine: a port of lorcana/engine.py. Function names and order follow the Python file.
//!
//! Scope of this port: hand-written cards only (no generic/parsed abilities, no auras or engine events),
//! so every `_G.*` hook of the Python engine is a no-op here. Locations, items, boost, Duo/Combo Shift and
//! Temporary Shift are not in the ported card pool yet and are left out (marked `NOT PORTED`).
//!
//! The Python engine raises `GameOver` from deep inside an action; here every function that can end the
//! game returns `Res` and the error is propagated with `?`, so the state after a win matches Python's.

use crate::abilities as ab;
use crate::cards::{card, CardDef, CardType};
use crate::policy::{Choice, Policy};
use crate::rng::PyRandom;

pub type Uid = u8;
pub const WIN_LORE: i32 = 20;
pub const MAX_TURNS: i32 = 80;

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub struct GameOver;
pub type Res<T = ()> = Result<T, GameOver>;

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Zone {
    Deck,
    Hand,
    Play,
    Inkwell,
    Discard,
    Under,
    Resolving,
}

/// "This turn" modifiers (Python: CardInst.tmp, a dict). Only the keys the ported cards use.
#[derive(Clone, Default, Debug, PartialEq)]
pub struct Tmp {
    pub strength: i32,
    pub challenger: i32,
    pub challenge_ready: bool,
    pub medallion_draw: i32,
    pub shield: bool,
    pub challenging: bool,
}

impl Tmp {
    #[inline]
    pub fn is_empty(&self) -> bool {
        *self == Tmp::default()
    }
}

/// Once-per-turn flags (Python: CardInst.used, a set of strings).
pub mod used {
    pub const SMOOTH: u32 = 1 << 0; // Grandmother Willow
    pub const EXTRA_LAYERS: u32 = 1 << 1; // Lilo - Bundled Up
    pub const BOOST: u32 = 1 << 2;
}

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum ModStat {
    Strength,
}

/// A modifier that lasts until the start of a player's turn: (stat, amount, expires_at_start_of_player).
#[derive(Clone, Copy, Debug)]
pub struct Mod {
    pub stat: ModStat,
    pub amount: i32,
    pub until: u8,
}

#[derive(Clone)]
pub struct CardInst {
    pub d: &'static CardDef,
    pub owner: u8,
    pub zone: Zone,
    pub exerted: bool,
    pub damage: i32,
    pub entered_turn: i32,
    pub under: Vec<Uid>,
    pub tmp: Tmp,
    pub used: u32,
    pub mods: Vec<Mod>,
}

/// A set of uids (games hold at most 128 cards).
#[derive(Clone, Copy, Default, Debug, PartialEq, Eq)]
pub struct UidSet(pub u128);
impl UidSet {
    #[inline]
    pub fn add(&mut self, u: Uid) {
        self.0 |= 1u128 << u;
    }
    #[inline]
    pub fn remove(&mut self, u: Uid) {
        self.0 &= !(1u128 << u);
    }
    #[inline]
    pub fn contains(&self, u: Uid) -> bool {
        self.0 & (1u128 << u) != 0
    }
}

/// Counters of what a player played this turn (Python: PlayerState.played_types).
#[derive(Clone, Default)]
pub struct PlayedTypes {
    pub by_type: [i32; 5], // character, action, item, location, song
    pub by_class: [i32; 32],
    pub char5: i32,
}

#[derive(Clone, Default)]
pub struct PlayerState {
    pub lore: i32,
    pub deck: Vec<Uid>,
    pub hand: Vec<Uid>,
    pub play: Vec<Uid>,
    pub inkwell: Vec<Uid>,
    pub discard: Vec<Uid>,
    pub discounts: Vec<i32>,
    pub chars_played: i32,
    pub inked: bool,
    pub turns_taken: i32,
    pub missed_ink: i32,
    pub ink_drops: i32,
    pub no_actions_until: i8,
    pub discarded_turn: i32,
    pub hand_discarded_turn: i32,
    pub known_hand: UidSet,
    pub unspent_last: i32,
    pub revealed_ink: UidSet,
    pub ink_log: Vec<(i32, u16, usize)>,
    pub skipped_ink_last: bool,
    pub mulligan_n: i32,
    pub turn_stats: Vec<(i32, i32, i32, i32)>,
    pub played_types: PlayedTypes,
    pub quested_turn: i32,
    pub challenged_turn: i32,
}

impl PlayerState {
    fn new() -> Self {
        PlayerState {
            no_actions_until: -1,
            mulligan_n: -1,
            ..Default::default()
        }
    }
    fn zone_mut(&mut self, z: Zone) -> Option<&mut Vec<Uid>> {
        match z {
            Zone::Deck => Some(&mut self.deck),
            Zone::Hand => Some(&mut self.hand),
            Zone::Play => Some(&mut self.play),
            Zone::Inkwell => Some(&mut self.inkwell),
            Zone::Discard => Some(&mut self.discard),
            _ => None,
        }
    }
}

#[inline]
pub(crate) fn remove_val(v: &mut Vec<Uid>, u: Uid) -> bool {
    if let Some(i) = v.iter().position(|&x| x == u) {
        v.remove(i);
        true
    } else {
        false
    }
}

/// Hand-written activated abilities (Python: ("ability", uid, name, ...)).
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum AbilityId {
    LooseChange, // Hamm - Piggy Bank / Pluto - Friendly Pooch
}

impl AbilityId {
    pub fn py_name(self) -> &'static str {
        match self {
            AbilityId::LooseChange => "loose_change",
        }
    }
}

#[derive(Clone, Debug, PartialEq, Eq)]
pub enum Action {
    Ink(Uid),
    Play(Uid),
    Shift(Uid, Uid),
    Sing(Uid, Vec<Uid>),
    Quest(Uid),
    Challenge(Uid, Uid),
    Ability(Uid, AbilityId),
    End,
}

impl Action {
    /// Same text as parity/py_trace.py's fmt_action.
    pub fn fmt(&self) -> String {
        match self {
            Action::Ink(u) => format!("ink {u}"),
            Action::Play(u) => format!("play {u}"),
            Action::Shift(u, t) => format!("shift {u} {t}"),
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
            Action::Ability(u, a) => format!("ability {u} {}", a.py_name()),
            Action::End => "end".to_string(),
        }
    }
}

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
    pub singers: Vec<Uid>,
    pub left_discard_turn: i32,
    pub drop_used: i32,
}

impl Game {
    /// `Game(decks, policies, seed, first)`. decks are card indexes (cards_gen::DECKS).
    pub fn new(
        decks: [&[u16]; 2],
        policies: [Box<dyn Policy>; 2],
        seed: u64,
        first: Option<u8>,
    ) -> Game {
        let mut rng = PyRandom::new(seed);
        let mut cards = Vec::new();
        let mut players = [PlayerState::new(), PlayerState::new()];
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
                    tmp: Tmp::default(),
                    used: 0,
                    mods: Vec::new(),
                });
                players[p].deck.push(uid);
            }
        }
        assert!(cards.len() <= 128, "UidSet holds at most 128 cards");
        for pl in players.iter_mut() {
            rng.shuffle(&mut pl.deck);
        }
        let first = match first {
            Some(f) => f,
            None => rng.randbelow(2) as u8,
        };
        let [p0, p1] = policies;
        Game {
            rng,
            policies: [Some(p0), Some(p1)],
            cards,
            players,
            turn: 0,
            winner: None,
            ended: false,
            first,
            active: first,
            banished_turn: 0,
            banished_ids: Vec::new(),
            challenge_ctx: None,
            singers: Vec::new(),
            left_discard_turn: 0,
            drop_used: 0,
        }
    }

    /// A copy of the game state with other policies (lookahead / playouts).
    pub fn clone_with(&self, policies: [Box<dyn Policy>; 2]) -> Game {
        let [p0, p1] = policies;
        Game {
            rng: self.rng.clone(),
            policies: [Some(p0), Some(p1)],
            cards: self.cards.clone(),
            players: self.players.clone(),
            turn: self.turn,
            winner: self.winner,
            ended: self.ended,
            first: self.first,
            active: self.active,
            banished_turn: self.banished_turn,
            banished_ids: self.banished_ids.clone(),
            challenge_ctx: self.challenge_ctx,
            singers: self.singers.clone(),
            left_discard_turn: self.left_discard_turn,
            drop_used: self.drop_used,
        }
    }

    // ------------------------------------------------------------------ utils
    #[inline]
    pub fn c(&self, u: Uid) -> &CardInst {
        &self.cards[u as usize]
    }
    #[inline]
    pub fn cm(&mut self, u: Uid) -> &mut CardInst {
        &mut self.cards[u as usize]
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

    /// Ask player p's policy to choose among options. `may`: None is allowed (Python info may= / allow_none=).
    pub fn ask(
        &mut self,
        p: u8,
        kind: &'static str,
        options: &[Choice],
        may: bool,
    ) -> Option<usize> {
        let mut pol = self.policies[p as usize]
            .take()
            .expect("policy is busy (re-entrant ask)");
        let r = pol.choose(self, p, kind, options, may);
        self.policies[p as usize] = Some(pol);
        r
    }

    /// ask() over card uids.
    pub fn ask_card(&mut self, p: u8, kind: &'static str, opts: &[Uid], may: bool) -> Option<Uid> {
        let ch: Vec<Choice> = opts.iter().map(|&u| Choice::Card(u)).collect();
        self.ask(p, kind, &ch, may).map(|i| opts[i])
    }

    /// ask(p, kind, [True, False]): Some(true/false), or None if the policy declined.
    pub fn ask_yes_no(&mut self, p: u8, kind: &'static str) -> Option<bool> {
        self.ask(p, kind, &[Choice::Bool(true), Choice::Bool(false)], false)
            .map(|i| i == 0)
    }

    pub fn chars(&self, p: u8) -> Vec<Uid> {
        self.pl(p)
            .play
            .iter()
            .copied()
            .filter(|&u| self.c(u).d.is_char())
            .collect()
    }

    pub fn all_chars(&self) -> Vec<Uid> {
        let mut v = self.chars(0);
        v.extend(self.chars(1));
        v
    }

    #[inline]
    pub fn is_dry(&self, u: Uid) -> bool {
        self.c(u).entered_turn < self.turn
    }

    pub fn can_challenge_now(&self, u: Uid) -> bool {
        self.c(u).entered_turn < self.turn || ab::has_rush(self, u)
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
            for z in [
                Zone::Deck,
                Zone::Hand,
                Zone::Play,
                Zone::Inkwell,
                Zone::Discard,
            ] {
                if remove_val(pl.zone_mut(z).unwrap(), u) {
                    break;
                }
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
        let c = self.cm(u);
        c.zone = zone;
        if zone != Zone::Play {
            c.exerted = false;
            c.damage = 0;
            // NOT PORTED: locations (characters at a location leave it)
        }
        c.tmp = Tmp::default();
        c.used = 0;
        c.mods.clear();
        if old == Zone::Discard && zone != Zone::Discard {
            self.left_discard_turn += 1;
        }
        // hand-written cards have no "self_discarded"/"leaves_play" triggers and no engine events
        Ok(())
    }

    pub fn draw(&mut self, p: u8, n: usize) -> Res {
        for _ in 0..n {
            if self.pl(p).deck.is_empty() {
                return Ok(());
            }
            let u = self.plm(p).deck.remove(0);
            self.move_to(u, Zone::Hand)?;
        }
        Ok(())
    }

    pub fn put_bottom(&mut self, p: u8, uids: &[Uid]) {
        for &u in uids {
            let pl = self.plm(p);
            remove_val(&mut pl.deck, u);
            pl.deck.push(u);
            self.cm(u).zone = Zone::Deck;
        }
    }

    pub fn ink_top_of_deck(&mut self, p: u8, exerted: bool) -> Res {
        if !self.pl(p).deck.is_empty() {
            let u = self.plm(p).deck.remove(0);
            self.move_to(u, Zone::Inkwell)?;
            self.cm(u).exerted = exerted;
        }
        Ok(())
    }

    pub fn ready_ink_count(&self, p: u8) -> i32 {
        self.pl(p)
            .inkwell
            .iter()
            .filter(|&&u| !self.c(u).exerted)
            .count() as i32
    }

    pub fn ink_available(&self, p: u8) -> i32 {
        self.ready_ink_count(p) + self.pl(p).ink_drops
    }

    pub fn pay_ink(&mut self, p: u8, n: i32) {
        let avail: Vec<Uid> = self
            .pl(p)
            .inkwell
            .iter()
            .copied()
            .filter(|&u| !self.c(u).exerted)
            .collect();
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
        }
    }

    pub fn banish_together(&mut self, uids: &[Uid]) -> Res {
        // Hand-written cards have no "when banished" triggers, so the deferred-trigger batching of the
        // Python engine (CR 1.8.2) has nothing to defer here.
        for &u in uids {
            if self.c(u).zone == Zone::Play {
                self.banish(u)?;
            }
        }
        Ok(())
    }

    pub fn banish(&mut self, u: Uid) -> Res {
        if self.c(u).zone != Zone::Play {
            return Ok(());
        }
        let under = std::mem::take(&mut self.cm(u).under);
        for x in under {
            self.move_to(x, Zone::Discard)?;
        }
        self.move_to(u, Zone::Discard)?;
        if self.c(u).d.is_char() {
            self.banished_turn += 1;
            let idx = self.c(u).d.idx;
            self.banished_ids.push(idx);
        }
        Ok(())
    }

    /// Deal damage after Resist. Returns damage actually dealt.
    pub fn deal_damage(&mut self, u: Uid, amount: i32, ignore_resist: bool) -> i32 {
        if self.c(u).zone != Zone::Play || amount <= 0 {
            return 0;
        }
        let mut amount = amount;
        if !ignore_resist {
            amount = (amount - ab::resist(self, u)).max(0);
        }
        if amount > 0 && ab::prevent_damage(self, u) {
            amount = 0;
        }
        self.cm(u).damage += amount;
        amount
    }

    pub fn heal(&mut self, u: Uid, n: i32) {
        let c = self.cm(u);
        c.damage = (c.damage - n).max(0);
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
            let mut doomed = Vec::new();
            for p in 0..2u8 {
                for &u in self.pl(p).play.iter() {
                    let c = self.c(u);
                    if c.damage == 0 && c.mods.is_empty() && c.tmp.is_empty() && c.d.willpower > 0 {
                        continue;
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
            pl.chars_played = 0;
            pl.inked = false;
            pl.played_types = PlayedTypes::default();
            pl.quested_turn = 0;
            pl.challenged_turn = 0;
        }
        self.banished_turn = 0;
        self.banished_ids.clear();
        self.left_discard_turn = 0;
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
                c.tmp = Tmp::default();
                c.used = 0;
                if !c.mods.is_empty() {
                    c.mods.retain(|m| m.until != p);
                }
            }
        }
        for q in self.players.iter_mut() {
            if q.no_actions_until == p as i8 {
                q.no_actions_until = -1;
            }
        }
        ab::start_of_turn(self, p);
        // NOT PORTED: locations gain their lore here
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
        // generic end-of-turn triggers and the opponent's Goliath: none in the ported pool
        self.state_check()?;
        for q in 0..2 {
            for i in 0..self.players[q].play.len() {
                let u = self.players[q].play[i];
                self.cm(u).tmp = Tmp::default();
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
        let n = base - pl.discounts.iter().sum::<i32>() + ab::cost_modifier(self, p, u);
        n.max(0)
    }

    pub fn other_cost(&self, p: u8, u: Uid) -> i32 {
        (self.c(u).d.cost + ab::cost_modifier(self, p, u)).max(0)
    }

    pub fn legal_actions(&self) -> Vec<Action> {
        let p = self.active;
        let pl = self.pl(p);
        let ink = self.ink_available(p);
        let no_actions = pl.no_actions_until != -1;
        let mut acts = Vec::with_capacity(24);
        if !pl.inked {
            let mut seen: u64 = 0;
            for &u in pl.hand.iter() {
                let d = self.c(u).d;
                if d.inkable && seen & (1u64 << d.idx) == 0 {
                    seen |= 1u64 << d.idx;
                    acts.push(Action::Ink(u));
                }
            }
        }
        let mut seen: u64 = 0;
        let chars_p = self.chars(p);
        for &u in pl.hand.iter() {
            let d = self.c(u).d;
            if seen & (1u64 << d.idx) != 0 {
                continue;
            }
            seen |= 1u64 << d.idx;
            if d.is_char() {
                if !ab::can_play_char(self, p, u) {
                    continue;
                }
                if self.char_cost(p, u, d.cost) <= ink {
                    acts.push(Action::Play(u));
                }
                if let Some(sc) = d.shift {
                    let base_cost = self.char_cost(p, u, sc);
                    if base_cost <= ink + 1 {
                        // NOT PORTED: Duo/Combo Shift, Universal/class Shift, Belle's shift discount
                        for &t in chars_p.iter() {
                            if base_cost > ink {
                                continue; // hand-written targets get no shift discount
                            }
                            let td = self.c(t).d;
                            if d.shift_names.iter().any(|n| *n == td.name)
                                || d.shift_names
                                    .iter()
                                    .any(|n| td.name_parts.iter().any(|x| x == n))
                            {
                                acts.push(Action::Shift(u, t));
                            }
                        }
                    }
                }
            } else {
                if d.ctype == CardType::Action && no_actions {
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
        for &u in chars_p.iter() {
            let c = self.c(u);
            if c.exerted {
                continue;
            }
            let dry = self.is_dry(u);
            if !dry {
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
        // NOT PORTED: boost
        ab::activated_abilities(self, p, &mut acts);
        let must_quest = acts
            .iter()
            .any(|a| matches!(a, Action::Quest(u) if self.c(*u).d.adventurous));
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
        let ready: Vec<Uid> = self
            .chars(p)
            .into_iter()
            .filter(|&u| !self.c(u).exerted && self.is_dry(u))
            .collect();
        let mut opts = Vec::new();
        let mut singles: Vec<(i32, i32, Uid)> = ready
            .iter()
            .map(|&u| (self.c(u).d.lore, ab::singer_value(self, u), u))
            .filter(|x| x.1 >= d.cost)
            .collect();
        if !singles.is_empty() {
            singles.sort_by_key(|x| (x.0, x.1)); // stable, like Python's sorted
            let mut seen: u64 = 0;
            for (_, _, u) in singles {
                let idx = self.c(u).d.idx;
                if seen & (1u64 << idx) == 0 {
                    seen |= 1u64 << idx;
                    opts.push(vec![u]);
                }
            }
        }
        assert!(d.sing_together.is_none(), "NOT PORTED: Sing Together");
        opts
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
                if !ok {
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
            if !ab::can_be_challenged(self, t) {
                continue;
            }
            targets.push(t);
        }
        if targets.iter().any(|&t| ab::has_bodyguard(self, t)) {
            targets.retain(|&t| ab::has_bodyguard(self, t));
        }
        // NOT PORTED: locations as challenge targets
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
                    self.pay_ink(p, cost);
                    if d.cost + ab::cost_modifier(self, p, u) > 0 {
                        self.plm(p).discounts.clear(); // a free play doesn't use up discounts
                    }
                    self.enter_play(u, None)?;
                } else {
                    let cost = self.other_cost(p, u);
                    self.pay_ink(p, cost);
                    if d.ctype == CardType::Action {
                        self.resolve_action(u)?;
                    } else {
                        self.enter_play(u, None)?;
                    }
                }
            }
            Action::Shift(u, t) => {
                let (u, t) = (*u, *t);
                let d = self.c(u).d;
                let cost = self.char_cost(p, u, d.shift.unwrap());
                self.pay_ink(p, cost);
                self.plm(p).discounts.clear();
                self.enter_play(u, Some(t))?;
            }
            Action::Sing(u, singers) => {
                for &s in singers.iter() {
                    self.cm(s).exerted = true;
                }
                self.singers = singers.clone();
                self.resolve_action(*u)?;
                self.singers.clear();
            }
            Action::Quest(u) => {
                let u = *u;
                self.cm(u).exerted = true;
                let n = ab::lore_value(self, u);
                self.gain_lore(p, n);
                self.plm(p).quested_turn += 1;
                self.state_check()?;
                ab::on_quest(self, u)?;
                ab::on_other_quest(self, u);
                if ab::has_support(self, u) {
                    ab::support(self, u);
                }
            }
            Action::Challenge(a, t) => self.challenge(*a, *t)?,
            Action::Ability(..) => ab::use_ability(self, act),
            Action::End => {}
        }
        self.state_check()
    }

    pub fn enter_play(&mut self, u: Uid, shift_onto: Option<Uid>) -> Res {
        let p = self.c(u).owner;
        if let Some(base) = shift_onto {
            let pl = self.plm(p);
            let idx = pl.play.iter().position(|&x| x == base).unwrap();
            let from_discard = pl.discard.contains(&u);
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
            let b = self.c(base);
            let (ex, dmg, et) = (b.exerted, b.damage, b.entered_turn);
            let mut under = b.under.clone();
            under.push(base);
            let c = self.cm(u);
            c.zone = Zone::Play;
            c.tmp = Tmp::default();
            c.used = 0;
            c.mods.clear();
            c.exerted = ex;
            c.damage = dmg;
            c.entered_turn = et;
            c.under = under;
            if from_discard {
                c.exerted = true;
            }
            let b = self.cm(base);
            b.zone = Zone::Under;
            b.under.clear();
            b.exerted = false;
            b.damage = 0;
        } else {
            self.move_to(u, Zone::Play)?;
            self.cm(u).entered_turn = self.turn;
            let d = self.c(u).d;
            if d.bodyguard && self.ask_yes_no(p, "bodyguard_exert") == Some(true) {
                self.cm(u).exerted = true;
            } else if d.may_enter_exerted && self.ask_yes_no(p, "enter_exerted") == Some(true) {
                self.cm(u).exerted = true;
            }
        }
        let d = self.c(u).d;
        if d.is_char() {
            self.plm(p).chars_played += 1;
        }
        self.count_play(p, d);
        ab::on_play(self, u, shift_onto.is_some())?;
        self.state_check()
    }

    fn count_play(&mut self, p: u8, d: &CardDef) {
        let pt = &mut self.plm(p).played_types;
        let t = if d.song { 4 } else { d.ctype as usize };
        pt.by_type[t] += 1;
        if d.song {
            pt.by_type[CardType::Action as usize] += 1;
        }
        for i in 0..32 {
            if d.classes & (1 << i) != 0 {
                pt.by_class[i] += 1;
            }
        }
        if d.is_char() && d.cost >= 5 {
            pt.char5 += 1;
        }
    }

    pub fn resolve_action(&mut self, u: Uid) -> Res {
        let p = self.c(u).owner;
        {
            let pl = self.plm(p);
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
        // after_song / on_action_played: no ported card reacts to them
        self.state_check()
    }

    pub fn challenge(&mut self, att: Uid, dfn: Uid) -> Res {
        let owner = self.c(att).owner;
        self.cm(att).exerted = true;
        self.cm(att).tmp.challenging = true;
        self.plm(owner).challenged_turn += 1;
        self.challenge_ctx = Some((att, dfn));
        let r = (|| {
            let sa = ab::challenge_damage(self, att, true);
            let sd = ab::challenge_damage(self, dfn, false);
            self.deal_damage(dfn, sa, false);
            self.deal_damage(att, sd, false);
            self.cm(att).tmp.challenging = false;
            self.state_check()
        })();
        self.challenge_ctx = None;
        r
    }
}

//! Engine first: a deck note's `engine_first` rule (bot/notes.rs) makes the bot use the named items' activated
//! abilities at the start of its turn, before it spends the ink elsewhere.
//!
//! Why (results/er-human, 2026-12-11): in 157 human Emerald/Ruby games (duels.ink replays and overlay games), the
//! players used The Torn Corner 4.3 times a game and Rivera Family Photo 4.6 times, nearly always before the rest of
//! the turn. Our bots used the Corner 2.1 times a game: they spend the ink on plays first and the 1-ink draw is left
//! out. Of 648 human Corner uses, mooo+search picked the same move 132 times (it mostly played Olaf or the Device).
//!
//! The rule's `plan` says when: "always" uses every listed ability as soon as it is legal (The Torn Corner only with
//! 10+ cards in the discard, when it draws); "spare" (default) only when, after paying for it, the most expensive
//! card in hand that is castable now is still castable. A layer around any roster bot with deck notes on
//! (roster::build_spec), so search bots get it too; with no such rule for the bot's deck it does nothing.

use super::notes::{self, DeckNote};
use crate::game::{Action, Game};
use crate::policy::{AskInfo, Choice, Policy};
use crate::state::Uid;

pub const TORN: &str = "14-133";

pub struct EngineFirst {
    pub inner: Box<dyn Policy>,
    note: Option<Option<&'static DeckNote>>,
}

impl EngineFirst {
    pub fn new(inner: Box<dyn Policy>) -> Self {
        EngineFirst { inner, note: None }
    }

    fn pick(&mut self, g: &Game, p: u8, actions: &[Action]) -> Option<usize> {
        let note = *self.note.get_or_insert_with(|| notes::for_player(g, p));
        let pl = g.pl(p);
        // play_first: the first copy of a listed card goes down as soon as it can be played (Hayden: strong players
        // put Rivera Family Photo down on turn 1, then mill The Torn Corner into play with it for free)
        if let Some(r) = note?.rules.iter().find(|r| r.kind == "play_first" && notes::applies(g, p, &r.vs)) {
            for id in &r.cards {
                if pl.play.iter().any(|&u| notes::id_is(g, u, id)) {
                    continue;
                }
                if let Some(i) = actions.iter().position(|a| matches!(a, Action::Play(u) if notes::id_is(g, *u, id))) {
                    return Some(i);
                }
            }
        }
        let own_turn = (g.turn + 1) / 2;
        let r = note?.rules.iter().find(|r| {
            r.kind == "engine_first" && notes::applies(g, p, &r.vs) && (r.to_turn == 0 || own_turn <= r.to_turn)
        })?;
        let cands: Vec<usize> = (0..actions.len())
            .filter(|&i| match &actions[i] {
                Action::GenAbility(u, _) => {
                    let c = g.c(*u);
                    c.owner == p
                        && r.cards.iter().any(|id| notes::id_is(g, *u, id))
                        && (c.d.id != TORN || pl.discard.len() >= 10)
                }
                _ => false,
            })
            .collect();
        let &first = cands.first()?;
        if r.plan.as_deref() == Some("always") {
            return Some(first);
        }
        // "spare": keep the biggest castable card in hand castable
        // early turns (to_turn set): wait for the turn's ink, so the check sees every card it makes castable
        if r.to_turn > 0 && actions.iter().any(|a| matches!(a, Action::Ink(_))) {
            return None;
        }
        let ink = g.ink_available(p);
        let biggest = actions
            .iter()
            .filter_map(|a| match a {
                Action::Play(u) | Action::Shift(u, ..) => Some(notes::real_cost(g, p, *u)),
                _ => None,
            })
            .filter(|&c| c <= ink)
            .max();
        match biggest {
            Some(c) if c > ink - 1 => None,
            _ => Some(first),
        }
    }
}

impl Policy for EngineFirst {
    fn typed_decisions(&self) -> bool {
        self.inner.typed_decisions()
    }
    fn tracks_calls(&self) -> bool {
        self.inner.tracks_calls()
    }
    fn has_decide(&self) -> bool {
        self.inner.has_decide()
    }
    fn has_prefer(&self) -> bool {
        self.inner.has_prefer()
    }
    fn prefer(&mut self, g: &Game, p: u8, kind: &'static str, options: &[Uid], default: Uid) -> Uid {
        self.inner.prefer(g, p, kind, options, default)
    }
    fn mulligan(&mut self, g: &Game, p: u8, hand: &[Uid]) -> Vec<Uid> {
        self.inner.mulligan(g, p, hand)
    }
    fn choose_action(&mut self, g: &Game, p: u8, actions: &[Action]) -> usize {
        if actions.len() > 1 {
            if let Some(i) = self.pick(g, p, actions) {
                return i;
            }
        }
        self.inner.choose_action(g, p, actions)
    }
    fn choose(&mut self, g: &Game, p: u8, kind: &'static str, options: &[Choice], info: &AskInfo) -> Option<usize> {
        self.inner.choose(g, p, kind, options, info)
    }
    fn decide(&mut self, g: &Game, p: u8, kind: &'static str, default: bool, uid: Option<Uid>) -> bool {
        self.inner.decide(g, p, kind, default, uid)
    }
    fn last_ask(&self) -> Option<usize> {
        self.inner.last_ask()
    }
    fn options_shrunk(&mut self, asks: &[usize], len: usize) {
        self.inner.options_shrunk(asks, len)
    }
}

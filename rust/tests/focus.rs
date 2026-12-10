//! Focus fire (bot/focus.rs): two challenges on one target that neither banishes alone are offered as a pair.
use lorcana::bot::control;
use lorcana::bot::focus::gangs;
use lorcana::bot::roster;
use lorcana::cards::deck;
use lorcana::state::Zone;
use lorcana::{Action, Game, Uid};

/// Circle of Life (seat 0, to move) against Amber/Steel, with empty hands and boards.
fn table() -> Game {
    let (a, b) = (deck("circle-of-life-worlds").unwrap(), deck("amber-steel-worlds").unwrap());
    let mut g = Game::new([&a, &b], [roster::build("mooo", 1).unwrap(), roster::build("mooo", 2).unwrap()], 5, Some(0));
    g.setup().unwrap();
    g.begin_turn().unwrap();
    g.begin_turn().unwrap();
    assert_eq!(g.active, 0);
    for p in 0..2 {
        for u in g.pl(p).hand.clone() {
            g.move_to(u, Zone::Deck).unwrap();
        }
    }
    g
}

fn to_play(g: &mut Game, u: Uid) {
    g.move_to(u, Zone::Play).unwrap();
    g.cm(u).entered_turn = 0;
    g.refresh_auras();
}

/// A character from p's deck matching `ok`.
fn pick(g: &Game, p: u8, ok: impl Fn(&Game, Uid) -> bool) -> Option<Uid> {
    g.pl(p).deck.iter().copied().find(|&u| g.c(u).d.is_char() && ok(g, u))
}

#[test]
fn offers_two_attackers_that_banish_together() {
    let mut g = table();
    // a sturdy opposing character, exerted so it can be challenged
    let t = pick(&g, 1, |g, u| g.c(u).d.willpower >= 4 && g.c(u).d.lore >= 1).expect("a 4+ willpower character");
    to_play(&mut g, t);
    g.cm(t).exerted = true;
    let w = g.c(t).d.willpower;
    // two of ours, each too weak alone, strong enough together
    let a1 = pick(&g, 0, |g, u| g.c(u).d.strength >= w / 2 && g.c(u).d.strength < w).unwrap();
    to_play(&mut g, a1);
    let s1 = g.c(a1).d.strength;
    let a2 = pick(&g, 0, |g, u| u != a1 && g.c(u).d.strength < w && g.c(u).d.strength + s1 >= w).expect("a second attacker");
    to_play(&mut g, a2);
    assert!(!control::kills(&g, a1, t) && !control::kills(&g, a2, t));
    let acts = g.legal_actions();
    let pairs = gangs(&g, 0, &acts, 2);
    assert!(!pairs.is_empty(), "no pair offered");
    let (first, second) = &pairs[0];
    assert!(matches!(first, Action::Challenge(_, x) if *x == t), "{first:?}");
    assert!(matches!(second, Action::Challenge(_, x) if *x == t), "{second:?}");
    // the pair really banishes it
    g.do_action(first).unwrap();
    g.do_action(second).unwrap();
    assert_ne!(g.c(t).zone, Zone::Play);
}

#[test]
fn no_pair_when_one_attacker_is_enough() {
    let mut g = table();
    let t = pick(&g, 1, |g, u| g.c(u).d.willpower <= 2).expect("a small character");
    to_play(&mut g, t);
    g.cm(t).exerted = true;
    let w = g.c(t).d.willpower;
    let a = pick(&g, 0, |g, u| g.c(u).d.strength >= w).unwrap();
    to_play(&mut g, a);
    let acts = g.legal_actions();
    assert!(gangs(&g, 0, &acts, 2).is_empty());
}

#[test]
fn on_by_default_and_nofocus_turns_it_off() {
    use lorcana::bot::roster::resolve;
    for name in ["mooo+search", "zach", "cody", "matt"] {
        let s = resolve(name).unwrap();
        if let Some(c) = s.search {
            assert!(c.focus, "{name}");
        }
        let off = resolve(&format!("{name}-nofocus")).unwrap();
        if let Some(c) = off.search {
            assert!(!c.focus, "{name}-nofocus");
        }
    }
    assert!(!resolve("mooo+search:focus=false").unwrap().search.unwrap().focus);
}
